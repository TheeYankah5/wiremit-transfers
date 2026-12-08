"""
A real PostgreSQL and Redis, and the real sandbox for EcoCash, SMS, cards and Idswyft (docker-compose.test.yml).
Before every test the data goes back to seed.sql plus the demo accounts.
"""
import asyncio
import os
import re
import time
from pathlib import Path

import httpx2
import psycopg
import pytest
import redis
from fastapi.testclient import TestClient

from app import main, providers, security, seed
from app.config import settings
from app.delivery import chase_once
from app.main import app

SEED = Path("/db/seed.sql").read_text()
RULES = re.search(r"INSERT INTO limits .*?;", Path("/db/wallet.sql").read_text())[0]
PASSWORD = os.environ["DEMO_PASSWORD"]
JPEG = b"\xff\xd8\xff\xe0 not really a photo"
TARIRO, FARAI, NYASHA = "+263770000001", "+263770000002", "+263770000005"
TELLER, ADMIN = seed.TELLER, seed.ADMIN


@pytest.fixture(scope="session")
def owner():
    assert settings.db_name.endswith("_test"), "The tests wipe the database: refusing to run on one not called *_test"
    with psycopg.connect(
        host=settings.db_host, dbname=settings.db_name, user="postgres", password=os.environ["POSTGRES_PASSWORD"], autocommit=True
    ) as connection:
        yield connection


@pytest.fixture(scope="session", autouse=True)
def quick_passwords():
    """Real password hashing is slow on purpose."""
    import hashlib
    security._scrypt = lambda password, salt: hashlib.sha256(salt + password.encode()).digest()


@pytest.fixture(autouse=True)
def fresh_data(owner, quick_passwords):
    owner.execute("TRUNCATE customers, recipients, transfers, users, ledger_accounts, ledger_journals, limits RESTART IDENTITY CASCADE")
    owner.execute(SEED)
    owner.execute(RULES)
    owner.execute("UPDATE risk_rules SET large_amount = 800, many_per_hour = 50")
    owner.execute("UPDATE fx_rates SET margin_percent = 1.5, per_usd = CASE currency WHEN 'ZWG' THEN 26.5 WHEN 'ZAR' THEN 17.2 ELSE 0.75 END")
    redis.from_url(settings.redis_url).flushdb()
    asyncio.run(seed.main())
    yield
    # Whatever a test did, no money may have been made or lost.
    assert owner.execute("SELECT currency, sum(balance) FROM ledger_accounts GROUP BY 1 HAVING sum(balance) <> 0").fetchall() == []
    wrong = "SELECT a.id FROM ledger_accounts a LEFT JOIN ledger_entries e ON e.account_id = a.id GROUP BY a.id HAVING a.balance <> coalesce(sum(e.amount), 0)"
    assert owner.execute(wrong).fetchall() == []
    # Every unused voucher is covered.
    unused = "SELECT currency, sum(amount) FROM vouchers WHERE status = 'UNUSED' GROUP BY 1 ORDER BY 1"
    covered = "SELECT currency, balance FROM ledger_accounts WHERE owner = 'system:VOUCHERS' AND balance <> 0 ORDER BY 1"
    assert owner.execute(unused).fetchall() == owner.execute(covered).fetchall()
    # And exactly the undecided transfers' money is set aside.
    held = owner.execute("SELECT coalesce(sum(balance), 0) FROM ledger_accounts WHERE owner = 'system:HELD'").fetchone()
    assert held == owner.execute("""SELECT coalesce(sum(t.total), 0) FROM transfers t JOIN transfer_details d ON d.transfer_id = t.id
                                    WHERE t.status = 'PENDING' AND d.held""").fetchone()


@pytest.fixture(scope="session")
def running():
    # The loop that chases payments would get in the way of resetting the data, so the tests run it by hand (eventually).
    providers.CHECK_EVERY_SECONDS = 0.05
    main.chase = lambda pool, providers: asyncio.sleep(0)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


class Visitor:
    """Somebody with their own browser (cookie)."""

    def __init__(self, client):
        self.client, self.cookie = client, None

    def call(self, method, path, body=None, **kwargs):
        self.client.cookies.clear()
        headers = kwargs.pop("headers", {})
        if self.cookie:
            headers["Cookie"] = f"{security.COOKIE}={self.cookie}"
        response = self.client.request(method, "/v1" + path, json=body, headers=headers, **kwargs)
        self.cookie = response.cookies.get(security.COOKIE) or self.cookie
        self.client.cookies.clear()
        return response

    def get(self, path, **kwargs):
        return self.call("GET", path, **kwargs)

    def post(self, path, body=None, **kwargs):
        return self.call("POST", path, body, **kwargs)

    def usd(self, currency="USD"):
        wallets = self.get("/wallets").json()["wallets"]
        return next((w["balance"] for w in wallets if w["currency"] == currency), "0.00")

    def send(self, key=None, **changes):
        body = {"recipientName": "Farai Ndlovu", "recipientPhone": FARAI, "amount": "100", "method": "WALLET", **changes}
        return self.post("/sends", body, headers={"Idempotency-Key": key or f"test-key-{time.monotonic_ns()}"})

    def check_identity(self, selfie=JPEG):
        return self.post("/identity", files={"front": ("f.jpg", JPEG), "selfie": ("s.jpg", selfie)})


@pytest.fixture
def visitor(running):
    return lambda: Visitor(running)


@pytest.fixture
def sign_in(visitor):
    def go(phone):
        who = visitor()
        response = who.post("/auth/sign-in", {"phone": phone, "password": PASSWORD})
        assert response.status_code == 200, response.text
        return who
    return go


@pytest.fixture
def tariro(sign_in):
    return sign_in(TARIRO)


@pytest.fixture
def nyasha(sign_in):
    return sign_in(NYASHA)


@pytest.fixture
def teller(sign_in):
    return sign_in(TELLER)


@pytest.fixture
def admin(sign_in):
    return sign_in(ADMIN)


@pytest.fixture
def sandbox():
    with httpx2.Client(base_url=settings.sandbox_url) as client:
        yield client


@pytest.fixture
def last_sms(sandbox):
    return lambda phone: sandbox.get("/sms", params={"to": phone}).json()[0]["text"]


@pytest.fixture
def code_in(last_sms):
    return lambda phone: re.search(r"\b\d{6,8}\b", last_sms(phone))[0]


@pytest.fixture
def register(visitor, code_in):
    def go(name, phone, password="a-password"):
        who = visitor()
        assert who.post("/auth/register", {"fullName": name, "phone": phone, "password": password}).status_code == 202
        response = who.post("/auth/register/confirm", {"phone": phone, "code": code_in(phone)})
        assert response.status_code == 201, response.text
        return who
    return go


@pytest.fixture
def eventually(running):
    """Wait until something is so, chasing payments meanwhile."""

    def go(check, seconds=15):
        deadline = time.monotonic() + seconds
        while not (result := check()):
            assert time.monotonic() < deadline, "It never happened"
            time.sleep(0.2)
            running.portal.call(chase_once, app.state.pool, app.state.providers)
        return result

    return go


