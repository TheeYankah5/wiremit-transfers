import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import FARAI, NYASHA, PASSWORD, TARIRO

from app.config import settings
from wiremit_common import signing

STRANGER = "+263773334445"      # has no Wiremit account
ID = {"idKind": "NATIONAL_ID", "idNumber": "63-123457 C 42"}
FULL_ID = {**ID, "dateOfBirth": "1994-06-14", "placeOfBirth": "Harare", "villageOfOrigin": "Chiweshe"}


class TestSendingToAWallet:
    def test_it_arrives_at_once(self, tariro, sign_in, last_sms):
        sent = tariro.send().json()
        assert (sent["status"], sent["fee"], sent["total"]) == ("PAID", "3.00", "103.00")
        assert tariro.usd() == "2397.00"
        assert sign_in(FARAI).usd() == "200.00"
        assert "Tariro Moyo sent you USD 100.00" in last_sms(FARAI)

    def test_it_is_an_ordinary_transfer_too(self, tariro, owner):
        """The app and the brief's API share one table."""
        sent = tariro.send().json()
        row = owner.execute("SELECT customer_id, amount, fee, total, status FROM transfers WHERE id = %s", (sent["id"],)).fetchone()
        assert [str(v) for v in row] == ["1", "100.00", "3.00", "103.00", "PAID"]

    def test_in_another_currency(self, tariro, sign_in):
        sent = tariro.send(receiveCurrency="ZAR").json()
        assert (sent["receiveAmount"], sent["rate"]) == ("1694.20", "16.942000")      # 100 x 17.20, less 1.5%
        assert sign_in(FARAI).usd("ZAR") == "1694.20"

    def test_the_rate_must_be_the_one_they_were_shown(self, tariro, admin):
        admin.call("PUT", "/staff/rates/ZAR", {"perUsd": "16", "marginPercent": "1.5"})
        response = tariro.send(receiveCurrency="ZAR", expected="1694.20")
        assert (response.status_code, response.json()["code"]) == (409, "rate_changed")
        assert tariro.usd() == "2500.00"

    def test_not_enough_money(self, sign_in):
        farai = sign_in(FARAI)      # has 100; 100 plus the fee is 103
        response = farai.send(recipientName="Tariro Moyo", recipientPhone=TARIRO)
        assert (response.status_code, response.json()["code"]) == (409, "not_enough_money")
        assert farai.usd() == "100.00"
        assert all(s["method"] is None for s in farai.get("/sends").json())     # only those in seed.sql

    def test_the_same_request_ten_times_at_once_pays_once(self, tariro):
        with ThreadPoolExecutor(10) as pool:
            responses = list(pool.map(lambda _: tariro.send(key="only-once-please"), range(10)))
        assert {r.status_code for r in responses} == {201}
        assert len({r.json()["id"] for r in responses}) == 1
        assert tariro.usd() == "2397.00"

    def test_five_at_once_cannot_spend_the_same_money(self, owner, sign_in):
        farai = sign_in(FARAI)      # 100 is enough for one transfer of 60 (61.80 is a guess too many), not five
        with ThreadPoolExecutor(5) as pool:
            codes = list(pool.map(lambda i: farai.send(key=f"at-once-{i}", recipientName="Tariro Moyo", recipientPhone=TARIRO, amount="60").status_code, range(5)))
        assert sorted(codes) == [201, 409, 409, 409, 409]
        assert farai.usd() == "38.00"

    @pytest.mark.parametrize("changes", [
        {"amount": "9.99"}, {"amount": "1000.01"}, {"amount": True}, {"recipientPhone": "hello"}, {"recipientName": "X"}, {"method": "PIGEON"},
        {"method": "INNBUCKS", "receiveCurrency": "ZWG"}, {"method": "BANK"}, {"payFrom": "ECOCASH"}, {"fee": "0"}, {"recipientPhone": TARIRO},
    ])
    def test_invalid_input(self, tariro, changes):
        assert tariro.send(**changes).status_code == 400
        assert tariro.usd() == "2500.00"

    def test_a_key_is_needed(self, tariro):
        body = {"recipientName": "Farai Ndlovu", "recipientPhone": FARAI, "amount": "100", "method": "WALLET"}
        assert tariro.post("/sends", body).status_code == 400

    def test_transfers_made_with_the_briefs_api_are_listed_too(self, tariro, owner):
        ids = {row[0] for row in owner.execute("SELECT id FROM transfers WHERE customer_id = 1")}
        assert {s["id"] for s in tariro.get("/sends").json()} == ids

    def test_nobody_sees_anybody_elses(self, tariro, sign_in):
        sent = tariro.send().json()["id"]
        farai = sign_in(FARAI)
        assert farai.get(f"/sends/{sent}").status_code == 404
        assert farai.post(f"/sends/{sent}/cancel").status_code == 404


