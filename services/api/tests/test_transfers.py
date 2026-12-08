from concurrent.futures import ThreadPoolExecutor

import pytest


def test_get_one(client, transfer):
    response = client.get(f"/transfers/{transfer['id']}")
    assert response.status_code == 200
    assert response.json() == transfer


def test_get_a_transfer_that_does_not_exist(client):
    response = client.get("/transfers/999999")
    assert response.status_code == 404
    assert response.json()["message"] == "Transfer 999999 does not exist"


@pytest.mark.parametrize("bad_id", ["abc", "0", "-1", "1.5", "99999999999999999999"])
def test_get_with_a_bad_id(client, bad_id):
    assert client.get(f"/transfers/{bad_id}").status_code == 400


def test_cancel(client, transfer):
    response = client.patch(f"/transfers/{transfer['id']}/cancel")
    assert response.status_code == 200
    assert response.json() == {**transfer, "status": "CANCELLED"}
    assert client.get(f"/transfers/{transfer['id']}").json()["status"] == "CANCELLED"


@pytest.mark.parametrize("status", ["PAID", "FAILED", "CANCELLED"])
def test_only_pending_can_be_cancelled(client, transfer, set_status, status):
    set_status(transfer["id"], status)
    response = client.patch(f"/transfers/{transfer['id']}/cancel")
    assert response.status_code == 409
    assert status in response.json()["message"]
    assert client.get(f"/transfers/{transfer['id']}").json()["status"] == status


def test_a_transfer_that_is_being_paid_out_cannot_be_cancelled(client, transfer, owner):
    owner.execute("UPDATE transfers SET payout_started_at = now() WHERE id = %s", (transfer["id"],))
    response = client.patch(f"/transfers/{transfer['id']}/cancel")
    assert (response.status_code, response.json()["code"]) == (409, "being_paid")


def test_cancel_a_transfer_that_does_not_exist(client):
    assert client.patch("/transfers/999999/cancel").status_code == 404


def test_ten_cancels_at_once_succeed_exactly_once(client, transfer):
    with ThreadPoolExecutor(10) as pool:
        codes = list(pool.map(lambda _: client.patch(f"/transfers/{transfer['id']}/cancel").status_code, range(10)))
    assert sorted(codes) == [200] + [409] * 9


@pytest.mark.parametrize(("amount", "fee", "total"), [("10", "2.00", "12.00"), ("100", "3.00", "103.00")])
def test_quote(client, amount, fee, total):
    body = client.get("/quotes", params={"amount": amount}).json()
    assert (body["fee"], body["total"]) == (fee, total)


def test_quote_refuses_a_bad_amount(client):
    assert client.get("/quotes", params={"amount": "5"}).status_code == 400


class TestCustomerTransfers:
    def test_newest_first(self, client, transfer):
        transfers = client.get("/customers/1/transfers").json()
        dates = [t["createdAt"] for t in transfers]
        assert transfers[0] == transfer
        assert dates == sorted(dates, reverse=True)
        assert {t["customerId"] for t in transfers} == {1}

    def test_filter_by_status(self, client):
        everything = client.get("/customers/1/transfers").json()
        pending = client.get("/customers/1/transfers", params={"status": "PENDING"}).json()
        assert 0 < len(pending) < len(everything)
        assert {t["status"] for t in pending} == {"PENDING"}

    def test_an_unknown_status_is_refused(self, client):
        assert client.get("/customers/1/transfers", params={"status": "LOST"}).status_code == 400

    def test_a_customer_with_no_transfers(self, client):
        response = client.get("/customers/5/transfers")
        assert (response.status_code, response.json()) == (200, [])

    def test_a_customer_who_does_not_exist(self, client):
        assert client.get("/customers/999/transfers").status_code == 404

    def test_pages(self, client):
        everything = client.get("/customers/1/transfers").json()
        page = client.get("/customers/1/transfers", params={"limit": 2, "offset": 1})
        assert page.json() == everything[1:3]
        assert page.headers["x-total-count"] == str(len(everything))
