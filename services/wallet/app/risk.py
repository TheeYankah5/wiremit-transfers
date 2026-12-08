"""How much somebody may send, and which transfers an admin should look at first."""

from decimal import Decimal

from wiremit_common.kit.database import one
from wiremit_common.kit.errors import ApiError

from .names import same_person
from .schemas import Person

# Money that left: transfers, and cash taken out at an agent. Failed and cancelled transfers do not count.
_SENT = """
    WITH start AS (SELECT date_trunc('day',   now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare' AS today,
                          date_trunc('month', now() AT TIME ZONE 'Africa/Harare') AT TIME ZONE 'Africa/Harare' AS month),
         out AS (SELECT amount, created_at, true AS is_transfer FROM transfers
                 WHERE customer_id = %(customer)s AND status IN ('PENDING', 'PAID')
                 UNION ALL SELECT usd_value, created_at, false FROM withdrawals WHERE customer_id = %(customer)s AND status = 'PAID')
    SELECT coalesce(sum(amount) FILTER (WHERE created_at >= start.today), 0) AS today,
           coalesce(sum(amount) FILTER (WHERE created_at >= start.month), 0) AS month,
           count(*) FILTER (WHERE is_transfer AND created_at > now() - interval '1 hour') AS last_hour
    FROM start LEFT JOIN out ON true
"""


async def usage(connection, customer: Person) -> dict:
    tier = "VERIFIED" if customer.verified else "UNVERIFIED"
    limit = await one(connection, "SELECT * FROM limits WHERE tier = %s", (tier,))
    sent = await one(connection, _SENT, {"customer": customer.customer_id})
    return {**limit, **sent}


async def check_limits(connection, customer: Person, amount: Decimal) -> dict:
    u = await usage(connection, customer)
    more = "" if customer.verified else " Check your ID to send more."
    for allowed, what in [
        (u["per_transfer"], "in one transfer"),
        (u["per_day"] - u["today"], "today"),
        (u["per_month"] - u["month"], "this month"),
    ]:
        if amount > allowed:
            raise ApiError(403, "over_limit", f"You can send or withdraw up to USD {max(allowed, Decimal(0)):,.2f} {what}.{more}")
    return u


async def reasons_to_flag(connection, amount: Decimal, sent_last_hour: int, typed_name: str, registered_name: str | None) -> list[str]:
    rules = await one(connection, "SELECT * FROM risk_rules")
    reasons = []
    if amount >= rules["large_amount"]:
        reasons.append(f"Large amount: USD {amount}")
    if sent_last_hour + 1 >= rules["many_per_hour"]:
        reasons.append(f"{sent_last_hour + 1} transfers within an hour")
    if registered_name and not same_person(typed_name, registered_name):
        reasons.append(f"Name does not match: sent to {typed_name}, but the account belongs to {registered_name}")
    return reasons
