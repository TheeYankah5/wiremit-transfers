"""Cash in and cash out, from the customer's side. The teller's side is in staff.py."""

import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import AfterValidator

from wiremit_common.kit.database import Connection, one
from wiremit_common.kit.errors import ApiError
from wiremit_common.kit.ratelimit import hit, rate_limit

from .. import ledger, risk
from ..schemas import Account, ApiModel, Channel, Code, Currency, Input, SendAmount, SendOut, Source
from ..security import ActiveCustomer, keyed_hash, send_code, use_code
from .money import IdempotencyKey, clean_account
from .sends import CURRENCIES, NewSend, send_money

router = APIRouter(prefix="/v1", tags=["3. Money"], dependencies=[Depends(rate_limit("money"))])


def _voucher_code(text: str) -> str:
    digits = "".join(c for c in text if c.isdigit())
    if len(digits) != 12:
        raise ValueError("must be 12 digits")
    return digits


class Redeem(Input):
    code: Annotated[str, AfterValidator(_voucher_code)]


class Redeemed(ApiModel):
    currency: Currency
    amount: Decimal


@router.post("/vouchers/redeem")
async def use_a_cash_voucher(body: Redeem, request: Request, customer: ActiveCustomer, connection: Connection) -> Redeemed:
    """You gave an agent cash and got a QR code. Scan it, or type the code under it, and the money is in your wallet."""
    await hit(request, "voucher", str(customer.id), fail_closed=True)
    # Check and use in one statement: if two people scan it at once, one of them gets the money.
    voucher = await one(
        connection,
        """
        UPDATE vouchers SET status = 'USED', used_by = %s
        WHERE code_hash = %s AND status = 'UNUSED' AND expires_at > now() RETURNING id, currency, amount
        """,
        (customer.customer_id, keyed_hash(body.code)),
    )
    if voucher is None:
        raise ApiError(404, "no_such_voucher", "This code is not right, or it has already been used")
    await ledger.post(
        connection,
        "VOUCHER_IN",
        str(voucher["id"]),
        ("system:VOUCHERS", voucher["currency"], -voucher["amount"]),
        (ledger.customer(customer.customer_id), voucher["currency"], voucher["amount"]),
    )
    return Redeemed(**voucher)


class Withdraw(Input):
    method: Source
    account: Account
    amount: SendAmount
    receive_currency: Currency = "USD"
    channel: Channel | None = None


class CodeSent(ApiModel):
    channel: Channel
    message: str


@router.post("/withdrawals", status_code=202)
async def withdraw(body: Withdraw, request: Request, customer: ActiveCustomer, connection: Connection) -> CodeSent:
    """
    Move money from your wallet to your own EcoCash, bank and so on. We send you a code; confirm with it. (For cash, go to an
    agent.) It is an ordinary transfer to yourself, so the usual fee and limits apply.
    """
    if not customer.verified:
        raise ApiError(403, "not_verified", "Check your ID first, then you can withdraw")
    if body.receive_currency not in CURRENCIES[body.method]:
        raise ApiError(400, "invalid_input", f"receiveCurrency: must be {' or '.join(CURRENCIES[body.method])}")
    await risk.check_limits(connection, customer, body.amount)
    body.account = clean_account(body.method, body.account)
    saved = {"body": body.model_dump_json(), "key": f"withdrawal-{uuid.uuid4()}"}
    why = f"You are withdrawing USD {body.amount} to {body.method.title()} {body.account}. Never give this code to anyone."
    channel = await send_code(request, connection, "withdraw", customer.phone, why, body.channel, saved)
    return CodeSent(channel=channel, message=f"We sent a code to {customer.phone}")


class ConfirmWithdraw(Input):
    code: Code


@router.post("/withdrawals/confirm", status_code=201)
async def confirm_withdrawal(body: ConfirmWithdraw, request: Request, customer: ActiveCustomer, connection: Connection) -> SendOut:
    saved = await use_code(request, "withdraw", customer.phone, body.code)
    asked = Withdraw.model_validate_json(saved["body"])
    send = NewSend(
        recipient_name=customer.full_name,
        recipient_phone=customer.phone,
        method=asked.method,
        account=asked.account,
        amount=asked.amount,
        receive_currency=asked.receive_currency,
    )
    key: IdempotencyKey = saved["key"]
    return await send_money(send, request, customer, connection, key)
