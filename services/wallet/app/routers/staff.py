"""What tellers and admins can do. Tellers serve people at the counter; admins also decide and set the rules."""

import hmac
import secrets
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import Field, StringConstraints, model_validator

from wiremit_common.kit.database import Connection, every, one
from wiremit_common.kit.errors import ApiError
from wiremit_common.kit.ratelimit import hit, rate_limit

from .. import ledger, people, risk, vault
from ..delivery import deliver, release_waiting
from ..names import clean_id_number, same_person
from ..schemas import (
    ApiModel,
    Channel,
    Code,
    Currency,
    IdDetails,
    IdKind,
    Input,
    Money,
    Name,
    Password,
    PathId,
    Person,
    Phone,
    Profile,
)
from ..security import Admin, Staff, end_all_sessions, hash_password, keyed_hash, send_code, use_code

router = APIRouter(prefix="/v1/staff", dependencies=[Depends(rate_limit("read"))])
TELLER, ADMIN = ["6. Teller"], ["7. Admin"]


async def _log(connection, staff, action: str, detail: str) -> None:
    await connection.execute("INSERT INTO audit_log (user_id, action, detail) VALUES (%s, %s, %s)", (staff.id, action, detail))


# ── Teller: people ──────────────────────────────────────────────────────────────────────────────────────────────────


class CustomerOut(ApiModel):
    id: int
    customer_id: int
    full_name: str
    phone: str
    verified: bool
    frozen: bool
    identity: str | None = Field(None, description="How their last identity check ended")
    identity_reason: str | None = None


class IdShown(Input):
    """The ID somebody puts on the counter."""

    id_kind: IdKind = "NATIONAL_ID"
    id_number: Annotated[str, StringConstraints(max_length=30)] = Field(examples=["63-123456 B 42"])
    name_on_id: Name

    @model_validator(mode="after")
    def _check_number(self):
        try:
            self.id_number = clean_id_number(self.id_kind, self.id_number)
        except ValueError as exc:
            raise ValueError(f"The ID number {exc}") from exc
        return self


Place = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]


class IdRecorded(IdShown):
    """All of what the ID says, for opening an account or checking who somebody is."""

    date_of_birth: date
    place_of_birth: Place | None = None
    village_of_origin: Place | None = None
    date_of_issue: date | None = None

    @model_validator(mode="after")
    def _check_dates(self):
        if not date(1900, 1, 1) <= self.date_of_birth < (self.date_of_issue or date.today()) <= date.today():
            raise ValueError("The dates cannot be right: check the date of birth and the date of issue")
        return self

    def details(self) -> IdDetails:
        return IdDetails(full_name=self.name_on_id, **self.model_dump(include=set(IdDetails.model_fields)))


class WalkIn(IdRecorded):
    phone: Phone


class CustomerDetail(Profile):
    id: int
    frozen: bool
    wallets: dict[str, Decimal]


class Deposit(Input):
    currency: Literal["USD", "ZWG", "ZAR"] = "USD"
    amount: Money


_CUSTOMERS = """
    SELECT u.id, u.customer_id, u.full_name, u.phone, u.verified_at IS NOT NULL AS verified, u.frozen, k.status AS identity, k.reason AS identity_reason
    FROM users u LEFT JOIN LATERAL (SELECT status, reason FROM kyc_checks WHERE user_id = u.id ORDER BY created_at DESC LIMIT 1) k ON true
    WHERE u.role = 'CUSTOMER'
"""


async def _customer(connection, user_id: int) -> dict:
    row = await one(connection, _CUSTOMERS + " AND u.id = %s", (user_id,))
    if row is None:
        raise ApiError(404, "not_found", f"Customer {user_id} does not exist")
    return row


async def _verify_in_person(connection, staff, user_id: int, shown: IdRecorded) -> None:
    await connection.execute(
        "INSERT INTO kyc_checks (user_id, method, status, name_on_id, details, decided_by) VALUES (%s, 'IN_PERSON', 'VERIFIED', %s, %s, %s)",
        (user_id, shown.name_on_id, vault.lock(shown.details()), staff.id),
    )
    await people.mark_verified(connection, user_id, keyed_hash(shown.id_number))


