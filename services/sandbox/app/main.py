"""
Stand-ins for the companies Wiremit would connect to. Nothing here is real: no money moves and no SMS is sent. Everything
is kept in memory and forgotten on restart.

How an account number ends decides what happens, so that every case can be shown:
    ...00  fails         ...99  never answers         anything else  works
"""

import json
import secrets
import time
import uuid
from decimal import Decimal
from enum import StrEnum
from typing import Annotated

import httpx2
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings

from wiremit_common import signing


class Settings(BaseSettings):
    webhook_secret: str
    wallet_url: str = "http://wallet:8000"


settings = Settings()
app = FastAPI(
    title="Wiremit sandbox: pretend providers",
    version="1.0.0",
    description=__doc__,
    redoc_url=None,
    docs_url="/sandbox/docs",
    openapi_url="/sandbox/openapi.json",
)


@app.get("/sandbox/health", include_in_schema=False)
def health():
    return {"status": "ok"}


# ── Mobile money and banks ──────────────────────────────────────────────────────────────────────────────────────────


class Rail(StrEnum):
    ecocash = "ecocash"
    onemoney = "onemoney"
    innbucks = "innbucks"
    omari = "omari"
    bank = "bank"


class Payment(BaseModel):
    reference: str = Field(min_length=1, max_length=100, examples=["topup-17"])
    account: str = Field(min_length=4, max_length=34, examples=["+263780000001"])
    amount: Decimal = Field(gt=0, decimal_places=2, examples=["25.00"])
    currency: str = Field(min_length=3, max_length=3, examples=["USD"])


class PaymentStatus(BaseModel):
    reference: str
    status: str
    reason: str | None = None


# The people in db/seed.sql, so that looking up a name finds something.
NAMES = {
    "+263780000001": "CHIPO MOYO",
    "+263780000002": "BLESSING SITHOLE",
    "+263780000005": "ANESU GUMBO",
    "+263780000006": "LINDIWE DUBE",
    "+263770000001": "TARIRO MOYO",
    "+263770000005": "NYASHA BANDA",
    "1234567890": "CHIPO MOYO",
}
APPROVAL_SECONDS = 3  # how long the pretend customer takes to type their PIN
_payments: dict[tuple, float] = {}


def _outcome(kind: str, rail: Rail, payment: Payment, takes: float) -> PaymentStatus:
    # Asking again with the same reference never pays again: it reports how the first one is doing.
    started = _payments.setdefault((kind, rail, payment.reference), time.monotonic())
    if payment.account.endswith("99") or time.monotonic() - started < takes:
        return PaymentStatus(reference=payment.reference, status="PENDING")
    if payment.account.endswith("00"):
        reason = "Not enough money in the account" if kind == "collection" else "The account could not be found"
        return PaymentStatus(reference=payment.reference, status="FAILED", reason=reason)
    return PaymentStatus(reference=payment.reference, status="PAID")


@app.get("/sandbox/{rail}/accounts/{account}", tags=["Mobile money and banks"])
def look_up_name(rail: Rail, account: str):
    """Who does this account belong to?"""
    if account.endswith("00"):
        raise HTTPException(404, "No such account")
    return {"account": account, "name": NAMES.get(account)}


@app.post("/sandbox/{rail}/collections", tags=["Mobile money and banks"])
def collect(rail: Rail, payment: Payment) -> PaymentStatus:
    """Ask a customer to pay us. They get a prompt on their phone, so the answer is PENDING for a few seconds. Repeat to check."""
    return _outcome("collection", rail, payment, APPROVAL_SECONDS)


@app.post("/sandbox/{rail}/payouts", tags=["Mobile money and banks"])
def pay_out(rail: Rail, payment: Payment) -> PaymentStatus:
    """Pay somebody. Repeat with the same reference to check on it."""
    return _outcome("payout", rail, payment, 0)


# ── SMS ─────────────────────────────────────────────────────────────────────────────────────────────────────────────


class Sms(BaseModel):
    to: str = Field(examples=["+263770000001"])
    text: str = Field(max_length=500)


_inbox: list[dict] = []


@app.post("/sandbox/sms", status_code=202, tags=["SMS"])
def send_sms(sms: Sms):
    _inbox.append({"to": sms.to, "text": sms.text, "at": time.time()})
    del _inbox[:-200]
    return {"status": "sent"}


@app.get("/sandbox/sms", tags=["SMS"])
def read_sms(to: str | None = None):
    """The pretend phones: every message sent, newest first."""
    return [sms for sms in reversed(_inbox) if to in (None, sms["to"])]


# ── Virtual cards ───────────────────────────────────────────────────────────────────────────────────────────────────


class NewCard(BaseModel):
    name: str = Field(examples=["Tariro Moyo"])


class Purchase(BaseModel):
    merchant: str = Field(min_length=1, max_length=60, examples=["Netflix"])
    amount: Decimal = Field(gt=0, le=10000, decimal_places=2, examples=["9.99"])


_cards: dict[str, dict] = {}


