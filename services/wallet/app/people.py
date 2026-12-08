"""Opening accounts and recording that somebody's ID has been checked."""

from psycopg.errors import UniqueViolation

from wiremit_common.kit.database import one
from wiremit_common.kit.errors import ApiError

from .security import keyed_hash


async def open_account(connection, full_name: str, phone: str, password_hash: str) -> int:
    """Returns the new user's id. Somebody who is already a customer (from before the app) keeps their history."""
    customer = await one(connection, "SELECT id FROM customers WHERE phone = %s", (phone,))
    if customer is None:
        customer = await one(connection, "INSERT INTO customers (full_name, phone) VALUES (%s, %s) RETURNING id", (full_name, phone))
    try:
        row = await one(
            connection,
            "INSERT INTO users (role, customer_id, full_name, phone, password_hash) VALUES ('CUSTOMER', %s, %s, %s, %s) RETURNING id",
            (customer["id"], full_name, phone, password_hash),
        )
    except UniqueViolation as exc:
        raise ApiError(409, "already_registered", "This phone number already has an account. Sign in instead.") from exc
    return row["id"]


async def id_belongs_to_someone_else(connection, user_id: int, id_number: str) -> bool:
    row = await one(connection, "SELECT 1 FROM users WHERE id_number_hash = %s AND id <> %s", (keyed_hash(id_number), user_id))
    return row is not None


async def mark_verified(connection, user_id: int, id_number_hash: str | None) -> str:
    """Returns their phone number, to release what is waiting for them."""
    try:
        row = await one(
            connection,
            "UPDATE users SET verified_at = now(), id_number_hash = coalesce(%s, id_number_hash) WHERE id = %s RETURNING phone",
            (id_number_hash, user_id),
        )
    except UniqueViolation as exc:
        raise ApiError(409, "id_in_use", "This ID already belongs to another account") from exc
    return row["phone"]