@router.get("/customers", tags=TELLER)
async def find_customers(staff: Staff, connection: Connection, q: Annotated[str, Query(max_length=80)] = "") -> list[CustomerOut]:
    """Search by name or phone number."""
    like = "%" + q.strip().lstrip("0").replace("\\", r"\\").replace("%", r"\%").replace("_", r"\_") + "%"
    rows = await every(
        connection, _CUSTOMERS + " AND (u.full_name ILIKE %s OR u.phone LIKE %s) ORDER BY u.full_name LIMIT 50", (like, like)
    )
    return [CustomerOut(**row) for row in rows]


@router.get("/customers/{user_id}", tags=TELLER)
async def customer_details(user_id: PathId, staff: Staff, connection: Connection) -> CustomerDetail:
    """Everything we know about a customer, to compare with the person in front of you. Looking is recorded."""
    customer = await _customer(connection, user_id)
    await _log(connection, staff, "VIEW", f"Looked at the details of {customer['full_name']} ({customer['phone']})")
    return CustomerDetail(
        **(await people.profile(connection, user_id)).model_dump(),
        id=user_id,
        frozen=customer["frozen"],
        wallets=await ledger.balances(connection, customer["customer_id"]),
    )


@router.post("/customers", status_code=201, tags=TELLER)
async def register_a_walk_in(body: WalkIn, request: Request, staff: Staff, connection: Connection) -> CustomerOut:
    """Open an account for somebody at the counter, from their ID. Money that was waiting for them arrives at once."""
    # Nobody knows this password. They choose their own with "Forgot password", which proves that the phone is theirs.
    user_id = await people.open_account(connection, body.name_on_id.title(), body.phone, await hash_password(secrets.token_urlsafe(32)))
    await _verify_in_person(connection, staff, user_id, body)
    await _log(connection, staff, "REGISTER", f"Opened and verified an account for {body.name_on_id} ({body.phone})")
    await connection.commit()
    providers = request.app.state.providers
    await providers.sms(body.phone, "Welcome to Wiremit. Choose your password in the app: tap Sign in, then Forgot password.")
    await release_waiting(connection, providers, body.phone)
    return CustomerOut(**await _customer(connection, user_id))


@router.post("/customers/{user_id}/verify", tags=TELLER)
async def check_id_at_the_counter(user_id: PathId, body: IdRecorded, request: Request, staff: Staff, connection: Connection) -> CustomerOut:
    """The customer brought their ID. The name on it must be the name on the account. Can be done again, to correct the details."""
    customer = await _customer(connection, user_id)
    if not same_person(body.name_on_id, customer["full_name"]):
        raise ApiError(409, "name_mismatch", f"The account belongs to {customer['full_name']}, not {body.name_on_id}")
    await _verify_in_person(connection, staff, user_id, body)
    await _log(connection, staff, "VERIFY", f"Checked the ID of {customer['full_name']} ({customer['phone']}) in person")
    await connection.commit()
    await release_waiting(connection, request.app.state.providers, customer["phone"])
    return CustomerOut(**await _customer(connection, user_id))


@router.post("/customers/{user_id}/deposit", status_code=201, tags=TELLER)
async def take_a_cash_deposit(user_id: PathId, body: Deposit, request: Request, staff: Staff, connection: Connection) -> dict:
    """The customer hands over cash; it goes into their wallet."""
    customer = await _customer(connection, user_id)
    if customer["frozen"]:
        raise ApiError(409, "frozen", "This account is frozen")
    await ledger.post(
        connection,
        "CASH_IN",
        str(uuid.uuid4()),
        ("system:CASH", body.currency, -body.amount),
        (ledger.customer(customer["customer_id"]), body.currency, body.amount),
    )
    await _log(connection, staff, "DEPOSIT", f"{body.currency} {body.amount} in cash from {customer['full_name']} ({customer['phone']})")
    await connection.commit()
    await request.app.state.providers.sms(customer["phone"], f"{body.currency} {body.amount} in cash was added to your Wiremit wallet.")
    return {"message": "Deposited"}


