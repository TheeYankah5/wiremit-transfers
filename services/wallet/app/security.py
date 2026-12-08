"""Passwords, sign-in sessions, SMS codes, and who may do what."""

import asyncio
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Cookie, Depends, Request, Response

from wiremit_common.kit.database import Connection, one
from wiremit_common.kit.errors import ApiError
from wiremit_common.kit.ratelimit import hit

from .config import settings
from .schemas import Person

COOKIE = "wiremit_session"
SESSION_LENGTH = timedelta(hours=8)
CODE_MINUTES = 5
CODE_TRIES = 5


# ── Passwords ───────────────────────────────────────────────────────────────────────────────────────────────────────


def _scrypt(password: str, salt: bytes) -> bytes:
    # Slow and memory-hungry on purpose, so that stolen hashes are expensive to guess.
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


async def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    # In a thread, because it would stop every other request for a moment.
    return f"{salt.hex()}${(await asyncio.to_thread(_scrypt, password, salt)).hex()}"


async def check_password(password: str, stored: str) -> bool:
    salt, expected = (bytes.fromhex(part) for part in stored.split("$"))
    return hmac.compare_digest(await asyncio.to_thread(_scrypt, password, salt), expected)


def keyed_hash(value: str) -> str:
    """For short secrets and ID numbers. Without our key, trying every 8-digit code against the database gets nowhere."""
    return hmac.new(settings.secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()


# ── Sessions ────────────────────────────────────────────────────────────────────────────────────────────────────────


async def start_session(connection, response: Response, user_id: int) -> None:
    token = secrets.token_urlsafe(32)
    await connection.execute("DELETE FROM sessions WHERE user_id = %s AND expires_at < now()", (user_id,))
    await connection.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
        (keyed_hash(token), user_id, datetime.now(UTC) + SESSION_LENGTH),
    )
    # httponly: scripts cannot read it. strict: other websites cannot make the browser use it.
    response.set_cookie(
        COOKIE, token, max_age=int(SESSION_LENGTH.total_seconds()), httponly=True, samesite="strict", secure=settings.https_only
    )


async def end_session(connection, response: Response, token: str | None) -> None:
    if token:
        await connection.execute("DELETE FROM sessions WHERE token_hash = %s", (keyed_hash(token),))
    response.delete_cookie(COOKIE)


async def end_all_sessions(connection, user_id: int) -> None:
    await connection.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))


async def signed_in(connection: Connection, token: Annotated[str | None, Cookie(alias=COOKIE, include_in_schema=False)] = None) -> Person:
    row = token and await one(
        connection,
        """
        SELECT u.id, u.role, u.customer_id, u.full_name, u.phone, u.verified_at IS NOT NULL AS verified, u.frozen
        FROM sessions s JOIN users u ON u.id = s.user_id
        WHERE s.token_hash = %s AND s.expires_at > now()
        """,
        (keyed_hash(token),),
    )
    if not row:
        raise ApiError(401, "signed_out", "Please sign in")
    return Person(**row)


def _only(*roles: str):
    async def check(person: Annotated[Person, Depends(signed_in)]) -> Person:
        if person.role not in roles:
            raise ApiError(403, "forbidden", "Your account cannot do this")
        if person.role != "CUSTOMER" and person.frozen:
            raise ApiError(403, "frozen", "Your account has been frozen")
        return person

    return check


async def _can_move_money(customer: Annotated[Person, Depends(_only("CUSTOMER"))]) -> Person:
    if customer.frozen:
        raise ApiError(403, "frozen", "Your account is frozen. Please contact Wiremit.")
    return customer


AnyPerson = Annotated[Person, Depends(signed_in)]
Customer = Annotated[Person, Depends(_only("CUSTOMER"))]
ActiveCustomer = Annotated[Person, Depends(_can_move_money)]  # for anything that moves money
Staff = Annotated[Person, Depends(_only("TELLER", "ADMIN"))]
Admin = Annotated[Person, Depends(_only("ADMIN"))]


# ── SMS codes ───────────────────────────────────────────────────────────────────────────────────────────────────────


async def new_code(request: Request, purpose: str, phone: str, extra: dict[str, str]) -> str:
    """A 6-digit code, kept in Redis for five minutes together with whatever the next step needs."""
    code = f"{secrets.randbelow(1_000_000):06}"
    key = f"wiremit:code:{purpose}:{phone}"
    async with request.app.state.redis.pipeline(transaction=True) as pipe:
        await pipe.delete(key).hset(key, mapping={"code": keyed_hash(code), "tries": 0, **extra}).expire(key, CODE_MINUTES * 60).execute()
    return code


async def send_code(
    request: Request, connection, purpose: str, phone: str, why: str, channel: str | None = None, extra: dict[str, str] | None = None
) -> str:
    """Text somebody a code, by SMS or WhatsApp: whichever is asked for, or else whichever they prefer. Returns which."""
    await hit(request, "sms_code", phone, fail_closed=True)
    if channel is None:
        user = await one(connection, "SELECT message_channel FROM users WHERE phone = %s", (phone,))
        channel = user["message_channel"] if user else "SMS"
    code = await new_code(request, purpose, phone, extra or {})
    await request.app.state.providers.sms(phone, f"{why} Your Wiremit code is {code}.", channel)
    return channel


async def use_code(request: Request, purpose: str, phone: str, code: str) -> dict[str, str]:
    """Check a code. It works once, and only a few wrong tries are allowed."""
    redis, key = request.app.state.redis, f"wiremit:code:{purpose}:{phone}"
    saved = {k.decode(): v.decode() for k, v in (await redis.hgetall(key)).items()}
    if not saved:
        raise ApiError(400, "code_expired", "That code has expired. Ask for a new one.")
    if await redis.hincrby(key, "tries", 1) > CODE_TRIES:
        await redis.delete(key)
        raise ApiError(400, "code_expired", "Too many wrong codes. Ask for a new one.")
    if not hmac.compare_digest(saved["code"], keyed_hash(code)):
        raise ApiError(400, "wrong_code", "That code is not right")
    if not await redis.delete(key):  # somebody else used it this very moment
        raise ApiError(400, "code_expired", "That code has already been used")
    return saved