class TestWhoeverReceives:
    def test_without_an_account_they_open_one_and_check_their_id(self, tariro, register, last_sms, eventually):
        sent = tariro.send(recipientName="Rumbi Gwatidzo", recipientPhone=STRANGER).json()
        assert (sent["status"], sent["stage"]) == ("PENDING", "WAITING_FOR_ACCOUNT")
        assert "open an account" in last_sms(STRANGER)

        rumbi = register("Rumbi Gwatidzo", STRANGER)
        assert tariro.get(f"/sends/{sent['id']}").json()["stage"] == "WAITING_FOR_ID"
        assert rumbi.usd() == "0.00"

        rumbi.check_identity()
        eventually(lambda: rumbi.usd() == "100.00")
        assert tariro.get(f"/sends/{sent['id']}").json()["status"] == "PAID"

    def test_without_an_account_they_take_their_id_and_code_to_an_agent(self, tariro, teller, code_in, last_sms):
        sent = tariro.send(recipientName="Rumbi Gwatidzo", recipientPhone=STRANGER).json()
        claim = {"phone": STRANGER, "code": code_in(STRANGER)}
        assert teller.post("/staff/claims/look-up", claim).json()["amount"] == "100.00"
        assert teller.post("/staff/claims/pay", {**claim, **ID, "nameOnId": "RUMBI GWATIDZO"}).status_code == 200
        assert tariro.get(f"/sends/{sent['id']}").json()["status"] == "PAID"
        assert "has collected" in last_sms(TARIRO)
        assert teller.post("/staff/claims/pay", {**claim, **ID, "nameOnId": "RUMBI GWATIDZO"}).status_code == 404     # once only

    def test_or_the_agent_opens_an_account_for_them(self, tariro, teller, visitor, code_in):
        tariro.send(recipientName="Rumbi Gwatidzo", recipientPhone=STRANGER)
        assert teller.post("/staff/customers", {"phone": STRANGER, **FULL_ID, "nameOnId": "Rumbi Gwatidzo"}).json()["verified"] is True
        rumbi = visitor()       # chooses a password, with a code to their own phone
        rumbi.post("/auth/reset", {"phone": STRANGER})
        rumbi.post("/auth/reset/confirm", {"phone": STRANGER, "code": code_in(STRANGER), "password": "my-own-choice"})
        assert rumbi.usd() == "100.00"

    def test_with_an_unchecked_account_they_bring_their_id_to_an_agent(self, tariro, teller, nyasha):
        sent = tariro.send(recipientName="Nyasha Banda", recipientPhone=NYASHA).json()
        assert sent["stage"] == "WAITING_FOR_ID"
        them = nyasha.get("/auth/me").json()["id"]
        assert teller.post(f"/staff/customers/{them}/verify", {**FULL_ID, "nameOnId": "Somebody Else"}).json()["code"] == "name_mismatch"
        assert nyasha.usd() == "0.00"
        assert teller.post(f"/staff/customers/{them}/verify", {**FULL_ID, "nameOnId": "NYASHA BANDA"}).status_code == 200
        assert nyasha.usd() == "100.00"

    def test_cash_needs_the_code_and_the_right_name(self, tariro, teller, code_in):
        tariro.send(recipientName="Rumbi Gwatidzo", recipientPhone=STRANGER, method="CASH")
        code = code_in(STRANGER)
        wrong = f"{(int(code) + 1) % 100_000_000:08}"
        assert teller.post("/staff/claims/pay", {"phone": STRANGER, "code": wrong, **ID, "nameOnId": "Rumbi Gwatidzo"}).status_code == 404
        assert teller.post("/staff/claims/pay", {"phone": STRANGER, "code": code, **ID, "nameOnId": "John Smith"}).json()["code"] == "name_mismatch"
        assert teller.post("/staff/claims/pay", {"phone": STRANGER, "code": code, **ID, "nameOnId": "Rumbi Gwatidzo"}).status_code == 200

    def test_guessing_codes_is_stopped(self, teller):
        codes = [teller.post("/staff/claims/look-up", {"phone": STRANGER, "code": f"{i:08}"}).status_code for i in range(11)]
        assert codes == [404] * 10 + [429]

    def test_the_sender_can_cancel_while_it_waits(self, tariro, teller, code_in):
        sent = tariro.send(recipientName="Rumbi Gwatidzo", recipientPhone=STRANGER).json()
        assert tariro.usd() == "2397.00"
        assert tariro.post(f"/sends/{sent['id']}/cancel").json()["status"] == "CANCELLED"
        assert tariro.usd() == "2500.00"
        assert teller.post("/staff/claims/look-up", {"phone": STRANGER, "code": code_in(STRANGER)}).status_code == 404

    def test_cancelling_with_the_briefs_api_gives_the_money_back_too(self, tariro, owner):
        sent = tariro.send(recipientName="Rumbi Gwatidzo", recipientPhone=STRANGER).json()
        owner.execute("SET ROLE wiremit_api")       # with the same limited rights
        owner.execute("UPDATE transfers SET status = 'CANCELLED' WHERE id = %s AND status = 'PENDING'", (sent["id"],))
        owner.execute("RESET ROLE")
        assert tariro.usd() == "2500.00"

    def test_a_collection_and_a_cancellation_at_once(self, tariro, teller, code_in):
        sent = tariro.send(recipientName="Rumbi Gwatidzo", recipientPhone=STRANGER, method="CASH").json()
        pay = {"phone": STRANGER, "code": code_in(STRANGER), **ID, "nameOnId": "Rumbi Gwatidzo"}
        with ThreadPoolExecutor(2) as pool:
            paid = pool.submit(teller.post, "/staff/claims/pay", pay)
            cancelled = pool.submit(tariro.post, f"/sends/{sent['id']}/cancel")
        assert sorted([paid.result().status_code, cancelled.result().status_code]) in ([200, 404], [200, 409])


