from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response

from wiremit_common.fees import calculate_fee
from wiremit_common.kit.database import Connection
from wiremit_common.kit.errors import ApiError
from wiremit_common.kit.ratelimit import rate_limit

from ..schemas import Amount, PathId, QuoteOut, TransferIn, TransferOut

router = APIRouter(tags=["Transfers"])

COLUMNS = "id, customer_id, recipient_id, amount, fee, total, status, created_at"


@router.get("/quotes", dependencies=[Depends(rate_limit("read"))])
async def quote(amount: Annotated[Amount, Query()]) -> QuoteOut:
    """What a transfer would cost. Saves nothing."""
    fee = calculate_fee(amount)
    return QuoteOut(amount=amount, fee=fee, total=amount + fee)


@router.post("/transfers", status_code=201, dependencies=[Depends(rate_limit("create"))])
async def create_transfer(
    body: TransferIn,
    response: Response,
    connection: Connection,
    idempotency_key: Annotated[str | None, Header(min_length=8, max_length=100)] = None,
) -> TransferOut:
    """
    Create a PENDING transfer.

    Send an `Idempotency-Key` header to make retries safe: repeating a request with the same key returns the first
    transfer instead of paying again.
    """
    people = await (await connection.execute(
        """
        SELECT EXISTS (SELECT 1 FROM customers  WHERE id = %(customer)s)                               AS customer_exists,
               EXISTS (SELECT 1 FROM recipients WHERE id = %(recipient)s AND customer_id = %(customer)s) AS owns_recipient
        """,
        {"customer": body.customer_id, "recipient": body.recipient_id},
    )).fetchone()
    if not people["customer_exists"]:
        raise ApiError(400, "unknown_customer", f"Customer {body.customer_id} does not exist")
    if not people["owns_recipient"]:
        raise ApiError(400, "unknown_recipient", f"Recipient {body.recipient_id} does not belong to customer {body.customer_id}")

    # The unique constraint decides who is first, so two identical requests at the same moment still make one transfer.
    row = await (await connection.execute(
        f"""
        INSERT INTO transfers (customer_id, recipient_id, amount, fee, idempotency_key)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT ON CONSTRAINT transfers_idempotency DO NOTHING
        RETURNING {COLUMNS}
        """,
        (body.customer_id, body.recipient_id, body.amount, calculate_fee(body.amount), idempotency_key),
    )).fetchone()

    if row is None:     # this key was used before
        row = await (await connection.execute(
            f"SELECT {COLUMNS} FROM transfers WHERE customer_id = %s AND idempotency_key = %s",
            (body.customer_id, idempotency_key),
        )).fetchone()
        if (row["recipient_id"], row["amount"]) != (body.recipient_id, body.amount):
            raise ApiError(409, "idempotency_conflict", "This Idempotency-Key was already used for a different transfer")
        response.headers["Idempotent-Replayed"] = "true"

    response.headers["Location"] = f"/transfers/{row['id']}"
    return TransferOut(**row)


@router.get("/transfers/{transfer_id}", dependencies=[Depends(rate_limit("read"))])
async def get_transfer(transfer_id: PathId, connection: Connection) -> TransferOut:
    row = await (await connection.execute(f"SELECT {COLUMNS} FROM transfers WHERE id = %s", (transfer_id,))).fetchone()
    if row is None:
        raise ApiError(404, "not_found", f"Transfer {transfer_id} does not exist")
    return TransferOut(**row)


@router.patch("/transfers/{transfer_id}/cancel", dependencies=[Depends(rate_limit("cancel"))])
async def cancel_transfer(transfer_id: PathId, connection: Connection) -> TransferOut:
    # Check and change in one statement. "Read the status, then update it" leaves a gap in which the back office could
    # mark the transfer PAID, and we would cancel money that has already gone.
    row = await (await connection.execute(
        f"""
        UPDATE transfers SET status = 'CANCELLED'
        WHERE id = %s AND status = 'PENDING' AND payout_started_at IS NULL
        RETURNING {COLUMNS}
        """,
        (transfer_id,),
    )).fetchone()
    if row is None:
        current = await (await connection.execute("SELECT status FROM transfers WHERE id = %s", (transfer_id,))).fetchone()
        if current is None:
            raise ApiError(404, "not_found", f"Transfer {transfer_id} does not exist")
        if current["status"] == "PENDING":
            raise ApiError(409, "being_paid", f"Transfer {transfer_id} is being paid out right now, so it cannot be cancelled")
        raise ApiError(409, "not_pending", f"Only a PENDING transfer can be cancelled. Transfer {transfer_id} is {current['status']}")
    return TransferOut(**row)
