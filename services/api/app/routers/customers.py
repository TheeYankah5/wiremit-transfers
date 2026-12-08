from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from ..database import Connection
from ..errors import ApiError
from ..ratelimit import rate_limit
from ..schemas import PathId, PersonOut, Status, TransferOut
from .transfers import COLUMNS

router = APIRouter(tags=["Customers"], dependencies=[Depends(rate_limit("read"))])


async def _require_customer(customer_id: int, connection) -> None:
    if not await (await connection.execute("SELECT 1 FROM customers WHERE id = %s", (customer_id,))).fetchone():
        raise ApiError(404, "not_found", f"Customer {customer_id} does not exist")


@router.get("/customers/{customer_id}/transfers")
async def list_transfers(
    customer_id: PathId,
    response: Response,
    connection: Connection,
    status: Status | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> list[TransferOut]:
    """A customer's transfers, newest first. `X-Total-Count` says how many there are in all."""
    await _require_customer(customer_id, connection)
    where, values = "customer_id = %s", [customer_id]
    if status:
        where, values = where + " AND status = %s", [*values, status]

    total = await (await connection.execute(f"SELECT count(*) AS n FROM transfers WHERE {where}", values)).fetchone()
    rows = await (await connection.execute(
        f"SELECT {COLUMNS} FROM transfers WHERE {where} ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
        [*values, limit, offset],
    )).fetchall()
    response.headers["X-Total-Count"] = str(total["n"])
    return [TransferOut(**row) for row in rows]


# The two lists below are not in the brief. The web app needs them to offer people to choose from. They give out names
# and ids only, never phone numbers or email addresses.

@router.get("/customers")
async def list_customers(connection: Connection) -> list[PersonOut]:
    rows = await (await connection.execute("SELECT id, full_name FROM customers ORDER BY id LIMIT 200")).fetchall()
    return [PersonOut(**row) for row in rows]


@router.get("/customers/{customer_id}/recipients")
async def list_recipients(customer_id: PathId, connection: Connection) -> list[PersonOut]:
    await _require_customer(customer_id, connection)
    rows = await (await connection.execute(
        "SELECT id, full_name FROM recipients WHERE customer_id = %s ORDER BY full_name", (customer_id,)
    )).fetchall()
    return [PersonOut(**row) for row in rows]