class TestMobileMoneyAndBanks:
    @pytest.mark.parametrize("method", ["ECOCASH", "ONEMONEY", "INNBUCKS", "OMARI"])
    def test_paying_out(self, tariro, method):
        assert tariro.send(recipientName="Chipo Moyo", recipientPhone="0780000001", method=method).json()["status"] == "PAID"

    def test_paying_out_to_a_bank(self, tariro):
        sent = tariro.send(recipientName="Chipo Moyo", recipientPhone="0780000001", method="BANK", account="1234567890", receiveCurrency="ZWG").json()
        assert (sent["status"], sent["receiveAmount"]) == ("PAID", "2610.25")

    def test_an_account_that_does_not_exist(self, tariro):
        assert tariro.send(recipientName="Chipo Moyo", recipientPhone="0780000100", method="ECOCASH").json()["code"] == "no_such_account"

    def test_while_there_is_no_answer_it_cannot_be_cancelled(self, tariro, owner):
        sent = tariro.send(recipientName="Chipo Moyo", recipientPhone="0780000199", method="ECOCASH").json()
        assert (sent["status"], sent["stage"], sent["canCancel"]) == ("PENDING", "SENDING", False)
        assert tariro.post(f"/sends/{sent['id']}/cancel").json()["code"] == "too_late"
        owner.execute("UPDATE transfers SET status = 'FAILED' WHERE id = %s", (sent["id"],))

    def test_when_the_provider_is_down_the_money_is_not_given_back_too_soon(self, tariro, monkeypatch, eventually):
        monkeypatch.setattr(settings, "sandbox_url", "http://localhost:1")
        sent = tariro.send(recipientName="Chipo Moyo", recipientPhone="0780000001", method="ECOCASH").json()
        assert (sent["status"], tariro.usd()) == ("PENDING", "2397.00")
        monkeypatch.undo()
        eventually(lambda: tariro.get(f"/sends/{sent['id']}").json()["status"] == "PAID")

    def test_adding_money(self, nyasha, eventually):
        top_up = nyasha.post("/top-ups", {"source": "ECOCASH", "account": NYASHA, "amount": "40"}).json()
        assert (top_up["status"], nyasha.usd()) == ("PENDING", "0.00")
        eventually(lambda: nyasha.get(f"/top-ups/{top_up['id']}").json()["status"] == "PAID")
        assert nyasha.usd() == "40.00"

    def test_adding_money_that_is_refused(self, nyasha, eventually):
        top_up = nyasha.post("/top-ups", {"source": "ONEMONEY", "account": "0710000100", "amount": "40"}).json()
        done = eventually(lambda: (t := nyasha.get(f"/top-ups/{top_up['id']}").json())["status"] == "FAILED" and t)
        assert done["reason"] == "Not enough money in the account"
        assert nyasha.usd() == "0.00"

    def test_sending_straight_from_ecocash_to_a_wallet(self, tariro, sign_in, eventually):
        sent = tariro.send(payFrom="ECOCASH", payAccount=TARIRO).json()
        assert (sent["status"], sent["stage"]) == ("PENDING", "AWAITING_PAYMENT")
        eventually(lambda: tariro.get(f"/sends/{sent['id']}").json()["status"] == "PAID")
        assert tariro.usd() == "2500.00"        # the wallet was not touched
        assert sign_in(FARAI).usd() == "200.00"

    def test_sending_from_ecocash_without_enough_money_there(self, tariro, eventually):
        sent = tariro.send(payFrom="ECOCASH", payAccount="0770000100").json()
        done = eventually(lambda: (s := tariro.get(f"/sends/{sent['id']}").json())["status"] == "FAILED" and s)
        assert done["note"] == "Not enough money in the account"
        assert tariro.usd() == "2500.00"

    def test_cancelled_just_before_the_payment_arrives_it_goes_to_the_wallet(self, tariro, eventually):
        sent = tariro.send(payFrom="ECOCASH", payAccount=TARIRO).json()
        assert tariro.post(f"/sends/{sent['id']}/cancel").json()["status"] == "CANCELLED"
        eventually(lambda: tariro.usd() == "2603.00")

    def test_a_payment_reported_many_times_is_booked_once(self, nyasha, running, eventually):
        from app.delivery import chase_once
        from app.main import app
        top_up = nyasha.post("/top-ups", {"source": "ECOCASH", "account": NYASHA, "amount": "40"}).json()
        time.sleep(3.2)
        for _ in range(3):
            running.portal.call(chase_once, app.state.pool, app.state.providers)
        eventually(lambda: nyasha.get(f"/top-ups/{top_up['id']}").json()["status"] == "PAID")
        assert nyasha.usd() == "40.00"


