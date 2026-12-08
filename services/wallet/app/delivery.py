"""
Getting a transfer to the other person.

    has Wiremit, ID checked     -> in their wallet at once
    has Wiremit, ID not checked -> waits; they check their ID in the app, or bring it to an agent
    no Wiremit                  -> waits; they open an account with that phone number, or take their ID and code to an agent
    cash                        -> waits at an agent, for their ID and code
    EcoCash, bank...            -> sent there

While it waits it is PENDING, so the sender can still cancel and get everything back. The database moves the money when
the status changes (settle_transfer in db/wallet.sql); nothing in this file can forget to.
"""

import asyncio
import logging
import secrets

from wiremit_common.kit.database import every, one

from . import ledger
from .providers import Outcome, Providers
from .security import keyed_hash

logger = logging.getLogger("wiremit.wallet")

TRANSFER = """
    SELECT t.id, t.customer_id, t.status, t.amount, t.total, t.payout_started_at, r.phone, r.full_name AS recipient, s.phone AS sender_phone,
           s.full_name AS sender, d.method, d.account, d.receive_currency, d.receive_amount, d.stage, d.held
    FROM transfers t
    JOIN transfer_details d ON d.transfer_id = t.id
    JOIN recipients r ON r.id = t.recipient_id
    JOIN customers s ON s.id = t.customer_id
    WHERE t.id = %s FOR UPDATE OF t
"""


async def deliver(connection, providers: Providers, transfer_id: int) -> None:
    """Take a paid-for transfer as far as it can go. Commits as it goes."""
    t = await one(connection, TRANSFER, (transfer_id,))
    if t["status"] != "PENDING" or t["payout_started_at"] or not t["held"]:
        return
    if await one(connection, "SELECT 1 FROM flags WHERE transfer_id = %s AND status <> 'CLEARED'", (transfer_id,)):
        await _wait(connection, transfer_id, "IN_REVIEW")
        await connection.commit()
        return

    money = f"{t['receive_currency']} {t['receive_amount']}"
    if t["method"] == "WALLET":
        person = await one(
            connection, "SELECT customer_id, verified_at, frozen FROM users WHERE phone = %s AND role = 'CUSTOMER'", (t["phone"],)
        )
        if person is None:
            code = await _wait(connection, transfer_id, "WAITING_FOR_ACCOUNT", with_code=True)
            text = (
                f"{t['sender']} sent you {money} with Wiremit. To get it, open an account with this phone number, or take your ID and "
                f"this code to a Wiremit agent: {code}. Never give the code to anyone else."
            )
        elif person["verified_at"] is None or person["frozen"]:
            await _wait(connection, transfer_id, "WAITING_FOR_ID")
            text = f"{t['sender']} sent you {money}. To get it, check your ID in the Wiremit app, or bring your ID to a Wiremit agent."
        else:
            await connection.execute(
                "UPDATE transfer_details SET recipient_customer_id = %s WHERE transfer_id = %s", (person["customer_id"], transfer_id)
            )
            await connection.execute("UPDATE transfers SET status = 'PAID' WHERE id = %s", (transfer_id,))
            text = f"{t['sender']} sent you {money}. It is in your Wiremit wallet."
        await connection.commit()
        await providers.sms(t["phone"], text)

    elif t["method"] == "CASH":
        code = await _wait(connection, transfer_id, "READY_TO_COLLECT", with_code=True)
        await connection.commit()
        await providers.sms(
            t["phone"],
            f"{t['sender']} sent you {money} with Wiremit. Take your ID and this code to a Wiremit agent: {code}. "
            "Never give the code to anyone else.",
        )
    else:
        # From here it is too late to cancel: see payout_started_at in schema.sql. Saved before we call, so that a crash in
        # between leaves a trace, and the loop below finds out what happened.
        await connection.execute("UPDATE transfers SET payout_started_at = now() WHERE id = %s", (transfer_id,))
        await _wait(connection, transfer_id, "SENDING")
        await connection.commit()
        await _send_out(connection, providers, t)


async def _wait(connection, transfer_id: int, stage: str, with_code: bool = False) -> str | None:
    code = f"{secrets.randbelow(100_000_000):08}" if with_code else None
    await connection.execute(
        "UPDATE transfer_details SET stage = %s, claim_code_hash = %s WHERE transfer_id = %s",
        (stage, code and keyed_hash(code), transfer_id),
    )
    return code


async def _send_out(connection, providers: Providers, t: dict) -> None:
    outcome = await providers.pay_out(t["method"], f"transfer-{t['id']}", t["account"], t["receive_amount"], t["receive_currency"])
    if outcome.status == "PENDING":
        return  # the loop asks again
    done = await one(
        connection, "UPDATE transfers SET status = %s WHERE id = %s AND status = 'PENDING' RETURNING id", (outcome.status, t["id"])
    )
    if not done:
        return
    await connection.execute("UPDATE transfer_details SET note = %s WHERE transfer_id = %s", (outcome.reason, t["id"]))
    await connection.commit()
    if outcome.status == "PAID":
        await providers.sms(t["sender_phone"], f"{t['recipient']} has received {t['receive_currency']} {t['receive_amount']}.")
    else:
        await providers.sms(
            t["sender_phone"],
            f"Your transfer to {t['recipient']} did not work: {outcome.reason}. USD {t['total']} is back in your Wiremit wallet.",
        )


