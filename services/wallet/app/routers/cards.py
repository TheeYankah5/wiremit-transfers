from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Request
from psycopg.errors import CheckViolation
from pydantic import Field, StringConstraints

from wiremit_common import signing
from wiremit_common.kit.database import Connection, every, one
from wiremit_common.kit.errors import ApiError
from wiremit_common.kit.ratelimit import hit, rate_limit

from .. import ledger
from ..config import settings
from ..schemas import ApiModel, Input, Money, PathId
from ..security import ActiveCustomer, Customer, check_password

router = APIRouter(prefix="/v1/cards", tags=["5. Virtual cards"], dependencies=[Depends(rate_limit("read"))])
webhooks = APIRouter(prefix="/v1/webhooks", tags=["Webhooks"])

MAX_CARDS = 5


class NewCard(Input):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)] = Field(examples=["Subscriptions"])
    monthly_limit: Money = Decimal(500)


class CardChange(Input):
    status: Literal["ACTIVE", "FROZEN", "CLOSED"]


class Card(ApiModel):
    id: int
    label: str
    last4: str
    expires: str
    status: Literal["ACTIVE", "FROZEN", "CLOSED"]
    monthly_limit: Decimal
    spent_this_month: Decimal = Decimal(0)


class Reveal(Input):
    password: str


class Secrets(ApiModel):
    number: str
    cvv: str
    expires: str
    name: str


class CardMade(Card):
    secrets: Secrets = Field(description="Shown now, and again whenever the owner gives their password. We do not keep it.")


class Spending(ApiModel):
    id: str
    merchant: str
    amount: Decimal
    approved: bool
    reason: str | None
    created_at: datetime


class Purchase(Input):
    merchant: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)] = Field(examples=["Netflix"])
    amount: Money


class Decision(ApiModel):
    approved: bool
    reason: str | None = None


_SPENT = """
    (SELECT coalesce(sum(x.amount), 0) FROM card_transactions x
     WHERE x.card_id = c.id AND x.approved AND x.created_at >= date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare')
"""


async def _mine(connection, customer, card_id: int) -> dict:
    row = await one(
        connection,
        f"SELECT c.*, {_SPENT} AS spent_this_month FROM cards c WHERE c.id = %s AND c.customer_id = %s",
        (card_id, customer.customer_id),
    )
    if row is None:
        raise ApiError(404, "not_found", f"Card {card_id} does not exist")
    return row


@router.get("")
async def my_cards(customer: Customer, connection: Connection) -> list[Card]:
    rows = await every(
        connection,
        f"SELECT c.*, {_SPENT} AS spent_this_month FROM cards c WHERE c.customer_id = %s AND c.status <> 'CLOSED' ORDER BY c.id",
        (customer.customer_id,),
    )
    return [Card(**row) for row in rows]


@router.post("", status_code=201, dependencies=[Depends(rate_limit("money"))])
async def new_card(body: NewCard, request: Request, customer: ActiveCustomer, connection: Connection) -> CardMade:
    """A virtual Mastercard that spends from your USD wallet, with its number and CVV. Your ID must have been checked."""
    if not customer.verified:
        raise ApiError(403, "not_verified", "Check your ID first, then you can have a card")
    await connection.execute("SELECT 1 FROM users WHERE id = %s FOR UPDATE", (customer.id,))
    have = await one(connection, "SELECT count(*) AS n FROM cards WHERE customer_id = %s AND status <> 'CLOSED'", (customer.customer_id,))
    if have["n"] >= MAX_CARDS:
        raise ApiError(409, "too_many_cards", f"You can have {MAX_CARDS} cards. Close one first.")
    issued = await request.app.state.providers.issue_card(customer.full_name)
    row = await one(
        connection,
        "INSERT INTO cards (customer_id, issuer_token, label, last4, expires, monthly_limit) VALUES (%s, %s, %s, %s, %s, %s) RETURNING *",
        (customer.customer_id, issued["token"], body.label, issued["last4"], issued["expires"], body.monthly_limit),
    )
    return CardMade(**row, secrets=await request.app.state.providers.card_details(issued["token"]))


@router.patch("/{card_id}", dependencies=[Depends(rate_limit("money"))])
async def freeze_or_close(card_id: PathId, body: CardChange, customer: Customer, connection: Connection) -> Card:
    """Freeze a card, use it again, or close it for good."""
    card = await _mine(connection, customer, card_id)
    changed = await one(
        connection, "UPDATE cards SET status = %s WHERE id = %s AND status <> 'CLOSED' RETURNING id", (body.status, card_id)
    )
    if not changed:
        raise ApiError(409, "closed", "This card has been closed")
    return Card(**{**card, "status": body.status})