# ── Teller: vouchers (cash in) ──────────────────────────────────────────────────────────────────────────────────────


class NewVoucher(Input):
    currency: Literal["USD", "ZWG", "ZAR"] = "USD"
    amount: Money


class Voucher(ApiModel):
    id: int
    currency: Currency
    amount: Decimal
    status: Literal["UNUSED", "USED", "VOID"]
    sold_by: str
    created_at: datetime
    expires_at: datetime


class VoucherSold(ApiModel):
    id: int
    code: str = Field(description="Goes on the paper, with the QR code. It is not kept, so it cannot be shown again.")
    currency: Currency
    amount: Decimal
    expires_at: datetime


@router.post("/vouchers", status_code=201, tags=TELLER)
async def sell_a_voucher(body: NewVoucher, staff: Staff, connection: Connection) -> VoucherSold:
    """Somebody gives you cash. Give them this code, as a QR code; they scan it in the app to have the money."""
    if await ledger.in_usd(connection, body.currency, body.amount) > 1000:
        raise ApiError(400, "invalid_input", "amount: must be worth at most 1,000 USD")
    code = f"{secrets.randbelow(10**12):012}"
    row = await one(
        connection,
        "INSERT INTO vouchers (code_hash, currency, amount, sold_by) VALUES (%s, %s, %s, %s) RETURNING id, currency, amount, expires_at",
        (keyed_hash(code), body.currency, body.amount, staff.id),
    )
    await ledger.post(
        connection,
        "VOUCHER_OUT",
        str(row["id"]),
        ("system:CASH", body.currency, -body.amount),
        ("system:VOUCHERS", body.currency, body.amount),
    )
    await _log(connection, staff, "VOUCHER", f"Sold voucher {row['id']} for {body.currency} {body.amount}")
    return VoucherSold(code=code, **row)


@router.get("/vouchers", tags=TELLER)
async def vouchers(staff: Staff, connection: Connection) -> list[Voucher]:
    rows = await every(
        connection, "SELECT v.*, u.full_name AS sold_by FROM vouchers v JOIN users u ON u.id = v.sold_by ORDER BY v.id DESC LIMIT 20"
    )
    return [Voucher(**row) for row in rows]


@router.post("/vouchers/{voucher_id}/void", tags=TELLER)
async def take_a_voucher_back(voucher_id: PathId, staff: Staff, connection: Connection) -> dict:
    """The customer changed their mind, or it was a mistake: cancel the voucher and return the cash."""
    row = await one(
        connection, "UPDATE vouchers SET status = 'VOID' WHERE id = %s AND status = 'UNUSED' RETURNING currency, amount", (voucher_id,)
    )
    if row is None:
        raise ApiError(409, "not_unused", "This voucher has already been used or cancelled")
    await ledger.post(
        connection,
        "VOUCHER_VOID",
        str(voucher_id),
        ("system:VOUCHERS", row["currency"], -row["amount"]),
        ("system:CASH", row["currency"], row["amount"]),
    )
    await _log(connection, staff, "VOUCHER", f"Took back voucher {voucher_id} and returned {row['currency']} {row['amount']}")
    return {"message": f"Return {row['currency']} {row['amount']} to the customer"}


# ── Teller: withdrawals (cash out) ──────────────────────────────────────────────────────────────────────────────────


class NewWithdrawal(Input):
    currency: Literal["USD", "ZWG", "ZAR"] = "USD"
    amount: Money
    channel: Channel | None = Field(None, description="How to send the code. Left out: whichever the customer prefers")


class Withdrawal(ApiModel):
    id: int
    customer: str
    currency: Currency
    amount: Decimal
    channel: Channel


class ConfirmWithdrawal(Input):
    code: Code


