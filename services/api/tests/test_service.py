"""Health, rate limits, security headers, and what happens when something breaks."""
import time
from decimal import Decimal
from types import SimpleNamespace

import psycopg
import pytest
import redis.asyncio as redis

from app.config import settings
from app.main import app
from wiremit_common.fees import calculate_fee
from wiremit_common.kit.database import create_pool

VALID = {"customerId": 1, "recipientId": 1, "amount": 100}


@pytest.fixture
def broken_database(client):
    """Point the API at a port where nothing is listening."""
    async def broken():
        pool = create_pool(settings, port=1)
        pool.timeout = 0.3
        await pool.open()
        return pool
    good = app.state.pool
    bad = client.portal.call(broken)
    app.state.pool = bad
    yield
    app.state.pool = good
    client.portal.call(bad.close)


def test_health(client):
    response = client.get("/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_health_when_the_database_is_down(client, broken_database):
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["status"] == "error"


def test_other_endpoints_when_the_database_is_down(client, broken_database):
    response = client.get("/transfers/1")
    assert response.status_code == 503
    assert response.json()["code"] == "unavailable"


class TestRateLimit:
    def test_too_many_transfers_are_refused(self, client, monkeypatch):
        monkeypatch.setattr(settings, "rate_limit_create", "3/hour")
        codes = [client.post("/transfers", json=VALID).status_code for _ in range(5)]
        assert codes == [201, 201, 201, 429, 429]

    def test_a_refusal_says_when_to_retry(self, client, monkeypatch):
        monkeypatch.setattr(settings, "rate_limit_create", "1/hour")
        client.post("/transfers", json=VALID)
        response = client.post("/transfers", json=VALID)
        assert response.json()["code"] == "rate_limited"
        assert 1 <= int(response.headers["retry-after"]) <= 3600

    def test_a_refused_request_saves_nothing(self, client, owner, monkeypatch):
        monkeypatch.setattr(settings, "rate_limit_create", "1/hour")
        client.post("/transfers", json=VALID)
        before = owner.execute("SELECT count(*) FROM transfers").fetchone()
        client.post("/transfers", json=VALID)
        assert owner.execute("SELECT count(*) FROM transfers").fetchone() == before

    def test_the_allowance_comes_back(self, client, monkeypatch):
        monkeypatch.setattr(settings, "rate_limit_create", "1/hour")
        assert [client.post("/transfers", json=VALID).status_code for _ in range(2)] == [201, 429]
        an_hour_later = time.time() + 3601
        monkeypatch.setattr("wiremit_common.kit.ratelimit.time", SimpleNamespace(time=lambda: an_hour_later))
        assert client.post("/transfers", json=VALID).status_code == 201

    def test_callers_have_separate_allowances(self, client, monkeypatch):
        monkeypatch.setattr(settings, "rate_limit_create", "1/hour")
        callers = ["10.0.0.1", "10.0.0.1", "10.0.0.2"]
        codes = [client.post("/transfers", json=VALID, headers={"X-Real-IP": ip}).status_code for ip in callers]
        assert codes == [201, 429, 201]

    def test_health_is_never_limited(self, client, monkeypatch):
        monkeypatch.setattr(settings, "rate_limit_read", "1/min")
        assert {client.get("/health").status_code for _ in range(5)} == {200}

    def test_requests_are_let_through_when_redis_is_down(self, client):
        good = app.state.redis
        app.state.redis = redis.from_url("redis://localhost:1", socket_connect_timeout=0.2)
        response = client.post("/transfers", json=VALID)
        app.state.redis = good
        assert response.status_code == 201


def test_security_headers_are_on_every_answer(client):
    for path in ("/health", "/transfers/999999", "/nowhere"):
        headers = client.get(path).headers
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["x-frame-options"] == "DENY"
        assert headers["cache-control"] == "no-store"


def test_errors_carry_the_request_id(client):
    response = client.get("/transfers/999999", headers={"X-Request-ID": "trace-me-12345"})
    assert response.headers["x-request-id"] == response.json()["requestId"] == "trace-me-12345"


def test_an_unexpected_error_does_not_leak_details(client, monkeypatch):
    def explode(amount):
        raise RuntimeError("secret detail")
    monkeypatch.setattr("app.routers.transfers.calculate_fee", explode)
    response = client.post("/transfers", json=VALID)
    assert response.status_code == 500
    assert "secret" not in response.text
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.json()["code"] == "server_error"


class TestDatabaseRules:
    """The API's own database login cannot do harm, even if the API were taken over."""

    @pytest.mark.parametrize("sql", [
        "DELETE FROM transfers",
        "UPDATE transfers SET amount = 1000 WHERE status = 'PENDING'",
        "UPDATE customers SET email = 'x@example.com'",
        "INSERT INTO transfers (customer_id, recipient_id, amount, fee, status) VALUES (1, 1, 100, 3, 'PAID')",
        "CREATE TABLE public.oops (id int)",
    ])
    def test_the_api_login_is_limited(self, sql):
        login = {"user": settings.db_user, "password": settings.db_password}
        with psycopg.connect(host=settings.db_host, dbname=settings.db_name, **login) as connection:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                connection.execute(sql)

    def test_a_settled_transfer_can_never_change(self, owner):
        with pytest.raises(psycopg.errors.CheckViolation):
            owner.execute("UPDATE transfers SET status = 'PENDING' WHERE status = 'PAID'")

    def test_the_sample_data_follows_the_fee_rule(self, owner):
        for amount, fee in owner.execute("SELECT amount, fee FROM transfers"):
            assert fee == calculate_fee(Decimal(amount))


def test_the_docs_describe_the_errors_we_really_send(client):
    operation = client.get("/openapi.json").json()["paths"]["/transfers"]["post"]
    assert "400" in operation["responses"]
    assert "422" not in operation["responses"]


class TestApiKey:
    def test_not_needed_by_default(self, client):
        assert client.get("/transfers/1").status_code == 200

    @pytest.mark.parametrize(("sent", "status"), [("right-key", 200), ("wrong-key", 401), (None, 401)])
    def test_needed_once_it_is_set(self, client, monkeypatch, sent, status):
        monkeypatch.setattr(settings, "api_key", "right-key")
        headers = {"X-API-Key": sent} if sent else {}
        assert client.get("/transfers/1", headers=headers).status_code == status
        assert client.get("/customers/1/transfers", headers=headers).status_code == status
        assert client.get("/health").status_code == 200