async def release_waiting(connection, providers: Providers, phone: str) -> None:
    """Somebody opened an account or proved who they are: send them everything that was waiting for that."""
    rows = await every(
        connection,
        """
        SELECT t.id FROM transfers t JOIN transfer_details d ON d.transfer_id = t.id JOIN recipients r ON r.id = t.recipient_id
        WHERE t.status = 'PENDING' AND d.stage IN ('WAITING_FOR_ACCOUNT', 'WAITING_FOR_ID') AND r.phone = %s ORDER BY t.id
        """,
        (phone,),
    )
    await connection.commit()
    for row in rows:
        await deliver(connection, providers, row["id"])


# ── Money coming in ─────────────────────────────────────────────────────────────────────────────────────────────────


async def check_top_up(connection, providers: Providers, top_up: dict) -> None:
    """Ask the provider whether the customer has paid yet, and book the answer."""
    outcome = await providers.collect(top_up["source"], str(top_up["reference"]), top_up["account"], top_up["amount"], top_up["currency"])
    if outcome.status != "PENDING":
        await _book_top_up(connection, providers, top_up["id"], outcome)


async def _book_top_up(connection, providers: Providers, top_up_id: int, outcome: Outcome) -> None:
    # Two workers may hear the answer at once. Only one of them gets a row back.
    top_up = await one(
        connection,
        "UPDATE top_ups SET status = %s, reason = %s WHERE id = %s AND status = 'PENDING' RETURNING *",
        (outcome.status, outcome.reason, top_up_id),
    )
    if top_up is None:
        return
    transfer_id, reference = top_up["transfer_id"], str(top_up_id)
    transfer = transfer_id and await one(connection, "SELECT status FROM transfers WHERE id = %s FOR UPDATE", (transfer_id,))
    waiting = bool(transfer) and transfer["status"] == "PENDING"

    if outcome.status == "PAID":
        # Straight into the transfer it was for; or the wallet, if there is none or it was cancelled meanwhile.
        destination = "system:HELD" if waiting else ledger.customer(top_up["customer_id"])
        await ledger.post(
            connection,
            "TOP_UP",
            reference,
            ("system:RAILS", top_up["currency"], -top_up["amount"]),
            (destination, top_up["currency"], top_up["amount"]),
        )
        if waiting:
            await connection.execute("UPDATE transfer_details SET held = true WHERE transfer_id = %s", (transfer_id,))
    elif waiting:
        await connection.execute("UPDATE transfer_details SET note = %s WHERE transfer_id = %s", (outcome.reason, transfer_id))
        await connection.execute("UPDATE transfers SET status = 'FAILED' WHERE id = %s", (transfer_id,))
    await connection.commit()
    if waiting and outcome.status == "PAID":
        await deliver(connection, providers, transfer_id)


# ── Chasing answers ─────────────────────────────────────────────────────────────────────────────────────────────────


async def chase_once(pool, providers: Providers) -> None:
    async with pool.connection() as connection:
        top_ups = await every(connection, "SELECT * FROM top_ups WHERE status = 'PENDING' ORDER BY id DESC LIMIT 50")
        payouts = await every(
            connection,
            "SELECT id FROM transfers WHERE status = 'PENDING' AND payout_started_at < now() - interval '2 seconds' ORDER BY id DESC LIMIT 50",
        )
        # Paid for, but never sent on: the program stopped in between.
        stranded = await every(
            connection,
            """
            SELECT t.id FROM transfers t JOIN transfer_details d ON d.transfer_id = t.id
            WHERE t.status = 'PENDING' AND t.payout_started_at IS NULL AND d.held AND d.stage IN ('AWAITING_PAYMENT', 'SENDING')
              AND t.created_at < now() - interval '30 seconds' LIMIT 50
            """,
        )
        await connection.commit()
        for top_up in top_ups:
            await check_top_up(connection, providers, top_up)
            await connection.commit()
        for row in payouts:
            t = await one(connection, TRANSFER, (row["id"],))
            await connection.commit()  # do not keep the row locked while we wait for the provider
            if t:
                await _send_out(connection, providers, t)
            await connection.commit()
        for row in stranded:
            await deliver(connection, providers, row["id"])


async def chase(pool, providers: Providers) -> None:
    """Runs for as long as the service does: finds out what became of payments we have no answer on yet."""
    while True:
        await asyncio.sleep(2)
        try:
            await chase_once(pool, providers)
        except Exception:
            logger.exception("chasing payments failed; trying again")