@router.post("/customers/{user_id}/withdrawals", status_code=201, tags=TELLER)
async def start_a_withdrawal(user_id: PathId, body: NewWithdrawal, request: Request, staff: Staff, connection: Connection) -> Withdrawal:
    """The customer tells you how much cash they want. We send a code to their phone; ask them for it."""
    customer = await _customer(connection, user_id)
    if customer["frozen"]:
        raise ApiError(409, "frozen", "This account is frozen")
    if not customer["verified"]:
        raise ApiError(409, "not_verified", "Check their ID first")
    if (await ledger.balances(connection, customer["customer_id"])).get(body.currency, 0) < body.amount:
        raise ApiError(409, "not_enough_money", f"They don't have {body.currency} {body.amount}")
    usd = await ledger.in_usd(connection, body.currency, body.amount)
    await risk.check_limits(connection, Person(role="CUSTOMER", **customer), usd)
    row = await one(
        connection,
        "INSERT INTO withdrawals (customer_id, currency, amount, usd_value, teller) VALUES (%s, %s, %s, %s, %s) RETURNING *",
        (customer["customer_id"], body.currency, body.amount, usd, staff.id),
    )
    why = f"You are withdrawing {body.currency} {body.amount} in cash. Tell the code to the teller only when you are at the counter."
    channel = await send_code(request, connection, f"cash-{row['id']}", customer["phone"], why, body.channel)
    return Withdrawal(customer=customer["full_name"], channel=channel, **row)


@router.post("/withdrawals/{withdrawal_id}/confirm", tags=TELLER)
async def confirm_a_withdrawal(
    withdrawal_id: PathId, body: ConfirmWithdrawal, request: Request, staff: Staff, connection: Connection
) -> dict:
    """The customer told you the code: take the money from their wallet, and hand over the cash."""
    asked = await one(
        connection,
        "SELECT w.*, u.phone, u.frozen, u.id AS user_id FROM withdrawals w JOIN users u USING (customer_id) WHERE w.id = %s AND w.status = 'PENDING'",
        (withdrawal_id,),
    )
    if asked is None:
        raise ApiError(404, "not_found", f"Withdrawal {withdrawal_id} does not exist, or has been paid")
    await use_code(request, f"cash-{withdrawal_id}", asked["phone"], body.code)
    # One at a time per person, like sending: what they may take out is checked again now, not only when they asked.
    customer = await one(connection, _CUSTOMERS + " AND u.id = %s FOR UPDATE OF u", (asked["user_id"],))
    if customer["frozen"]:
        raise ApiError(409, "frozen", "This account is frozen")
    await risk.check_limits(connection, Person(role="CUSTOMER", **customer), asked["usd_value"])
    await connection.execute("UPDATE withdrawals SET status = 'PAID', teller = %s WHERE id = %s", (staff.id, withdrawal_id))
    await ledger.post(
        connection,
        "CASH_OUT",
        str(withdrawal_id),
        (ledger.customer(asked["customer_id"]), asked["currency"], -asked["amount"]),
        ("system:CASH", asked["currency"], asked["amount"]),
    )
    money = f"{asked['currency']} {asked['amount']}"
    await _log(connection, staff, "WITHDRAWAL", f"Paid {money} in cash to {customer['full_name']} ({customer['phone']})")
    await connection.commit()
    await request.app.state.providers.sms(customer["phone"], f"You withdrew {money} in cash. If this was not you, contact Wiremit now.")
    return {"message": f"Give {customer['full_name']} {money}"}


# ── Teller: paying out what was sent to somebody ─────────────────────────────────────────────────────────────────────────────────────────


class ClaimLookUp(Input):
    phone: Phone
    code: Code


class ClaimPay(IdShown, ClaimLookUp):
    pass


class Claim(ApiModel):
    transfer_id: int
    recipient: str
    sender: str
    currency: Currency
    amount: Decimal


