import logging
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, File, Form, Request, UploadFile

from wiremit_common.kit.database import Connection, one
from wiremit_common.kit.errors import ApiError
from wiremit_common.kit.ratelimit import hit

from .. import people, vault
from ..delivery import release_waiting
from ..names import same_person
from ..providers import IdentityResult
from ..schemas import ApiModel, Channel, IdDetails, Input, Profile
from ..security import Customer, keyed_hash

logger = logging.getLogger("wiremit.wallet")
router = APIRouter(prefix="/v1/identity", tags=["2. Identity check"])

MAX_PHOTO = 5 * 1024 * 1024
MAX_LIVENESS = 3 * 1024 * 1024


class Check(ApiModel):
    status: Literal["NONE", "CHECKING", "VERIFIED", "REVIEW", "FAILED"]
    reason: str | None = None
    created_at: datetime | None = None


profile = APIRouter(prefix="/v1/profile", tags=["2. Identity check"])


class Preference(Input):
    message_channel: Channel


@profile.get("")
async def my_profile(person: Customer, connection: Connection) -> Profile:
    """Everything we know about you: your name and phone number, and what your ID says."""
    return await people.profile(connection, person.id)


@profile.patch("")
async def change_my_profile(body: Preference, person: Customer, connection: Connection) -> Profile:
    """Should codes come by SMS or by WhatsApp?"""
    await connection.execute("UPDATE users SET message_channel = %s WHERE id = %s", (body.message_channel, person.id))
    return await people.profile(connection, person.id)


@router.get("")
async def my_check(person: Customer, connection: Connection) -> Check:
    if person.verified:
        return Check(status="VERIFIED")
    row = await one(
        connection,
        """
        SELECT created_at, reason,
               -- The photos are only in memory, so if the service restarts mid-check, they are gone: ask again.
               CASE WHEN status = 'CHECKING' AND created_at < now() - interval '10 minutes' THEN 'FAILED' ELSE status END AS status
        FROM kyc_checks WHERE user_id = %s ORDER BY created_at DESC LIMIT 1
        """,
        (person.id,),
    )
    return Check(**row) if row else Check(status="NONE")


async def _jpeg(photo: UploadFile) -> bytes:
    data = await photo.read(MAX_PHOTO + 1)
    if len(data) > MAX_PHOTO:
        raise ApiError(400, "photo_too_large", "The photo is larger than 5 MB")
    if not data.startswith(b"\xff\xd8\xff"):  # look at the photo, not at what the sender says it is
        raise ApiError(400, "not_a_photo", "Send the photos as JPEG")
    return data


@router.post("", status_code=202)
async def check_my_identity(
    request: Request,
    background: BackgroundTasks,
    person: Customer,
    connection: Connection,
    front: Annotated[UploadFile, File(description="The front of the ID, as a JPEG")],
    selfie: Annotated[UploadFile, File(description="A selfie, as a JPEG")],
    liveness: Annotated[str | None, Form(description="The head turn, in Idswyft's format (JSON)", max_length=MAX_LIVENESS)] = None,
) -> Check:
    """
    Prove who you are. The photos go straight to Idswyft, which reads the ID, checks that the selfie is a live person and
    compares the faces. We keep the answer, never the photos. This takes up to a minute: ask `GET /v1/identity` how it went.
    """
    await hit(request, "verify", str(person.id))
    if person.verified:
        raise ApiError(409, "already_verified", "Your ID has already been checked")
    photos = await _jpeg(front), await _jpeg(selfie)
    check = await one(
        connection, "INSERT INTO kyc_checks (user_id, method) VALUES (%s, 'SELFIE') RETURNING id, status, created_at", (person.id,)
    )
    background.add_task(_run, request.app, check["id"], person.id, person.full_name, *photos, liveness)
    return Check(**check)


async def _run(app, check_id, user_id: int, full_name: str, front: bytes, selfie: bytes, liveness: str | None) -> None:
    try:
        result = await app.state.providers.check_identity(str(check_id), front, selfie, liveness)
        async with app.state.pool.connection() as connection:
            await _record(connection, app.state.providers, check_id, user_id, full_name, result)
    except Exception:
        logger.exception("identity check %s", check_id)
        async with app.state.pool.connection() as connection:
            await connection.execute("UPDATE kyc_checks SET status = 'REVIEW', reason = 'Something went wrong' WHERE id = %s", (check_id,))


async def _record(connection, providers, check_id, user_id: int, full_name: str, result: IdentityResult) -> None:
    # A pass is only a pass if it is this person's ID, and nobody else's.
    details = result.details or IdDetails()
    number = "".join(c for c in (details.id_number or "").upper() if c.isalnum()) or None
    if result.status == "VERIFIED" and details.full_name and not same_person(details.full_name, full_name):
        result.status, result.reason = "REVIEW", f"The ID says {details.full_name}, but the account says {full_name}"
    elif result.status == "VERIFIED" and number and await people.id_belongs_to_someone_else(connection, user_id, number):
        result.status, result.reason = "REVIEW", "This ID already belongs to another account"

    await connection.execute(
        "UPDATE kyc_checks SET status = %s, reason = %s, name_on_id = %s, id_number_hash = %s, provider_ref = %s, details = %s WHERE id = %s",
        (
            result.status,
            result.reason,
            details.full_name,
            number and keyed_hash(number),
            result.reference,
            # Kept only if it may lead to an account: not for a check that failed.
            vault.lock(details) if result.status != "FAILED" else None,
            check_id,
        ),
    )
    if result.status == "VERIFIED":
        phone = await people.mark_verified(connection, user_id, number and keyed_hash(number))
        await connection.commit()
        await release_waiting(connection, providers, phone)