def _fake_card_number() -> str:
    """Looks like a Mastercard, but its check digit is wrong on purpose, so it can never be somebody's real card."""
    digits = [5, 5, 5, 5, *(secrets.randbelow(10) for _ in range(11))]
    doubled = [sum(divmod(d * 2, 10)) if i % 2 == 0 else d for i, d in enumerate(digits)]
    right = (10 - sum(doubled) % 10) % 10
    return "".join(map(str, [*digits, (right + 1 + secrets.randbelow(9)) % 10]))


@app.post("/sandbox/cards", status_code=201, tags=["Virtual cards"])
def issue_card(card: NewCard):
    token = "card_" + secrets.token_urlsafe(16)
    number, expires = _fake_card_number(), time.strftime("%m/") + str(int(time.strftime("%y")) + 3)
    _cards[token] = {"token": token, "name": card.name, "number": number, "cvv": f"{secrets.randbelow(1000):03}", "expires": expires}
    return {"token": token, "last4": number[-4:], "expires": expires}


@app.get("/sandbox/cards/{token}", tags=["Virtual cards"])
def card_details(token: str):
    if token not in _cards:
        raise HTTPException(404, "No such card")
    return _cards[token]


@app.post("/sandbox/cards/{token}/purchases", tags=["Virtual cards"])
async def buy_something(token: str, purchase: Purchase):
    """A shop charges the card. We ask the wallet whether to allow it, as a card network would, with a signed message."""
    if token not in _cards:
        raise HTTPException(404, "No such card")
    body = json.dumps(
        {"id": "auth_" + uuid.uuid4().hex, "token": token, "merchant": purchase.merchant, "amount": str(purchase.amount)}
    ).encode()
    try:
        async with httpx2.AsyncClient(timeout=5) as client:
            answer = await client.post(
                f"{settings.wallet_url}/v1/webhooks/card-authorizations",
                content=body,
                headers={"Content-Type": "application/json", **signing.headers(settings.webhook_secret, body)},
            )
            answer.raise_for_status()
    except httpx2.HTTPError:
        return {"approved": False, "reason": "The bank did not answer"}  # no answer means no
    return answer.json()


# ── Identity checks (the calls Idswyft's API has) ───────────────────────────────────────────────────────────────────


class NextResult(BaseModel):
    result: str = Field(pattern="^(verified|manual_review|failed)$")
    name: str | None = Field(None, description="The name that was read from the ID", examples=["TARIRO MOYO"])
    number: str | None = Field(None, description="The ID number that was read", examples=["63-123456 B 42"])


class NewCheck(BaseModel):
    user_id: uuid.UUID
    document_type: str = "national_id"
    verification_mode: str = "identity"


_checks: dict[str, set] = {}
_next_result: NextResult | None = None


@app.post("/sandbox/idswyft/next-result", tags=["Identity checks (Idswyft stand-in)"])
def choose_next_result(result: NextResult):
    """Decide how the next identity check ends. Without this, every check passes."""
    global _next_result
    _next_result = result
    return result


@app.post("/sandbox/idswyft/api/v2/verify/initialize", tags=["Identity checks (Idswyft stand-in)"])
def start_check(check: NewCheck):
    verification_id = str(uuid.uuid4())
    _checks[verification_id] = set()
    return {"verification_id": verification_id, "status": "AWAITING_FRONT"}


async def _photo(verification_id: str, step: str, photo: UploadFile):
    if verification_id not in _checks:
        raise HTTPException(404, "No such verification")
    if not (await photo.read(3)).startswith(b"\xff\xd8\xff"):
        raise HTTPException(400, "Send a JPEG photo")
    _checks[verification_id].add(step)
    return {"verification_id": verification_id, "status": "PROCESSING"}


@app.post("/sandbox/idswyft/api/v2/verify/{verification_id}/front-document", tags=["Identity checks (Idswyft stand-in)"])
async def front(verification_id: str, document: Annotated[UploadFile, File()], document_type: Annotated[str, Form()] = "auto"):
    return await _photo(verification_id, "front", document)


@app.post("/sandbox/idswyft/api/v2/verify/{verification_id}/live-capture", tags=["Identity checks (Idswyft stand-in)"])
async def selfie(verification_id: str, selfie: Annotated[UploadFile, File()], liveness_metadata: Annotated[str | None, Form()] = None):
    return await _photo(verification_id, "selfie", selfie)


@app.get("/sandbox/idswyft/api/v2/verify/{verification_id}/status", tags=["Identity checks (Idswyft stand-in)"])
def check_status(verification_id: str):
    global _next_result
    if verification_id not in _checks:
        raise HTTPException(404, "No such verification")
    if _checks[verification_id] != {"front", "selfie"}:
        return {"verification_id": verification_id, "status": "AWAITING_DOCUMENTS", "final_result": None}
    chosen, _next_result = _next_result or NextResult(result="verified"), None
    return {
        "verification_id": verification_id,
        "status": "COMPLETE",
        "final_result": chosen.result,
        "failure_reason": "The face does not match the ID" if chosen.result == "failed" else None,
        "manual_review_reason": "The photo is not clear enough" if chosen.result == "manual_review" else None,
        "ocr_data": {"full_name": chosen.name, "document_number": chosen.number},
    }