async def _claim(request: Request, connection, body: ClaimLookUp) -> dict:
    await hit(request, "claim", body.phone, fail_closed=True)
    rows = await every(
        connection,
        """
        SELECT t.id AS transfer_id, r.full_name AS recipient, s.full_name AS sender, s.phone AS sender_phone, d.receive_currency AS currency,
               d.receive_amount AS amount, d.claim_code_hash
        FROM transfers t JOIN transfer_details d ON d.transfer_id = t.id JOIN recipients r ON r.id = t.recipient_id JOIN customers s ON s.id = t.customer_id
        WHERE t.status = 'PENDING' AND d.stage IN ('READY_TO_COLLECT', 'WAITING_FOR_ACCOUNT') AND r.phone = %s
        FOR UPDATE OF t
        """,
        (body.phone,),
    )
    for row in rows:
        if hmac.compare_digest(row["claim_code_hash"] or "", keyed_hash(body.code)):
            return row
    raise ApiError(404, "no_such_claim", "No money is waiting for this phone number and code")


@router.post("/claims/look-up", tags=TELLER)
async def look_up_a_claim(body: ClaimLookUp, request: Request, staff: Staff, connection: Connection) -> Claim:
    """Somebody came to collect: their phone number and the code from the SMS."""
    return Claim(**await _claim(request, connection, body))


@router.post("/claims/pay", tags=TELLER)
async def pay_out_cash(body: ClaimPay, request: Request, staff: Staff, connection: Connection) -> Claim:
    """Hand over the cash. The name on their ID must be the name the sender gave."""
    claim = await _claim(request, connection, body)
    if not same_person(body.name_on_id, claim["recipient"]):
        raise ApiError(409, "name_mismatch", f"This money is for {claim['recipient']}, not {body.name_on_id}")
    # Somebody without an account may collect what was sent to a wallet, so from here on it is a cash payout.
    await connection.execute(
        "UPDATE transfer_details SET method = 'CASH', claim_code_hash = NULL WHERE transfer_id = %s", (claim["transfer_id"],)
    )
    await connection.execute("UPDATE transfers SET status = 'PAID' WHERE id = %s", (claim["transfer_id"],))
    await _log(
        connection,
        staff,
        "CASH_OUT",
        f"Paid {claim['currency']} {claim['amount']} to {claim['recipient']} for transfer {claim['transfer_id']}, "
        f"ID ending {body.id_number[-4:]}",
    )
    await connection.commit()
    await request.app.state.providers.sms(
        claim["sender_phone"], f"{claim['recipient']} has collected {claim['currency']} {claim['amount']}."
    )
    return Claim(**claim)


# ── Admin: overview ─────────────────────────────────────────────────────────────────────────────────────────────────


class Overview(ApiModel):
    customers: int
    unverified: int
    open_flags: int
    open_reviews: int
    waiting: int
    sent_today: Decimal
    fees_this_month: Decimal
    books_balance: bool = Field(description="Do all accounts add up to zero in every currency? If not, something is badly wrong.")


@router.get("/overview", tags=ADMIN)
async def overview(admin: Admin, connection: Connection) -> Overview:
    row = await one(
        connection,
        """
        SELECT (SELECT count(*) FROM users WHERE role = 'CUSTOMER') AS customers,
               (SELECT count(*) FROM users WHERE role = 'CUSTOMER' AND verified_at IS NULL) AS unverified,
               (SELECT count(DISTINCT f.transfer_id) FROM flags f JOIN transfers t ON t.id = f.transfer_id
                WHERE f.status = 'OPEN' AND t.status = 'PENDING') AS open_flags,
               (SELECT count(*) FROM users u WHERE u.verified_at IS NULL AND
                (SELECT status FROM kyc_checks WHERE user_id = u.id ORDER BY created_at DESC LIMIT 1) = 'REVIEW') AS open_reviews,
               (SELECT count(*) FROM transfers WHERE status = 'PENDING') AS waiting,
               (SELECT coalesce(sum(amount), 0) FROM transfers WHERE status IN ('PENDING', 'PAID')
                AND created_at >= date_trunc('day', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare') AS sent_today,
               (SELECT coalesce(sum(fee), 0) FROM transfers WHERE status = 'PAID'
                AND created_at >= date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare') AS fees_this_month,
               NOT EXISTS (SELECT 1 FROM ledger_accounts GROUP BY currency HAVING sum(balance) <> 0) AS books_balance
        """,
    )
    return Overview(**row)