class TestLookingUpNames:
    @pytest.mark.parametrize(("body", "status", "name"), [
        ({"method": "WALLET", "phone": FARAI}, "FOUND", "Farai N."),
        ({"method": "WALLET", "phone": STRANGER}, "NO_ACCOUNT", None),
        ({"method": "ECOCASH", "phone": "0780000001"}, "FOUND", "Chipo M."),
        ({"method": "ECOCASH", "phone": "0780000100"}, "NO_ACCOUNT", None),
        ({"method": "ECOCASH", "phone": STRANGER}, "UNKNOWN", None),
        ({"method": "BANK", "phone": STRANGER, "account": "1234567890"}, "FOUND", "Chipo M."),
        ({"method": "CASH", "phone": STRANGER}, "UNKNOWN", None),
    ])
    def test_look_up(self, tariro, body, status, name):
        found = tariro.post("/recipients/look-up", body).json()
        assert (found["status"], found["name"]) == (status, name)


class TestLimitsAndFlags:
    def test_an_unchecked_customer_can_send_only_a_little(self, nyasha, teller):
        them = nyasha.get("/auth/me").json()["id"]
        teller.post(f"/staff/customers/{them}/deposit", {"amount": "500"})
        assert nyasha.usd() == "500.00"
        response = nyasha.send(amount="51")
        assert (response.status_code, response.json()["code"]) == (403, "over_limit")
        assert "Check your ID" in response.json()["message"]
        assert nyasha.send(amount="50").status_code == 201
        assert nyasha.send(amount="10").status_code == 403      # 50 today already

    def test_cancelled_transfers_do_not_count(self, tariro, admin):
        admin.call("PUT", "/staff/limits/VERIFIED", {"perTransfer": "500", "perDay": "500", "perMonth": "5000"})
        # seed.sql has customer 1 at 320 today already
        before = float(tariro.get("/wallets").json()["limits"]["today"])
        sent = tariro.send(recipientPhone=STRANGER, amount="100").json()
        assert float(tariro.get("/wallets").json()["limits"]["today"]) == before + 100
        tariro.post(f"/sends/{sent['id']}/cancel")
        assert float(tariro.get("/wallets").json()["limits"]["today"]) == before

    def test_a_large_transfer_waits_for_an_admin_who_clears_it(self, tariro, admin, sign_in):
        sent = tariro.send(amount="900").json()
        assert (sent["status"], sent["stage"]) == ("PENDING", "IN_REVIEW")
        flag = admin.get("/staff/flags").json()[0]
        assert (flag["transferId"], flag["reasons"]) == (sent["id"], ["Large amount: USD 900.00"])
        assert admin.post(f"/staff/flags/{sent['id']}", {"decision": "CLEAR"}).status_code == 200
        assert tariro.get(f"/sends/{sent['id']}").json()["status"] == "PAID"
        assert sign_in(FARAI).usd() == "1000.00"
        assert admin.get("/staff/flags").json() == []

    def test_or_rejects_it_and_the_money_goes_back(self, tariro, admin):
        sent = tariro.send(amount="900").json()
        admin.post(f"/staff/flags/{sent['id']}", {"decision": "REJECT"})
        assert tariro.get(f"/sends/{sent['id']}").json()["status"] == "FAILED"
        assert tariro.usd() == "2500.00"
        assert admin.post(f"/staff/flags/{sent['id']}", {"decision": "CLEAR"}).status_code == 404

    def test_the_wrong_name_is_flagged(self, tariro, admin):
        assert tariro.send(recipientName="John Smith").json()["stage"] == "IN_REVIEW"
        assert "Name does not match" in admin.get("/staff/flags").json()[0]["reasons"][0]

    def test_many_transfers_are_flagged(self, tariro, admin):
        admin.call("PUT", "/staff/risk-rules", {"largeAmount": "800", "manyPerHour": 4})
        # seed.sql has one from customer 1 in the last hour
        assert [tariro.send(amount="10").json()["stage"] for _ in range(3)] == [None, None, "IN_REVIEW"]

    def test_the_rules_take_effect_at_once(self, tariro, admin):
        admin.call("PUT", "/staff/limits/VERIFIED", {"perTransfer": "20", "perDay": "20", "perMonth": "20"})
        assert tariro.send().json()["code"] == "over_limit"

    def test_limits_must_make_sense(self, admin):
        assert admin.call("PUT", "/staff/limits/VERIFIED", {"perTransfer": "20", "perDay": "10", "perMonth": "5"}).status_code == 400

    def test_an_identity_review(self, nyasha, admin, sandbox, eventually):
        sandbox.post("/idswyft/next-result", json={"result": "manual_review"})
        nyasha.check_identity()
        review = eventually(lambda: admin.get("/staff/reviews").json())[0]
        assert review["fullName"] == "Nyasha Banda"
        admin.post(f"/staff/reviews/{review['id']}", {"decision": "APPROVE"})
        assert nyasha.get("/auth/me").json()["verified"] is True

    def test_everything_staff_do_is_recorded(self, admin, teller, nyasha):
        them = nyasha.get("/auth/me").json()["id"]
        teller.post(f"/staff/customers/{them}/deposit", {"amount": "5"})
        entry = admin.get("/staff/audit").json()[0]
        assert (entry["who"], entry["action"], entry["detail"]) == ("Ruva Teller", "DEPOSIT", f"USD 5.00 in cash from Nyasha Banda ({NYASHA})")

    def test_the_overview(self, admin, tariro):
        tariro.send(amount="900")
        seen = admin.get("/staff/overview").json()
        assert (seen["openFlags"], seen["booksBalance"], seen["unverified"]) == (1, True, 1)


