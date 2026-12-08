"""Cash in and out at an agent, and withdrawals from the app."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import FARAI, NYASHA, TARIRO


@pytest.fixture
def user_id():
    return lambda who: who.get("/auth/me").json()["id"]


class TestVouchers:
    @pytest.fixture
    def voucher(self, teller):
        return teller.post("/staff/vouchers", {"currency": "USD", "amount": "75"}).json()

    def test_the_code_turns_cash_into_money_in_the_wallet(self, nyasha, voucher):
        assert nyasha.post("/vouchers/redeem", {"code": voucher["code"]}).json() == {"currency": "USD", "amount": "75.00"}
        assert nyasha.usd() == "75.00"

    def test_however_it_is_typed(self, nyasha, voucher):
        code = voucher["code"]
        assert nyasha.post("/vouchers/redeem", {"code": f" {code[:4]}-{code[4:8]} {code[8:]} "}).status_code == 200

    def test_it_works_once(self, nyasha, tariro, voucher):
        assert nyasha.post("/vouchers/redeem", {"code": voucher["code"]}).status_code == 200
        assert nyasha.post("/vouchers/redeem", {"code": voucher["code"]}).status_code == 404
        assert tariro.post("/vouchers/redeem", {"code": voucher["code"]}).status_code == 404

    def test_ten_scans_at_once_pay_once(self, nyasha, tariro, voucher):
        with ThreadPoolExecutor(10) as pool:
            codes = list(pool.map(lambda i: (nyasha, tariro)[i % 2].post("/vouchers/redeem", {"code": voucher["code"]}).status_code, range(10)))
        assert sorted(codes) == [200] + [404] * 9

    def test_guessing_is_stopped(self, nyasha):
        codes = [nyasha.post("/vouchers/redeem", {"code": f"{i:012}"}).status_code for i in range(11)]
        assert codes == [404] * 10 + [429]

    def test_a_voucher_can_be_taken_back_until_it_is_used(self, teller, nyasha, voucher):
        assert teller.post(f"/staff/vouchers/{voucher['id']}/void").status_code == 200
        assert nyasha.post("/vouchers/redeem", {"code": voucher["code"]}).status_code == 404
        assert teller.post(f"/staff/vouchers/{voucher['id']}/void").status_code == 409

    def test_not_once_it_is_used(self, teller, nyasha, voucher):
        nyasha.post("/vouchers/redeem", {"code": voucher["code"]})
        assert teller.post(f"/staff/vouchers/{voucher['id']}/void").status_code == 409

    def test_an_old_one_does_not_work(self, nyasha, voucher, owner):
        owner.execute("UPDATE vouchers SET expires_at = now() - interval '1 second'")
        assert nyasha.post("/vouchers/redeem", {"code": voucher["code"]}).status_code == 404

    def test_the_code_is_nowhere_but_on_the_paper(self, teller, voucher, owner):
        dump = " ".join(str(row) for table in ("vouchers", "audit_log") for row in owner.execute(f"SELECT * FROM {table}"))
        assert voucher["code"] not in dump
        assert "code" not in teller.get("/staff/vouchers").json()[0]

    @pytest.mark.parametrize("body", [{"amount": "0"}, {"amount": "1000.01"}, {"amount": "-5"}, {"currency": "GBP", "amount": "5"}])
    def test_amounts(self, teller, body):
        assert teller.post("/staff/vouchers", body).status_code == 400

    def test_customers_cannot_make_their_own(self, tariro):
        assert tariro.post("/staff/vouchers", {"amount": "75"}).status_code == 403


class TestCashOut:
    def start(self, teller, user, amount="50", **more):
        return teller.post(f"/staff/customers/{user}/withdrawals", {"amount": amount, **more})

    def test_the_customers_code_releases_the_cash(self, teller, tariro, user_id, code_in, last_sms, admin):
        asked = self.start(teller, user_id(tariro)).json()
        assert "withdrawing USD 50.00 in cash" in last_sms(TARIRO)
        assert tariro.usd() == "2500.00"  # nothing happens without the code
        answer = teller.post(f"/staff/withdrawals/{asked['id']}/confirm", {"code": code_in(TARIRO)})
        assert answer.json()["message"] == "Give Tariro Moyo USD 50.00"
        assert tariro.usd() == "2450.00"
        assert "You withdrew USD 50.00" in last_sms(TARIRO)
        assert admin.get("/staff/audit").json()[0]["action"] == "WITHDRAWAL"

    def test_by_whatsapp(self, teller, tariro, user_id, sandbox):
        assert self.start(teller, user_id(tariro), channel="WHATSAPP").json()["channel"] == "WHATSAPP"
        assert sandbox.get("/sms", params={"to": TARIRO}).json()[0]["channel"] == "WHATSAPP"

    def test_a_wrong_code_does_not(self, teller, tariro, user_id, code_in):
        asked = self.start(teller, user_id(tariro)).json()
        wrong = "000000" if code_in(TARIRO) != "000000" else "111111"
        assert teller.post(f"/staff/withdrawals/{asked['id']}/confirm", {"code": wrong}).json()["code"] == "wrong_code"
        assert tariro.usd() == "2500.00"

    def test_a_code_is_for_one_withdrawal_only(self, teller, tariro, user_id, code_in):
        small = self.start(teller, user_id(tariro), "10").json()
        code = code_in(TARIRO)
        large = self.start(teller, user_id(tariro), "900").json()
        if code_in(TARIRO) != code:
            assert teller.post(f"/staff/withdrawals/{large['id']}/confirm", {"code": code}).status_code == 400
        assert teller.post(f"/staff/withdrawals/{small['id']}/confirm", {"code": code}).status_code == 200
        assert tariro.usd() == "2490.00"

    def test_it_cannot_be_paid_twice(self, teller, tariro, user_id, code_in):
        asked = self.start(teller, user_id(tariro)).json()
        code = code_in(TARIRO)
        with ThreadPoolExecutor(5) as pool:
            codes = list(pool.map(lambda _: teller.post(f"/staff/withdrawals/{asked['id']}/confirm", {"code": code}).status_code, range(5)))
        assert codes.count(200) == 1
        assert tariro.usd() == "2450.00"

    def test_not_more_than_they_have(self, teller, sign_in, user_id):
        assert self.start(teller, user_id(sign_in(FARAI)), "100.01").json()["code"] == "not_enough_money"

    def test_not_what_they_spent_in_between(self, teller, sign_in, user_id, code_in):
        farai = sign_in(FARAI)
        asked = self.start(teller, user_id(farai), "100").json()
        code = code_in(FARAI)
        farai.send(recipientName="Tariro Moyo", recipientPhone=TARIRO, amount="50")
        assert teller.post(f"/staff/withdrawals/{asked['id']}/confirm", {"code": code}).json()["code"] == "not_enough_money"
        assert farai.usd() == "48.00"

    def test_not_without_an_id_check(self, teller, nyasha, user_id):
        teller.post(f"/staff/customers/{user_id(nyasha)}/deposit", {"amount": "50"})
        assert self.start(teller, user_id(nyasha), "10").json()["code"] == "not_verified"

    def test_not_from_a_frozen_account(self, teller, admin, tariro, user_id, code_in):
        asked = self.start(teller, user_id(tariro)).json()
        code = code_in(TARIRO)
        admin.post(f"/staff/customers/{user_id(tariro)}/freeze", {"frozen": True})
        assert self.start(teller, user_id(tariro)).json()["code"] == "frozen"
        assert teller.post(f"/staff/withdrawals/{asked['id']}/confirm", {"code": code}).json()["code"] == "frozen"

    def test_it_counts_towards_the_limit(self, teller, admin, tariro, user_id, code_in):
        before = float(tariro.get("/wallets").json()["limits"]["today"])
        asked = self.start(teller, user_id(tariro), "172", currency="ZAR").json()  # worth USD 10
        teller.post(f"/staff/withdrawals/{asked['id']}/confirm", {"code": code_in(TARIRO)})
        assert float(tariro.get("/wallets").json()["limits"]["today"]) == before + 10
        admin.call("PUT", "/staff/limits/VERIFIED", {"perTransfer": "20", "perDay": "400", "perMonth": "9000"})
        assert self.start(teller, user_id(tariro), "21").json()["code"] == "over_limit"

    def test_customers_cannot_pay_themselves(self, tariro, user_id):
        assert self.start(tariro, user_id(tariro)).status_code == 403


class TestWithdrawingInTheApp:
    ASK = {"method": "ECOCASH", "account": TARIRO, "amount": "50"}

    def test_the_code_sends_it(self, tariro, code_in, last_sms):
        assert tariro.post("/withdrawals", self.ASK).status_code == 202
        assert "withdrawing USD 50.00 to Ecocash" in last_sms(TARIRO)
        assert tariro.usd() == "2500.00"
        sent = tariro.post("/withdrawals/confirm", {"code": code_in(TARIRO)}).json()
        assert (sent["status"], sent["method"], sent["total"]) == ("PAID", "ECOCASH", "52.00")
        assert tariro.usd() == "2448.00"

    def test_nothing_without_the_right_code(self, tariro, code_in):
        tariro.post("/withdrawals", self.ASK)
        wrong = "000000" if code_in(TARIRO) != "000000" else "111111"
        assert tariro.post("/withdrawals/confirm", {"code": wrong}).status_code == 400
        assert tariro.usd() == "2500.00"

    def test_a_code_works_once(self, tariro, code_in):
        tariro.post("/withdrawals", self.ASK)
        code = code_in(TARIRO)
        assert [tariro.post("/withdrawals/confirm", {"code": code}).status_code for _ in range(2)] == [201, 400]
        assert tariro.usd() == "2448.00"

    def test_somebody_elses_code_is_no_use(self, tariro, sign_in, code_in):
        tariro.post("/withdrawals", self.ASK)
        assert sign_in(FARAI).post("/withdrawals/confirm", {"code": code_in(TARIRO)}).status_code == 400

    def test_the_id_must_have_been_checked(self, nyasha):
        assert nyasha.post("/withdrawals", {**self.ASK, "account": NYASHA}).json()["code"] == "not_verified"

    @pytest.mark.parametrize("change", [{"amount": "5"}, {"account": "abc"}, {"method": "CASH"}, {"method": "INNBUCKS", "receiveCurrency": "ZAR"}])
    def test_invalid_input(self, tariro, change):
        assert tariro.post("/withdrawals", {**self.ASK, **change}).status_code == 400
