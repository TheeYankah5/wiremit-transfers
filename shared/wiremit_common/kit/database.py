"""The PostgreSQL connection pool, and the dependency that lends one connection to each request."""
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool


def create_pool(settings, **overrides) -> AsyncConnectionPool:
    connection = {
        "host": settings.db_host,
        "port": settings.db_port,
        "dbname": settings.db_name,
        "user": settings.db_user,
        "password": settings.db_password,
        "connect_timeout": 3,
        "application_name": settings.db_user,
        "options": "-c statement_timeout=5000",     # a runaway query is stopped after 5 seconds
        "row_factory": dict_row,
        **overrides,
    }
    return AsyncConnectionPool(
        kwargs=connection,
        min_size=1,
        max_size=10,
        timeout=3,                                      # wait this long for a connection, then give up with a 503
        check=AsyncConnectionPool.check_connection,     # replace connections that died, e.g. after a database restart
        open=False,
    )


async def get_connection(request: Request) -> AsyncIterator[AsyncConnection]:
    # Leaving this block commits; an exception rolls back.
    async with request.app.state.pool.connection() as connection:
        yield connection


# scope="function" commits before the response is sent, so a client never sees a 201 for a transfer that was not saved.
Connection = Annotated[AsyncConnection, Depends(get_connection, scope="function")]


async def one(connection: AsyncConnection, sql: str, values=()) -> dict | None:
    """Run a query and return its first row, or None."""
    return await (await connection.execute(sql, values)).fetchone()


async def every(connection: AsyncConnection, sql: str, values=()) -> list[dict]:
    """Run a query and return all its rows."""
    return await (await connection.execute(sql, values)).fetchall()