class TestChangingMoney:
    @pytest.mark.parametrize(("source", "target", "amount", "receive"), [
        ("USD", "ZAR", "100", "1694.20"), ("ZAR", "USD", "1720", "98.50"), ("USD", "GBP", "0.01", None), ("USD", "USD", "5", None),
    ])
    def test_quotes(self, tariro, source, target, amount, receive):
        response = tariro.post("/conversions/quote", {"source": source, "target": target, "amount": amount})
        assert response.json().get("receive") == receive
        assert response.status_code == (200 if receive else 400)

    def test_changing(self, tariro):
        assert tariro.post("/conversions", {"source": "USD", "target": "GBP", "amount": "100"}).json()["receive"] == "73.87"
        assert (tariro.usd(), tariro.usd("GBP")) == ("2400.00", "73.87")

    def test_there_and_back_never_makes_money(self, tariro):
        for amount in ("0.03", "1", "7.77", "100"):
            there = tariro.post("/conversions/quote", {"source": "USD", "target": "ZAR", "amount": amount}).json()["receive"]
            back = tariro.post("/conversions/quote", {"source": "ZAR", "target": "USD", "amount": there}).json().get("receive", "0")
            assert float(back) <= float(amount)

    def test_not_more_than_you_have(self, tariro):
        assert tariro.post("/conversions", {"source": "GBP", "target": "USD", "amount": "1"}).json()["code"] == "not_enough_money"

    def test_twice_with_one_key(self, tariro):
        ask = {"source": "USD", "target": "GBP", "amount": "100"}
        codes = [tariro.post("/conversions", ask, headers={"Idempotency-Key": "change-once"}).status_code for _ in range(2)]
        assert codes == [201, 409]
        assert tariro.usd() == "2400.00"