@router.post("/{card_id}/reveal")
async def show_card_number(card_id: PathId, body: Reveal, request: Request, customer: ActiveCustomer, connection: Connection) -> Secrets:
    """The full number, straight from the card company: we do not have it. Asks for your password, in case somebody else has your phone."""
    await hit(request, "sign_in", customer.phone, fail_closed=True)
    user = await one(connection, "SELECT password_hash FROM users WHERE id = %s", (customer.id,))
    if not await check_password(body.password, user["password_hash"]):
        raise ApiError(403, "wrong_password", "That password is not right")
    card = await _mine(connection, customer, card_id)
    if card["status"] != "ACTIVE":
        raise ApiError(409, "not_active", "This card is not active")
    return Secrets(**await request.app.state.providers.card_details(card["issuer_token"]))


@router.get("/{card_id}/transactions")
async def spending(card_id: PathId, customer: Customer, connection: Connection) -> list[Spending]:
    await _mine(connection, customer, card_id)
    rows = await every(connection, "SELECT * FROM card_transactions WHERE card_id = %s ORDER BY created_at DESC LIMIT 50", (card_id,))
    return [Spending(**row) for row in rows]


@router.post("/{card_id}/test-purchase", dependencies=[Depends(rate_limit("money"))])
async def try_a_purchase(card_id: PathId, body: Purchase, request: Request, customer: Customer, connection: Connection) -> Decision:
    """Sandbox only: pretend to buy something with the card."""
    if not settings.sandbox:
        raise ApiError(404, "not_found", "Not Found")
    card = await _mine(connection, customer, card_id)
    await connection.commit()  # the shop's request comes back to us, and needs the card
    return Decision(**await request.app.state.providers.test_purchase(card["issuer_token"], body.merchant, body.amount))


# ── The card company asks us ────────────────────────────────────────────────────────────────────────────────────────


class Authorization(ApiModel):
    id: str = Field(max_length=100)
    token: str
    merchant: str = Field(max_length=100)
    amount: Decimal = Field(gt=0, decimal_places=2)


@webhooks.post("/card-authorizations")
async def may_this_card_be_charged(
    request: Request,
    connection: Connection,
    x_timestamp: Annotated[str, Header()] = "",
    x_signature: Annotated[str, Header()] = "",
) -> Decision:
    """The card company calls this each time a card is used, and waits for our answer. The message must be signed."""
    raw = await request.body()
    if not signing.is_genuine(settings.webhook_secret, raw, x_timestamp, x_signature):
        raise ApiError(401, "bad_signature", "The signature is not right")
    ask = Authorization.model_validate_json(raw)

    # One purchase at a time per card, so that two cannot both fit under the limit.
    card = await one(
        connection,
        "SELECT c.*, u.frozen FROM cards c JOIN users u USING (customer_id) WHERE c.issuer_token = %s FOR UPDATE OF c",
        (ask.token,),
    )
    if card is None:
        return Decision(approved=False, reason="Unknown card")
    earlier = await one(connection, "SELECT approved, reason FROM card_transactions WHERE id = %s", (ask.id,))
    if earlier:
        return Decision(**earlier)
    spent = (await one(connection, f"SELECT {_SPENT} AS spent FROM cards c WHERE c.id = %s", (card["id"],)))["spent"]

    reason = None
    if card["status"] != "ACTIVE":
        reason = f"The card is {card['status'].lower()}"
    elif card["frozen"]:
        reason = "The account is frozen"
    elif spent + ask.amount > card["monthly_limit"]:
        reason = "Over the card's monthly limit"
    else:
        try:
            async with connection.transaction():  # if there is not enough money, undo only this
                await ledger.post(
                    connection,
                    "CARD",
                    ask.id,
                    (ledger.customer(card["customer_id"]), "USD", -ask.amount),
                    ("system:CARDS", "USD", ask.amount),
                )
        except CheckViolation:
            reason = "Not enough money"
    await connection.execute(
        "INSERT INTO card_transactions (id, card_id, merchant, amount, approved, reason) VALUES (%s, %s, %s, %s, %s, %s)",
        (ask.id, card["id"], ask.merchant, ask.amount, reason is None, reason),
    )
    return Decision(approved=reason is None, reason=reason)
