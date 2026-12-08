from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import model_validator

from wiremit_common.fees import calculate_fee
from wiremit_common.kit.database import Connection, every, one
from wiremit_common.kit.errors import ApiError
from wiremit_common.kit.ratelimit import rate_limit

from .. import ledger, risk
from ..delivery import check_top_up, deliver
from ..schemas import Account, ApiModel, Currency, Input, Method, Name, PathId, Phone, SendAmount, SendOut, Source
from ..security import ActiveCustomer, Customer
from .money import IdempotencyKey, clean_account

router = APIRouter(prefix="/v1", tags=["4. Send money"], dependencies=[Depends(rate_limit("read"))])

# What each way of receiving can pay out.
CURRENCIES: dict[str, list[Currency]] = {
    "WALLET": ["USD", "ZWG", "ZAR", "GBP"],
    "CASH": ["USD", "ZWG", "ZAR"],
    "BANK": ["USD", "ZWG", "ZAR"],
    "ECOCASH": ["USD", "ZWG"],
    "ONEMONEY": ["USD", "ZWG"],
    "INNBUCKS": ["USD"],
    "OMARI": ["USD", "ZWG"],
}

# Transfers made with the brief's API have no details: nothing is said about how they get there.
_SENDS = """
    SELECT t.id, r.full_name AS recipient_name, r.phone AS recipient_phone, d.method, d.account, t.amount, t.fee, t.total,
           coalesce(d.receive_currency, 'USD') AS receive_currency, coalesce(d.receive_amount, t.amount) AS receive_amount,
           coalesce(d.rate, 1) AS rate, t.status, CASE WHEN t.status = 'PENDING' THEN d.stage END AS stage, d.note,
           t.status = 'PENDING' AND t.payout_started_at IS NULL AS can_cancel, t.created_at
    FROM transfers t JOIN recipients r ON r.id = t.recipient_id LEFT JOIN transfer_details d ON d.transfer_id = t.id
    WHERE t.customer_id = %s
"""


class Recipient(ApiModel):
    id: int
    full_name: str
    phone: str


class LookUp(Input):
    method: Method
    phone: Phone
    account: Account | None = None


class Found(ApiModel):
    status: Literal["FOUND", "NO_ACCOUNT", "UNKNOWN"]
    name: str | None = None
    message: str


class QuoteIn(Input):
    amount: SendAmount
    receive_currency: Currency = "USD"


class Quote(ApiModel):
    amount: Decimal
    fee: Decimal
    total: Decimal
    receive_currency: Currency
    receive_amount: Decimal
    rate: Decimal


class NewSend(QuoteIn):
    recipient_name: Name
    recipient_phone: Phone
    method: Method
    account: Account | None = None
    pay_from: Literal["WALLET"] | Source = "WALLET"
    pay_account: Account | None = None
    expected: Decimal | None = None

    @model_validator(mode="after")
    def _fits_together(self):
        if self.receive_currency not in CURRENCIES[self.method]:
            raise ValueError(f"They can only receive {' or '.join(CURRENCIES[self.method])} this way")
        if self.method == "BANK" and not self.account:
            raise ValueError("Give the bank account number")
        if self.pay_from != "WALLET" and not self.pay_account:
            raise ValueError("Give the number you are paying from")
        return self


async def _account_name(request: Request, connection, method: str, phone: str, account: str | None) -> tuple[bool, str | None]:
    """(does the account exist, whose is it)"""
    if method == "CASH":
        return True, None
    if method == "WALLET":
        row = await one(connection, "SELECT full_name FROM users WHERE phone = %s AND role = 'CUSTOMER'", (phone,))
        return row is not None, row and row["full_name"]
    return await request.app.state.providers.account_name(method, account or phone)


@router.get("/recipients")
async def people_i_send_to(customer: Customer, connection: Connection) -> list[Recipient]:
    rows = await every(
        connection, "SELECT id, full_name, phone FROM recipients WHERE customer_id = %s ORDER BY full_name", (customer.customer_id,)
    )
    return [Recipient(**row) for row in rows]


@router.post("/recipients/look-up", dependencies=[Depends(rate_limit("money"))])
async def look_up_recipient(body: LookUp, request: Request, customer: Customer, connection: Connection) -> Found:
    """Who does this number belong to? Check before you send."""
    account = clean_account(body.method, body.account or body.phone)
    exists, name = await _account_name(request, connection, body.method, body.phone, account)
    if body.method == "CASH":
        return Found(status="UNKNOWN", message="They will show their ID when they collect the cash.")
    if not exists and body.method == "WALLET":
        return Found(status="NO_ACCOUNT", message="They don't have Wiremit yet. We will text them how to get the money.")
    if not exists:
        return Found(status="NO_ACCOUNT", message="This account does not exist. Check the number.")
    if name is None:
        return Found(status="UNKNOWN", message="We could not look up the name. Check the number carefully.")
    first, *rest = name.title().split()
    shown = " ".join([first, *(f"{word[0]}." for word in rest)])  # enough to recognise, not enough to collect people's names
    return Found(status="FOUND", name=shown, message=f"This account belongs to {shown}")


async def _quote(connection, amount: Decimal, currency: str) -> Quote:
    fee = calculate_fee(amount)
    receive, rate = await ledger.convert(connection, "USD", currency, amount)
    return Quote(amount=amount, fee=fee, total=amount + fee, receive_currency=currency, receive_amount=receive, rate=rate)


@router.post("/sends/quote")
async def what_will_it_cost(body: QuoteIn, customer: Customer, connection: Connection) -> Quote:
    return await _quote(connection, body.amount, body.receive_currency)


