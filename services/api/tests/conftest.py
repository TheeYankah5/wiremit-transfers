"""
The tests run against a real PostgreSQL and Redis (docker-compose.test.yml), because the constraints, the permissions
and the rate limiter are the things worth testing. The API signs in with its own limited database login, as it does in
production. Before every test the data goes back to seed.sql.
"""
import os
from pathlib import Path

import psycopg
import pytest
import redis
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

SEED = Path("/db/seed.sql").read_text()


@pytest.fixture(scope="session")
def owner():
    """A connection as the database owner, for setting things up and looking behind the API."""
    assert settings.db_name.endswith("_test"), "The tests wipe the database: refusing to run on one not called *_test"
    with psycopg.connect(
        host=settings.db_host, dbname=settings.db_name, user="postgres", password=os.environ["POSTGRES_PASSWORD"], autocommit=True
    ) as connection:
        yield connection


@pytest.fixture(autouse=True)
def fresh_data(owner):
    owner.execute("TRUNCATE customers, recipients, transfers RESTART IDENTITY CASCADE")
    owner.execute(SEED)
    redis.from_url(settings.redis_url).flushdb()


@pytest.fixture
def client():
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def transfer(client):
    """A new PENDING transfer."""
    return client.post("/transfers", json={"customerId": 1, "recipientId": 1, "amount": 100}).json()


@pytest.fixture
def set_status(owner):
    """Settle a transfer behind the API's back, as the back office does."""
    def change(transfer_id, status):
        owner.execute("UPDATE transfers SET status = %s WHERE id = %s", (status, transfer_id))
    return change