class TestCards:
    @pytest.fixture
    def card(self, tariro):
        response = tariro.post("/cards", {"label": "Subscriptions", "monthlyLimit": "50"})
        assert response.status_code == 201, response.text
        return response.json()

    @pytest.fixture
    def buy(self, running, owner):
        """A shop charges the card: the signed message the card company would send us."""

        def go(card, amount, id=None, secret="test-only"):
            token = owner.execute("SELECT issuer_token FROM cards WHERE id = %s", (card["id"],)).fetchone()[0]
            body = json.dumps({"id": id or f"auth_{time.monotonic_ns()}", "token": token, "merchant": "Netflix", "amount": amount}).encode()
            headers = {"Content-Type": "application/json", **signing.headers(secret, body)}
            return running.post("/v1/webhooks/card-authorizations", content=body, headers=headers).json()

        return go

    def test_it_spends_from_the_wallet(self, tariro, card, buy):
        assert buy(card, "9.99") == {"approved": True, "reason": None}
        assert tariro.usd() == "2490.01"
        assert tariro.get("/cards").json()[0]["spentThisMonth"] == "9.99"
        assert tariro.get(f"/cards/{card['id']}/transactions").json()[0]["merchant"] == "Netflix"

    def test_not_over_its_limit(self, card, buy):
        assert buy(card, "50")["approved"] is True
        assert buy(card, "0.01")["reason"] == "Over the card's monthly limit"

    def test_not_more_than_you_have(self, sign_in, buy):
        farai = sign_in(FARAI)
        card = farai.post("/cards", {"label": "Shopping"}).json()
        assert buy(card, "100.01")["reason"] == "Not enough money"
        assert farai.usd() == "100.00"

    def test_not_while_frozen(self, tariro, card, buy):
        tariro.call("PATCH", f"/cards/{card['id']}", {"status": "FROZEN"})
        assert buy(card, "5")["reason"] == "The card is frozen"
        tariro.call("PATCH", f"/cards/{card['id']}", {"status": "ACTIVE"})
        assert buy(card, "5")["approved"] is True

    def test_never_again_once_closed(self, tariro, card):
        tariro.call("PATCH", f"/cards/{card['id']}", {"status": "CLOSED"})
        assert tariro.call("PATCH", f"/cards/{card['id']}", {"status": "ACTIVE"}).status_code == 409
        assert tariro.get("/cards").json() == []

    def test_only_for_checked_customers(self, nyasha):
        assert nyasha.post("/cards", {"label": "Mine"}).json()["code"] == "not_verified"

    def test_showing_the_number_needs_the_password(self, tariro, card, owner):
        assert tariro.post(f"/cards/{card['id']}/reveal", {"password": "wrong"}).status_code == 403
        secret = tariro.post(f"/cards/{card['id']}/reveal", {"password": PASSWORD}).json()
        assert secret["number"].endswith(card["last4"])
        assert secret == card["secrets"]
        dump = " ".join(str(row) for table in ("cards", "card_transactions") for row in owner.execute(f"SELECT * FROM {table}"))
        assert secret["number"] not in dump     # we never store it

    def test_a_new_card_comes_with_its_number_and_cvv(self, card):
        secret = card["secrets"]
        assert secret["number"].endswith(card["last4"])
        assert len(secret["number"]) == 16 and len(secret["cvv"]) == 3 and secret["expires"] == card["expires"]

    def test_the_numbers_cannot_be_real_cards(self, tariro, card):
        number = tariro.post(f"/cards/{card['id']}/reveal", {"password": PASSWORD}).json()["number"]
        luhn = sum(sum(divmod(int(d) * 2, 10)) if i % 2 == 0 else int(d) for i, d in enumerate(number))
        assert len(number) == 16 and luhn % 10 != 0

    def test_nobody_elses_card(self, card, sign_in):
        farai = sign_in(FARAI)
        assert farai.post(f"/cards/{card['id']}/reveal", {"password": PASSWORD}).status_code == 404
        assert farai.call("PATCH", f"/cards/{card['id']}", {"status": "FROZEN"}).status_code == 404

    def test_an_unsigned_message_is_refused(self, running, tariro, card, buy):
        assert buy(card, "10.00", secret="wrong")["code"] == "bad_signature"
        assert running.post("/v1/webhooks/card-authorizations", json={}).status_code == 401
        assert tariro.usd() == "2500.00"

    def test_a_repeated_message_is_charged_once(self, tariro, card, buy):
        assert [buy(card, "10.00", id="auth_1")["approved"] for _ in range(3)] == [True] * 3
        assert tariro.usd() == "2490.00"
