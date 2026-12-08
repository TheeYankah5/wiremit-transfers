from concurrent.futures import ThreadPoolExecutor

import pytest

VALID = {"customerId": 1, "recipientId": 1, "amount": 100}


def count(owner):
    return owner.execute("SELECT count(*) FROM transfers").fetchone()[0]


def test_a_transfer_is_created_as_pending(client):
    response = client.post("/transfers", json=VALID)
    body = response.json()
    assert response.status_code == 201
    assert {k: body[k] for k in ("customerId", "recipientId", "amount", "fee", "total", "status")} == {
        "customerId": 1, "recipientId": 1, "amount": "100.00", "fee": "3.00", "total": "103.00", "status": "PENDING",
    }
    assert response.headers["location"] == f"/transfers/{body['id']}"
    assert client.get(f"/transfers/{body['id']}").json() == body


@pytest.mark.parametrize(
    ("amount", "fee", "total"),
    [(10, "2.00", "12.00"), (1000, "30.00", "1030.00"), (66.67, "2.00", "68.67"), ("83.50", "2.51", "86.01")],
)
def test_the_fee_and_total_are_worked_out(client, amount, fee, total):
    body = client.post("/transfers", json={**VALID, "amount": amount}).json()
    assert (body["fee"], body["total"]) == (fee, total)


@pytest.mark.parametrize(
    "amount", [9.99, 1000.01, 0, -50, 10.005, "abc", "", None, True, [], "NaN", "Infinity", 1e400],
)
def test_invalid_amounts_are_refused(client, owner, amount):
    before = count(owner)
    # 1e400 is written by hand, because Python's JSON encoder would refuse it.
    raw = '{"customerId": 1, "recipientId": 1, "amount": 1e400}' if amount == 1e400 else None
    response = client.post("/transfers", content=raw, headers={"Content-Type": "application/json"}) if raw else client.post(
        "/transfers", json={**VALID, "amount": amount})
    assert response.status_code == 400
    assert "amount" in response.json()["errors"]
    assert count(owner) == before


@pytest.mark.parametrize(("change", "message"), [
    ({"amount": 5}, "amount: must be between 10 and 1,000 USD"),
    ({"amount": 10.005}, "amount: must have at most 2 decimal places"),
    ({"amount": "ten"}, "amount: must be a number"),
    ({"customerId": "one"}, "customerId: must be a whole number"),
    ({"fee": 0}, "fee: is not a field you can set"),
])
def test_the_message_says_what_is_wrong(client, change, message):
    body = client.post("/transfers", json={**VALID, **change}).json()
    assert (body["code"], body["message"]) == ("invalid_input", message)


@pytest.mark.parametrize("field", ["customerId", "recipientId", "amount"])
def test_every_field_is_required(client, field):
    response = client.post("/transfers", json={k: v for k, v in VALID.items() if k != field})
    assert response.status_code == 400
    assert field in response.json()["errors"]


@pytest.mark.parametrize("bad_id", [0, -1, "1", 1.5, True, None, 2**63])
def test_ids_must_be_positive_whole_numbers(client, bad_id):
    assert client.post("/transfers", json={**VALID, "customerId": bad_id}).status_code == 400


@pytest.mark.parametrize("raw", ["", "{", "[]", "null", '"text"'])
def test_a_broken_body_is_refused(client, raw):
    assert client.post("/transfers", content=raw, headers={"Content-Type": "application/json"}).status_code == 400


@pytest.mark.parametrize("extra", [{"fee": 0}, {"status": "PAID"}, {"total": 1}])
def test_a_client_cannot_set_the_fee_or_status(client, extra):
    assert client.post("/transfers", json={**VALID, **extra}).status_code == 400


def test_the_customer_must_exist(client):
    response = client.post("/transfers", json={**VALID, "customerId": 999})
    assert response.status_code == 400
    assert response.json()["message"] == "Customer 999 does not exist"


@pytest.mark.parametrize("recipient", [3, 999])     # 3 is another customer's recipient
def test_the_recipient_must_belong_to_the_customer(client, recipient):
    response = client.post("/transfers", json={**VALID, "recipientId": recipient})
    assert response.status_code == 400
    assert response.json()["message"] == f"Recipient {recipient} does not belong to customer 1"


class TestIdempotency:
    HEADERS = {"Idempotency-Key": "order-12345"}

    def test_a_retry_returns_the_same_transfer(self, client, owner):
        first = client.post("/transfers", json=VALID, headers=self.HEADERS)
        before = count(owner)
        second = client.post("/transfers", json=VALID, headers=self.HEADERS)
        assert second.status_code == 201
        assert second.json() == first.json()
        assert second.headers["idempotent-replayed"] == "true"
        assert count(owner) == before

    def test_a_key_cannot_be_reused_for_something_else(self, client):
        client.post("/transfers", json=VALID, headers=self.HEADERS)
        assert client.post("/transfers", json={**VALID, "amount": 500}, headers=self.HEADERS).status_code == 409

    def test_two_customers_can_use_the_same_key(self, client):
        client.post("/transfers", json=VALID, headers=self.HEADERS)
        other = client.post("/transfers", json={"customerId": 2, "recipientId": 3, "amount": 500}, headers=self.HEADERS)
        assert other.status_code == 201

    def test_the_same_request_ten_times_at_once_pays_once(self, client, owner):
        before = count(owner)
        with ThreadPoolExecutor(10) as pool:
            responses = list(pool.map(lambda _: client.post("/transfers", json=VALID, headers=self.HEADERS), range(10)))
        assert {r.status_code for r in responses} == {201}
        assert len({r.json()["id"] for r in responses}) == 1
        assert count(owner) == before + 1
