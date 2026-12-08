"""
Demo accounts, so that there is something to show. Run once at start-up; does nothing if they exist. Everybody's password
is DEMO_PASSWORD.  python -m app.seed
"""

import asyncio
import os
from datetime import date

import psycopg
from psycopg.rows import dict_row

from wiremit_common.kit.database import one

from . import ledger, vault
from .config import settings
from .schemas import IdDetails
from .security import hash_password

ADMIN, TELLER = "+263770000011", "+263770000010"
TARIRO, FARAI, NYASHA = 1, 2, 5  # customers in db/seed.sql


async def main() -> None:
    async with await psycopg.AsyncConnection.connect(
        host=settings.db_host,
        port=settings.db_port,
        dbname=settings.db_name,
        user=settings.db_user,
        password=settings.db_password,
        row_factory=dict_row,
    ) as connection:
        if await one(connection, "SELECT 1 FROM users WHERE phone = %s", (ADMIN,)):
            print("Demo accounts already exist")
            return
        password = await hash_password(os.environ["DEMO_PASSWORD"])
        for role, name, phone in (("ADMIN", "Tendai Admin", ADMIN), ("TELLER", "Ruva Teller", TELLER)):
            await connection.execute(
                "INSERT INTO users (role, full_name, phone, password_hash) VALUES (%s, %s, %s, %s)", (role, name, phone, password)
            )
        # Tariro and Farai have had their ID checked; Nyasha has not.
        await connection.execute(
            """
            INSERT INTO users (role, customer_id, full_name, phone, password_hash, verified_at)
            SELECT 'CUSTOMER', id, full_name, phone, %s, CASE WHEN id <> %s THEN now() END FROM customers WHERE id = ANY(%s) ORDER BY id
            """,
            (password, NYASHA, [TARIRO, FARAI, NYASHA]),
        )
        for customer, number, born in ((TARIRO, "63123456B42", date(1994, 6, 14)), (FARAI, "08765432S08", date(1988, 1, 30))):
            details = IdDetails(
                id_number=number,
                full_name={TARIRO: "Tariro Moyo", FARAI: "Farai Ndlovu"}[customer],
                date_of_birth=born,
                place_of_birth="Harare",
                village_of_origin="Chiweshe",
                date_of_issue=date(2015, 3, 2),
            )
            await connection.execute(
                """
                INSERT INTO kyc_checks (user_id, method, status, details, decided_by)
                SELECT u.id, 'IN_PERSON', 'VERIFIED', %s, s.id FROM users u, users s WHERE u.customer_id = %s AND s.phone = %s
                """,
                (vault.lock(details), customer, TELLER),
            )
        await ledger.post(
            connection,
            "TOP_UP",
            "demo",
            ("system:RAILS", "USD", -2500),
            (ledger.customer(TARIRO), "USD", 2500),
            ("system:RAILS", "ZAR", -1800),
            (ledger.customer(TARIRO), "ZAR", 1800),
            ("system:RAILS", "USD", -100),
            (ledger.customer(FARAI), "USD", 100),
        )
        print("Created the demo accounts")


if __name__ == "__main__":
    asyncio.run(main())
