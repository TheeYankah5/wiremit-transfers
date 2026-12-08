from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response

from wiremit_common.kit.database import Connection, one
from wiremit_common.kit.errors import ApiError
from wiremit_common.kit.ratelimit import hit, rate_limit

from .. import people
from ..delivery import release_waiting
from ..schemas import Code, Input, Name, Password, Person, Phone
from ..security import (
    COOKIE,
    AnyPerson,
    check_password,
    end_all_sessions,
    end_session,
    hash_password,
    new_code,
    start_session,
    use_code,
)

# Guessing is the danger here, so when attempts cannot be counted, they are refused.
router = APIRouter(prefix="/v1/auth", tags=["1. Account"], dependencies=[Depends(rate_limit("auth", fail_closed=True))])
# Every page asks this, and there is nothing to guess, so it must not use up the attempts above.
me = APIRouter(prefix="/v1/auth", tags=["1. Account"], dependencies=[Depends(rate_limit("read"))])


class Register(Input):
    full_name: Name
    phone: Phone
    password: Password


class Confirm(Input):
    phone: Phone
    code: Code


class SignIn(Input):
    phone: Phone
    password: str


class Reset(Input):
    phone: Phone


class ResetConfirm(Confirm):
    password: Password


async def _text_code(request: Request, purpose: str, phone: str, **extra: str) -> dict:
    await hit(request, "sms_code", phone, fail_closed=True)
    code = await new_code(request, purpose, phone, extra)
    await request.app.state.providers.sms(phone, f"Your Wiremit code is {code}. Never give it to anyone, not even to Wiremit.")
    return {"message": "We sent you a code by SMS"}


@router.post("/register", status_code=202)
async def register(body: Register, request: Request, connection: Connection):
    """Step 1 of opening an account: we text a code to the phone."""
    if await one(connection, "SELECT 1 FROM users WHERE phone = %s", (body.phone,)):
        raise ApiError(409, "already_registered", "This phone number already has an account. Sign in instead.")
    return await _text_code(request, "register", body.phone, name=body.full_name, password=await hash_password(body.password))


@router.post("/register/confirm", status_code=201)
async def confirm_registration(body: Confirm, request: Request, response: Response, connection: Connection) -> Person:
    """Step 2: the code proves that the phone is theirs. They are signed in."""
    saved = await use_code(request, "register", body.phone, body.code)
    user_id = await people.open_account(connection, saved["name"], body.phone, saved["password"])
    await start_session(connection, response, user_id)
    await connection.commit()
    await release_waiting(connection, request.app.state.providers, body.phone)
    row = await one(connection, "SELECT *, false AS verified FROM users WHERE id = %s", (user_id,))
    return Person(**row)


# Checked when the phone number is unknown, so that answering takes equally long and gives nothing away.
_NOBODY = "00" * 16 + "$" + "00" * 64


@router.post("/sign-in")
async def sign_in(body: SignIn, request: Request, response: Response, connection: Connection) -> Person:
    """Customers, tellers and admins all sign in here. The session is a cookie."""
    await hit(request, "sign_in", body.phone, fail_closed=True)
    row = await one(connection, "SELECT *, verified_at IS NOT NULL AS verified FROM users WHERE phone = %s", (body.phone,))
    if not await check_password(body.password, row["password_hash"] if row else _NOBODY) or not row:
        raise ApiError(401, "wrong_sign_in", "The phone number or password is not right")
    await start_session(connection, response, row["id"])
    return Person(**row)


@router.post("/sign-out")
async def sign_out(
    response: Response, connection: Connection, token: Annotated[str | None, Cookie(alias=COOKIE, include_in_schema=False)] = None
):
    await end_session(connection, response, token)
    return {"message": "Signed out"}


@router.post("/reset", status_code=202)
async def reset_password(body: Reset, request: Request, connection: Connection):
    """Forgot your password, or an agent opened your account? We text you a code."""
    if await one(connection, "SELECT 1 FROM users WHERE phone = %s", (body.phone,)):
        await _text_code(request, "reset", body.phone)
    return {"message": "If this number has an account, we sent it a code by SMS"}


@router.post("/reset/confirm")
async def confirm_reset(body: ResetConfirm, request: Request, response: Response, connection: Connection) -> Person:
    await use_code(request, "reset", body.phone, body.code)
    row = await one(
        connection,
        "UPDATE users SET password_hash = %s WHERE phone = %s RETURNING *, verified_at IS NOT NULL AS verified",
        (await hash_password(body.password), body.phone),
    )
    await end_all_sessions(connection, row["id"])  # whoever knew the old password is out
    await start_session(connection, response, row["id"])
    return Person(**row)


@me.get("/me")
async def who_am_i(person: AnyPerson) -> Person:
    return person