# ── Admin: flags ────────────────────────────────────────────────────────────────────────────────────────────────────


class Flag(ApiModel):
    transfer_id: int
    reasons: list[str]
    sender: str
    sender_phone: str
    recipient: str
    recipient_phone: str
    method: str
    amount: Decimal
    created_at: datetime


class FlagDecision(Input):
    decision: Literal["CLEAR", "REJECT"]


@router.get("/flags", tags=ADMIN)
async def flagged_transfers(admin: Admin, connection: Connection) -> list[Flag]:
    """Transfers that were stopped for an admin to look at, oldest first."""
    rows = await every(
        connection,
        """
        SELECT t.id AS transfer_id, array_agg(f.reason ORDER BY f.id) AS reasons, s.full_name AS sender, s.phone AS sender_phone,
               r.full_name AS recipient, r.phone AS recipient_phone, d.method, t.amount, t.created_at
        FROM flags f JOIN transfers t ON t.id = f.transfer_id JOIN transfer_details d ON d.transfer_id = t.id
        JOIN customers s ON s.id = t.customer_id JOIN recipients r ON r.id = t.recipient_id
        WHERE f.status = 'OPEN' AND t.status = 'PENDING'
        GROUP BY t.id, s.id, r.id, d.method ORDER BY t.created_at
        """,
    )
    return [Flag(**row) for row in rows]


@router.post("/flags/{transfer_id}", tags=ADMIN)
async def decide_flag(transfer_id: PathId, body: FlagDecision, request: Request, admin: Admin, connection: Connection) -> dict:
    """CLEAR lets the transfer go on. REJECT stops it, and the sender gets their money back."""
    transfer = await one(
        connection,
        "SELECT t.status, s.phone FROM transfers t JOIN customers s ON s.id = t.customer_id WHERE t.id = %s FOR UPDATE OF t",
        (transfer_id,),
    )
    cleared = body.decision == "CLEAR"
    decided = await connection.execute(
        "UPDATE flags SET status = %s, decided_by = %s WHERE transfer_id = %s AND status = 'OPEN'",
        ("CLEARED" if cleared else "REJECTED", admin.id, transfer_id),
    )
    if not transfer or not decided.rowcount:
        raise ApiError(404, "not_found", f"Transfer {transfer_id} has no open flags")
    await _log(connection, admin, "FLAG", f"{'Cleared' if cleared else 'Rejected'} transfer {transfer_id}")
    if not cleared and transfer["status"] == "PENDING":
        await connection.execute("UPDATE transfer_details SET note = 'Stopped by Wiremit' WHERE transfer_id = %s", (transfer_id,))
        await connection.execute("UPDATE transfers SET status = 'FAILED' WHERE id = %s", (transfer_id,))
    await connection.commit()
    if cleared:
        await deliver(connection, request.app.state.providers, transfer_id)
    else:
        await request.app.state.providers.sms(transfer["phone"], "We could not complete your transfer. Your money is back in your wallet.")
    return {"message": "Done"}


# ── Admin: identity reviews ─────────────────────────────────────────────────────────────────────────────────────────


class ReviewDecision(Input):
    decision: Literal["APPROVE", "REJECT"]


@router.get("/reviews", tags=ADMIN)
async def identity_reviews(admin: Admin, connection: Connection) -> list[CustomerOut]:
    """Identity checks the computer was not sure about."""
    rows = await every(connection, _CUSTOMERS + " AND u.verified_at IS NULL AND k.status = 'REVIEW' ORDER BY u.id")
    return [CustomerOut(**row) for row in rows]


