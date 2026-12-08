import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Request

from wiremit_common.kit.database import Connection, every, one
from wiremit_common.kit.errors import ApiError
from wiremit_common.kit.ratelimit import rate_limit

from .. import ledger, risk
from ..delivery import check_top_up
from ..names import normalise_phone
from ..schemas import Account, ApiModel, Currency, Input, Money, PathId, Source
from ..security import ActiveCustomer, Customer

router = APIRouter(prefix="/v1", tags=["3. Money"], dependencies=[Depends(rate_limit("read"))])

IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=100,
        examples=["my-order-0001"],
        description="Any text you have not used before. Sending it again never repeats the payment.",
    ),
]


def clean_account(where: str, account: str) -> str:
    """Mobile money accounts are phone numbers; bank accounts are not."""
    try:
        return account.replace(" ", "") if where == "BANK" else normalise_phone(account)
    except ValueError as exc:
        raise ApiError(400, "invalid_input", f"account: {exc}") from exc


# ── Balances and activity ───────────────────────────────────────────────────────────────────────────────────────────


class Wallet(ApiModel):
    currency: Currency
    balance: Decimal


class Limits(ApiModel):
    per_transfer: Decimal
    per_day: Decimal
    per_month: Decimal
    today: Decimal
    month: Decimal


class Home(ApiModel):
    wallets: list[Wallet]
    limits: Limits


class Activity(ApiModel):
    id: int
    kind: str
    reference: str
    currency: Currency
    amount: Decimal
    balance_after: Decimal
    created_at: datetime


@router.get("/wallets")
async def my_wallets(customer: Customer, connection: Connection) -> Home:
    """What you have in each currency, and how much you can send."""
    balances = await ledger.balances(connection, customer.customer_id)
    return Home(
        wallets=[Wallet(currency=c, balance=b) for c, b in sorted(balances.items(), key=lambda w: (w[0] != "USD", w[0]))],
        limits=Limits(**await risk.usage(connection, customer)),
    )


@router.get("/activity")
async def my_activity(customer: Customer, connection: Connection) -> list[Activity]:
    """Every movement in your wallets, newest first."""
    rows = await every(
        connection,
        """
        SELECT e.id, j.kind, j.reference, a.currency, e.amount, e.balance_after, j.created_at
        FROM ledger_entries e JOIN ledger_accounts a ON a.id = e.account_id JOIN ledger_journals j ON j.id = e.journal_id
        WHERE a.owner = %s ORDER BY e.id DESC LIMIT 50
        """,
        (ledger.customer(customer.customer_id),),
    )
    return [Activity(**row) for row in rows]


# ── Adding money ────────────────────────────────────────────────────────────────────────────────────────────────────


class NewTopUp(Input):
    source: Source
    account: Account
    currency: Literal["USD", "ZWG"] = "USD"
    amount: Money


class TopUp(ApiModel):
    id: int
    source: Source
    account: str
    currency: Currency
    amount: Decimal
    status: Literal["PENDING", "PAID", "FAILED"]
    reason: str | None
    created_at: datetime


@router.post("/top-ups", status_code=201, dependencies=[Depends(rate_limit("money"))])
async def add_money(body: NewTopUp, request: Request, customer: ActiveCustomer, connection: Connection) -> TopUp:
    """Move money from EcoCash, OneMoney, InnBucks, O'mari or a bank into your wallet. You approve it on your phone."""
    if body.amount > 5000:
        raise ApiError(400, "invalid_input", "amount: must be at most 5,000")
    row = await one(
        connection,
        "INSERT INTO top_ups (customer_id, source, account, currency, amount) VALUES (%s, %s, %s, %s, %s) RETURNING *",
        (customer.customer_id, body.source, clean_account(body.source, body.account), body.currency, body.amount),
    )
    await connection.commit()  # saved before we ask, so that a payment can never arrive for something we know nothing of
    await check_top_up(connection, request.app.state.providers, row)
    return TopUp(**row)


@router.get("/top-ups/{top_up_id}")
async def how_is_my_top_up(top_up_id: PathId, customer: Customer, connection: Connection) -> TopUp:
    row = await one(connection, "SELECT * FROM top_ups WHERE id = %s AND customer_id = %s", (top_up_id, customer.customer_id))
    if row is None:
        raise ApiError(404, "not_found", f"Top-up {top_up_id} does not exist")
    return TopUp(**row)


# ── Changing money ──────────────────────────────────────────────────────────────────────────────────────────────────


class Conversion(Input):
    source: Currency
    target: Currency
    amount: Money
    expected: Decimal | None = None


class ConversionQuote(ApiModel):
    source: Currency
    target: Currency
    amount: Decimal
    receive: Decimal
    rate: Decimal


async def _quote(connection, body: Conversion) -> ConversionQuote:
    if body.source == body.target:
        raise ApiError(400, "invalid_input", "target: choose a different currency")
    receive, rate = await ledger.convert(connection, body.source, body.target, body.amount)
    if receive <= 0:
        raise ApiError(400, "invalid_input", "amount: is too small to change")
    return ConversionQuote(source=body.source, target=body.target, amount=body.amount, receive=receive, rate=rate)


@router.post("/conversions/quote")
async def what_would_i_get(body: Conversion, customer: Customer, connection: Connection) -> ConversionQuote:
    return await _quote(connection, body)


@router.post("/conversions", status_code=201, dependencies=[Depends(rate_limit("money"))])
async def change_money(
    body: Conversion, customer: ActiveCustomer, connection: Connection, idempotency_key: IdempotencyKey = ""
) -> ConversionQuote:
    """Change money from one currency to another. Send `expected` (from the quote) to be sure the rate has not moved."""
    quote = await _quote(connection, body)
    if body.expected is not None and body.expected != quote.receive:
        raise ApiError(409, "rate_changed", f"The rate has changed: you would now get {quote.target} {quote.receive}")
    me = ledger.customer(customer.customer_id)
    await ledger.post(
        connection,
        "CONVERT",
        f"{customer.customer_id}:{idempotency_key or uuid.uuid4()}",
        (me, quote.source, -quote.amount),
        ("system:FX", quote.source, quote.amount),
        ("system:FX", quote.target, -quote.receive),
        (me, quote.target, quote.receive),
    )
    return quote
