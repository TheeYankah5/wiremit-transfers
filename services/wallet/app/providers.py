"""The outside world: mobile money, banks, SMS, the card issuer and Idswyft."""

import asyncio
import logging
from dataclasses import dataclass
from decimal import Decimal

import httpx2

from wiremit_common.kit.errors import ApiError

from .config import settings
from .idcard import read_card, read_date
from .schemas import IdDetails

logger = logging.getLogger("wiremit.wallet")


@dataclass
class Outcome:
    status: str  # PAID, FAILED, or PENDING when we do not know yet
    reason: str | None = None


@dataclass
class IdentityResult:
    status: str  # VERIFIED, REVIEW or FAILED
    reason: str | None = None
    details: IdDetails | None = None  # what the ID says
    reference: str | None = None


CHECK_EVERY_SECONDS = 2
CHECK_TIMES = 45


class Providers:
    def __init__(self):
        self.http = httpx2.AsyncClient(timeout=5)

    async def close(self):
        await self.http.aclose()

    # ── Mobile money and banks ──

    async def collect(self, source: str, reference: str, account: str, amount: Decimal, currency: str) -> Outcome:
        """Ask somebody to pay us. Asking again with the same reference is safe, and is how we check on it."""
        return await self._payment(source, "collections", reference, account, amount, currency)

    async def pay_out(self, method: str, reference: str, account: str, amount: Decimal, currency: str) -> Outcome:
        return await self._payment(method, "payouts", reference, account, amount, currency)

    async def _payment(self, rail: str, kind: str, reference: str, account: str, amount: Decimal, currency: str) -> Outcome:
        body = {"reference": reference, "account": account, "amount": str(amount), "currency": currency}
        try:
            response = await self.http.post(f"{settings.sandbox_url}/{rail.lower()}/{kind}", json=body)
            response.raise_for_status()
        except httpx2.HTTPError as exc:
            # No answer does not mean no payment. Saying FAILED here could pay somebody back for money they did get.
            logger.warning("%s %s %s: no clear answer (%s)", rail, kind, reference, type(exc).__name__)
            return Outcome("PENDING")
        answer = response.json()
        return Outcome(answer["status"], answer.get("reason"))

    async def account_name(self, method: str, account: str) -> tuple[bool, str | None]:
        """(does the account exist, whose is it). When the provider cannot say, we carry on without the name."""
        try:
            response = await self.http.get(f"{settings.sandbox_url}/{method.lower()}/accounts/{account}")
            if response.status_code == 404:
                return False, None
            response.raise_for_status()
            return True, response.json()["name"]
        except httpx2.HTTPError:
            return True, None

    # ── SMS ──

    async def sms(self, phone: str, text: str, channel: str = "SMS") -> None:
        """A message that does not arrive must never undo the payment it is about."""
        try:
            await self.http.post(f"{settings.sandbox_url}/sms", json={"to": phone, "text": text, "channel": channel})
        except httpx2.HTTPError as exc:
            logger.warning("SMS not sent: %s", type(exc).__name__)

    # ── Cards ──

    async def issue_card(self, name: str) -> dict:
        return await self._card("POST", "/cards", json={"name": name})

    async def card_details(self, token: str) -> dict:
        return await self._card("GET", f"/cards/{token}")

    async def test_purchase(self, token: str, merchant: str, amount: Decimal) -> dict:
        return await self._card("POST", f"/cards/{token}/purchases", json={"merchant": merchant, "amount": str(amount)})

    async def _card(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = await self.http.request(method, settings.sandbox_url + path, **kwargs)
            response.raise_for_status()
            return response.json()
        except httpx2.HTTPError as exc:
            raise ApiError(503, "issuer_unavailable", "The card company is not answering. Please try again later.") from exc

    # ── Identity checks ──

    async def check_identity(self, reference: str, front: bytes, selfie: bytes, liveness: str | None) -> IdentityResult:
        """
        Idswyft's steps: start, photo of the ID, selfie, then ask for the result until there is one. It reads the ID, checks
        that the selfie is a live person (from the head turn) and that the faces match. If it cannot be reached, or does not
        decide in time, a person takes over: we never turn somebody away because a computer was down.
        """
        check = None
        try:
            started = await self._idswyft(
                "POST", "/initialize", json={"user_id": reference, "document_type": "national_id", "verification_mode": "identity"}
            )
            check = started["verification_id"]
            sent = await self._idswyft(
                "POST",
                f"/{check}/front-document",
                data={"document_type": "national_id"},
                files={"document": ("id.jpg", front, "image/jpeg")},
            )
            # An expired ID, say, is refused at once, and then Idswyft does not want the selfie.
            if sent.get("status") != "HARD_REJECTED":
                await self._idswyft(
                    "POST",
                    f"/{check}/live-capture",
                    data={"liveness_metadata": liveness} if liveness else None,
                    files={"selfie": ("selfie.jpg", selfie, "image/jpeg")},
                )
            for _ in range(CHECK_TIMES):
                result = await self._idswyft("GET", f"/{check}/status")
                if result.get("final_result") or result.get("status") == "HARD_REJECTED":
                    return self._identity_result(check, result)
                await asyncio.sleep(CHECK_EVERY_SECONDS)
        except httpx2.HTTPStatusError as exc:
            logger.error("identity check %s: Idswyft answered %s", reference, exc.response.status_code)
            if exc.response.status_code in (400, 422):  # it could not use the photo: too dark, blurred, no face...
                return IdentityResult("FAILED", "Idswyft could not use a photo. Please take them again in good light", reference=check)
        except (httpx2.HTTPError, KeyError, ValueError) as exc:
            logger.error("identity check %s: %s", reference, type(exc).__name__)
        return IdentityResult("REVIEW", "The photos could not be checked automatically", reference=check)

    async def _idswyft(self, method: str, path: str, **kwargs) -> dict:
        response = await self.http.request(
            method,
            f"{settings.idswyft_url}/api/v2/verify{path}",
            headers={"X-API-Key": settings.idswyft_api_key},
            timeout=httpx2.Timeout(120),  # reading an ID can take half a minute
            **kwargs,
        )
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _identity_result(check: str, result: dict) -> IdentityResult:
        read = result.get("ocr_data") or {}
        card = read_card(read.get("raw_text") or "")
        details = IdDetails(
            id_number=read.get("document_number") or read.get("id_number") or card.get("id_number"),
            # A Zimbabwean card has surname and first names on separate lines. Our own reading puts them together.
            full_name=card.get("full_name") or read.get("full_name") or read.get("name"),
            date_of_birth=read_date(read.get("date_of_birth")) or card.get("date_of_birth"),
            place_of_birth=read.get("place_of_birth") or card.get("place_of_birth"),
            village_of_origin=read.get("village_of_origin") or card.get("village_of_origin"),
            date_of_issue=read_date(read.get("date_of_issue")) or card.get("date_of_issue"),
        )
        match result.get("final_result"):
            case "verified":
                return IdentityResult("VERIFIED", None, details, check)
            case "manual_review":
                return IdentityResult("REVIEW", result.get("manual_review_reason") or "A person needs to look", details, check)
            case _:
                reason = result.get("failure_reason") or result.get("rejection_reason") or "The check did not pass"
                return IdentityResult("FAILED", reason, details, check)