@router.post("/reviews/{user_id}", tags=ADMIN)
async def decide_review(user_id: PathId, body: ReviewDecision, request: Request, admin: Admin, connection: Connection) -> dict:
    customer = await _customer(connection, user_id)
    check = await one(
        connection,
        "SELECT id, id_number_hash FROM kyc_checks WHERE user_id = %s AND status = 'REVIEW' ORDER BY created_at DESC LIMIT 1 FOR UPDATE",
        (user_id,),
    )
    if check is None or customer["verified"]:
        raise ApiError(404, "not_found", "There is nothing to review for this customer")
    approved = body.decision == "APPROVE"
    await connection.execute(
        "UPDATE kyc_checks SET status = %s, decided_by = %s WHERE id = %s", ("VERIFIED" if approved else "FAILED", admin.id, check["id"])
    )
    if approved:
        await people.mark_verified(connection, user_id, check["id_number_hash"])
    await _log(
        connection, admin, "REVIEW", f"{'Approved' if approved else 'Rejected'} the ID of {customer['full_name']} ({customer['phone']})"
    )
    await connection.commit()
    providers = request.app.state.providers
    await providers.sms(
        customer["phone"],
        "Your ID has been checked. You can now use all of Wiremit."
        if approved
        else "We could not check your ID. Please try again, or bring it to a Wiremit agent.",
    )
    if approved:
        await release_waiting(connection, providers, customer["phone"])
    return {"message": "Done"}


# ── Admin: freezing ─────────────────────────────────────────────────────────────────────────────────────────────────


class Freeze(Input):
    frozen: bool


@router.post("/customers/{user_id}/freeze", tags=ADMIN)
async def freeze_customer(user_id: PathId, body: Freeze, admin: Admin, connection: Connection) -> CustomerOut:
    """A frozen customer can look, but can move no money, and their cards are refused."""
    customer = await _customer(connection, user_id)
    await connection.execute("UPDATE users SET frozen = %s WHERE id = %s", (body.frozen, user_id))
    await _log(connection, admin, "FREEZE", f"{'Froze' if body.frozen else 'Unfroze'} {customer['full_name']} ({customer['phone']})")
    return CustomerOut(**{**customer, "frozen": body.frozen})


# ── Admin: the rules ────────────────────────────────────────────────────────────────────────────────────────────────


class Limit(ApiModel):
    tier: Literal["UNVERIFIED", "VERIFIED"]
    per_transfer: Decimal
    per_day: Decimal
    per_month: Decimal


class LimitChange(Input):
    per_transfer: Money
    per_day: Money
    per_month: Money

    @model_validator(mode="after")
    def _makes_sense(self):
        if not self.per_transfer <= self.per_day <= self.per_month:
            raise ValueError("The daily limit cannot be below the limit per transfer, nor the monthly limit below the daily one")
        return self


class Rate(ApiModel):
    currency: Literal["ZWG", "ZAR", "GBP"]
    per_usd: Decimal
    margin_percent: Decimal
    updated_at: datetime


class RateChange(Input):
    per_usd: Decimal = Field(gt=0, le=1_000_000, decimal_places=6)
    margin_percent: Decimal = Field(ge=0, le=20, decimal_places=2)


class Rules(Input):
    large_amount: Money
    many_per_hour: int = Field(strict=True, ge=1, le=1000)


class AllRules(ApiModel):
    limits: list[Limit]
    rates: list[Rate]
    rules: Rules


@router.get("/rules", tags=ADMIN)
async def all_rules(admin: Admin, connection: Connection) -> AllRules:
    return AllRules(
        limits=[Limit(**r) for r in await every(connection, "SELECT * FROM limits ORDER BY tier")],
        rates=[Rate(**r) for r in await every(connection, "SELECT * FROM fx_rates ORDER BY currency")],
        rules=Rules(**await one(connection, "SELECT large_amount, many_per_hour FROM risk_rules")),
    )


@router.put("/limits/{tier}", tags=ADMIN)
async def set_limits(tier: Literal["UNVERIFIED", "VERIFIED"], body: LimitChange, admin: Admin, connection: Connection) -> Limit:
    row = await one(
        connection,
        "UPDATE limits SET per_transfer = %s, per_day = %s, per_month = %s WHERE tier = %s RETURNING *",
        (body.per_transfer, body.per_day, body.per_month, tier),
    )
    await _log(connection, admin, "LIMITS", f"{tier}: {body.per_transfer} per transfer, {body.per_day} a day, {body.per_month} a month")
    return Limit(**row)