@router.post("/sends", status_code=201, dependencies=[Depends(rate_limit("money"))])
async def send_money(
    body: NewSend, request: Request, customer: ActiveCustomer, connection: Connection, idempotency_key: IdempotencyKey
) -> SendOut:
    """
    Send money to anyone with a phone number. `method` is how they get it, `payFrom` is where it comes from. The same rules
    as `POST /transfers` apply: USD 10 to 1,000, and a fee of 3% (at least USD 2).
    """
    providers = request.app.state.providers
    phone, account = body.recipient_phone, None
    if body.method not in ("WALLET", "CASH"):
        account = clean_account(body.method, body.account or phone)
    if body.method == "WALLET" and phone == customer.phone:
        raise ApiError(400, "invalid_input", "recipientPhone: that is your own number")
    exists, registered_name = await _account_name(request, connection, body.method, phone, account)
    if not exists and body.method != "WALLET":
        raise ApiError(400, "no_such_account", "This account does not exist. Check the number.")

    # One transfer at a time per person. Otherwise two sent together would each see room under the limit.
    await connection.execute("SELECT 1 FROM users WHERE id = %s FOR UPDATE", (customer.id,))
    earlier = await one(
        connection,
        "SELECT id, amount FROM transfers WHERE customer_id = %s AND idempotency_key = %s",
        (customer.customer_id, idempotency_key),
    )
    if earlier:
        again = await _one(connection, customer, earlier["id"])
        if (again.amount, again.recipient_phone, again.method) != (body.amount, phone, body.method):
            raise ApiError(409, "idempotency_conflict", "This Idempotency-Key was already used for a different transfer")
        return again

    used = await risk.check_limits(connection, customer, body.amount)
    quote = await _quote(connection, body.amount, body.receive_currency)
    if body.expected is not None and body.expected != quote.receive_amount:
        raise ApiError(409, "rate_changed", f"The rate has changed: they would now get {quote.receive_currency} {quote.receive_amount}")

    recipient = await one(
        connection,
        """
        INSERT INTO recipients (customer_id, full_name, phone) VALUES (%s, %s, %s)
        ON CONFLICT (customer_id, phone) DO UPDATE SET full_name = excluded.full_name RETURNING id
        """,
        (customer.customer_id, body.recipient_name, phone),
    )
    transfer_id = (
        await one(
            connection,
            "INSERT INTO transfers (customer_id, recipient_id, amount, fee, idempotency_key) VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (customer.customer_id, recipient["id"], quote.amount, quote.fee, idempotency_key),
        )
    )["id"]
    from_wallet = body.pay_from == "WALLET"
    await connection.execute(
        """
        INSERT INTO transfer_details (transfer_id, method, account, receive_currency, rate, receive_amount, stage, held)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            transfer_id,
            body.method,
            account,
            quote.receive_currency,
            quote.rate,
            quote.receive_amount,
            "SENDING" if from_wallet else "AWAITING_PAYMENT",
            from_wallet,
        ),
    )
    for reason in await risk.reasons_to_flag(connection, quote.amount, used["last_hour"], body.recipient_name, registered_name):
        await connection.execute("INSERT INTO flags (transfer_id, reason) VALUES (%s, %s)", (transfer_id, reason))

    if from_wallet:
        # Set the money aside. If there is not enough, the database refuses and nothing above is kept.
        await ledger.post(
            connection,
            "HOLD",
            f"transfer:{transfer_id}",
            (ledger.customer(customer.customer_id), "USD", -quote.total),
            ("system:HELD", "USD", quote.total),
        )
        await connection.commit()
        await deliver(connection, providers, transfer_id)
    else:
        top_up = await one(
            connection,
            "INSERT INTO top_ups (customer_id, transfer_id, source, account, currency, amount) VALUES (%s, %s, %s, %s, 'USD', %s) RETURNING *",
            (customer.customer_id, transfer_id, body.pay_from, clean_account(body.pay_from, body.pay_account), quote.total),
        )
        await connection.commit()
        await check_top_up(connection, providers, top_up)
    return await _one(connection, customer, transfer_id)


async def _one(connection, customer, transfer_id: int) -> SendOut:
    row = await one(connection, _SENDS + " AND t.id = %s", (customer.customer_id, transfer_id))
    if row is None:
        raise ApiError(404, "not_found", f"Transfer {transfer_id} does not exist")
    return SendOut(**row)


@router.get("/sends")
async def my_sends(customer: Customer, connection: Connection) -> list[SendOut]:
    rows = await every(connection, _SENDS + " ORDER BY t.created_at DESC, t.id DESC LIMIT 100", (customer.customer_id,))
    return [SendOut(**row) for row in rows]


@router.get("/sends/{transfer_id}")
async def one_send(transfer_id: PathId, customer: Customer, connection: Connection) -> SendOut:
    return await _one(connection, customer, transfer_id)


@router.post("/sends/{transfer_id}/cancel", dependencies=[Depends(rate_limit("money"))])
async def cancel_send(transfer_id: PathId, customer: Customer, connection: Connection) -> SendOut:
    """Cancel while it is PENDING and not yet on its way. All of it, fee included, goes back to your wallet."""
    done = await one(
        connection,
        """
        UPDATE transfers SET status = 'CANCELLED'
        WHERE id = %s AND customer_id = %s AND status = 'PENDING' AND payout_started_at IS NULL RETURNING id
        """,
        (transfer_id, customer.customer_id),
    )
    send = await _one(connection, customer, transfer_id)
    if not done:
        raise ApiError(409, "too_late", "It is too late to cancel this transfer")
    return send
