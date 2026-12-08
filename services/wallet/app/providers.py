"""The outside world: mobile money, banks, SMS, the card issuer and Idswyft."""

import logging
from dataclasses import dataclass
from decimal import Decimal

import httpx2

from wiremit_common.kit.errors import ApiError

from .config import settings

logger = logging.getLogger("wiremit.wallet")


@dataclass
class Outcome:
    status: str  # PAID, FAILED, or PENDING when we do not know yet
    reason: str | None = None


@dataclass
class IdentityResult:
    status: str  # VERIFIED, REVIEW or FAILED
    reason: str | None = None
    name: str | None = None
    number: str | None = None
    reference: str | None = None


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

    async def sms(self, phone: str, text: str) -> None:
        """A message that does not arrive must never undo the payment it is about."""
        try:
            await self.http.post(f"{settings.sandbox_url}/sms", json={"to": phone, "text": text})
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
        Idswyft's four steps: start, photo of the ID, selfie, result. It reads the ID, checks that the selfie is a live
        person (from the head turn) and that the faces match. If it cannot be reached, a person takes over.
        """
        url, headers = f"{settings.idswyft_url}/api/v2/verify", {"X-API-Key": settings.idswyft_api_key}
        slow = httpx2.Timeout(120)  # reading an ID can take half a minute
        try:
            started = await self.http.post(
                f"{url}/initialize",
                headers=headers,
                timeout=slow,
                json={"user_id": reference, "document_type": "national_id", "verification_mode": "identity"},
            )
            started.raise_for_status()
            check = started.json()["verification_id"]
            (
                await self.http.post(
                    f"{url}/{check}/front-document",
                    headers=headers,
                    timeout=slow,
                    data={"document_type": "national_id"},
                    files={"document": ("id.jpg", front, "image/jpeg")},
                )
            ).raise_for_status()
            (
                await self.http.post(
                    f"{url}/{check}/live-capture",
                    headers=headers,
                    timeout=slow,
                    data={"liveness_metadata": liveness} if liveness else None,
                    files={"selfie": ("selfie.jpg", selfie, "image/jpeg")},
                )
            ).raise_for_status()
            answer = await self.http.get(f"{url}/{check}/status", headers=headers, timeout=slow)
            answer.raise_for_status()
            result = answer.json()
        except (httpx2.HTTPError, KeyError, ValueError) as exc:
            logger.error("identity check %s: %s", reference, exc)
            return IdentityResult("REVIEW", "The photos could not be checked automatically")

        read = result.get("ocr_data") or {}
        found = {
            "name": read.get("full_name") or read.get("name"),
            "reference": check,
            "number": read.get("document_number") or read.get("id_number"),
        }
        match result.get("final_result"):
            case "verified":
                return IdentityResult("VERIFIED", **found)
            case "failed":
                return IdentityResult("FAILED", result.get("failure_reason") or "The check did not pass", **found)
            case _:
                return IdentityResult("REVIEW", result.get("manual_review_reason") or "A person needs to look", **found)