@router.put("/rates/{currency}", tags=ADMIN)
async def set_rate(currency: Literal["ZWG", "ZAR", "GBP"], body: RateChange, admin: Admin, connection: Connection) -> Rate:
    row = await one(
        connection,
        "UPDATE fx_rates SET per_usd = %s, margin_percent = %s, updated_at = now() WHERE currency = %s RETURNING *",
        (body.per_usd, body.margin_percent, currency),
    )
    await _log(connection, admin, "RATE", f"1 USD = {body.per_usd} {currency}, margin {body.margin_percent}%")
    return Rate(**row)


@router.put("/risk-rules", tags=ADMIN)
async def set_risk_rules(body: Rules, admin: Admin, connection: Connection) -> Rules:
    await connection.execute("UPDATE risk_rules SET large_amount = %s, many_per_hour = %s", (body.large_amount, body.many_per_hour))
    await _log(connection, admin, "RISK_RULES", f"Flag from USD {body.large_amount}, or {body.many_per_hour} transfers within an hour")
    return body


# ── Admin: the team ─────────────────────────────────────────────────────────────────────────────────────────────────


class Colleague(ApiModel):
    id: int
    role: Literal["TELLER", "ADMIN"]
    full_name: str
    phone: str
    frozen: bool


class NewColleague(Input):
    full_name: Name
    phone: Phone
    role: Literal["TELLER", "ADMIN"]
    password: Annotated[Password, Field(min_length=12)]


class AuditEntry(ApiModel):
    id: int
    who: str
    action: str
    detail: str
    created_at: datetime


@router.get("/team", tags=ADMIN)
async def team(admin: Admin, connection: Connection) -> list[Colleague]:
    rows = await every(connection, "SELECT id, role, full_name, phone, frozen FROM users WHERE role <> 'CUSTOMER' ORDER BY role, full_name")
    return [Colleague(**row) for row in rows]


@router.post("/team", status_code=201, tags=ADMIN)
async def add_colleague(body: NewColleague, admin: Admin, connection: Connection) -> Colleague:
    if await one(connection, "SELECT 1 FROM users WHERE phone = %s", (body.phone,)):
        raise ApiError(409, "already_registered", "This phone number already has an account")
    row = await one(
        connection,
        "INSERT INTO users (role, full_name, phone, password_hash) VALUES (%s, %s, %s, %s) RETURNING *",
        (body.role, body.full_name, body.phone, await hash_password(body.password)),
    )
    await _log(connection, admin, "TEAM", f"Added {body.full_name} ({body.phone}) as {body.role.lower()}")
    return Colleague(**row)


@router.post("/team/{user_id}/freeze", tags=ADMIN)
async def freeze_colleague(user_id: PathId, body: Freeze, admin: Admin, connection: Connection) -> Colleague:
    if user_id == admin.id:
        raise ApiError(409, "yourself", "You cannot freeze yourself")
    row = await one(connection, "UPDATE users SET frozen = %s WHERE id = %s AND role <> 'CUSTOMER' RETURNING *", (body.frozen, user_id))
    if row is None:
        raise ApiError(404, "not_found", f"Colleague {user_id} does not exist")
    if body.frozen:
        await end_all_sessions(connection, user_id)
    await _log(connection, admin, "TEAM", f"{'Froze' if body.frozen else 'Unfroze'} {row['full_name']} ({row['phone']})")
    return Colleague(**row)


@router.get("/audit", tags=ADMIN)
async def audit_log(admin: Admin, connection: Connection) -> list[AuditEntry]:
    """Who did what, newest first."""
    rows = await every(
        connection,
        "SELECT a.id, u.full_name AS who, a.action, a.detail, a.created_at FROM audit_log a JOIN users u ON u.id = a.user_id ORDER BY a.id DESC LIMIT 100",
    )
    return [AuditEntry(**row) for row in rows]
