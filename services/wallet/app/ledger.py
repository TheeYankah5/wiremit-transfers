"""Moving money. Everything goes through the database's ledger_post() (db/wallet.sql)."""

import json
from decimal import ROUND_DOWN, Decimal

from wiremit_common.kit.database import every, one
from wiremit_common.kit.errors import ApiError

CENT = Decimal("0.01")


def customer(customer_id: int) -> str:
    return f"customer:{customer_id}"


async def post(connection, kind: str, reference: str, *lines: tuple[str, str, Decimal]) -> None:
    """post(c, "TOP_UP", "17", ("system:RAILS", "USD", -50), ("customer:7", "USD", 50))"""
    body = [{"owner": owner, "currency": currency, "amount": str(amount)} for owner, currency, amount in lines]
    await connection.execute("SELECT ledger_post(%s, %s, %s)", (kind, reference, json.dumps(body)))


async def balances(connection, customer_id: int) -> dict[str, Decimal]:
    rows = await every(connection, "SELECT currency, balance FROM ledger_accounts WHERE owner = %s", (customer(customer_id),))
    return {"USD": Decimal("0.00")} | {row["currency"]: row["balance"] for row in rows}


# ── Exchange rates ──────────────────────────────────────────────────────────────────────────────────────────────────


async def _rate(connection, currency: str) -> tuple[Decimal, Decimal]:
    """(units for 1 USD, the share the customer keeps after Wiremit's margin)"""
    if currency == "USD":
        return Decimal(1), Decimal(1)
    row = await one(connection, "SELECT per_usd, margin_percent FROM fx_rates WHERE currency = %s", (currency,))
    if row is None:
        raise ApiError(400, "no_rate", f"There is no exchange rate for {currency}")
    return row["per_usd"], 1 - row["margin_percent"] / 100


async def convert(connection, source: str, target: str, amount: Decimal) -> tuple[Decimal, Decimal]:
    """(what they get, the rate used). Part-cents are dropped, so we never pay out more than the rate allows."""
    if source == target:
        return amount, Decimal(1)
    source_per_usd, keep_a = await _rate(connection, source)
    target_per_usd, keep_b = await _rate(connection, target)
    # Divide last: rounding the rate first and multiplying by it would lose cents on large amounts.
    multiply, divide = target_per_usd * keep_a * keep_b, source_per_usd
    receive = (amount * multiply / divide).quantize(CENT, rounding=ROUND_DOWN)
    return receive, (multiply / divide).quantize(Decimal("0.000001"), rounding=ROUND_DOWN)


async def in_usd(connection, currency: str, amount: Decimal) -> Decimal:
    """What it is worth, for checking limits."""
    per_usd, _ = await _rate(connection, currency)
    return (amount / per_usd).quantize(CENT)
