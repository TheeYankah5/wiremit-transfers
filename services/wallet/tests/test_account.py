import pytest
from conftest import ADMIN, JPEG, PASSWORD, TARIRO

from app import providers
from app.config import settings
from app.idcard import read_card, read_date
from app.names import clean_id_number, normalise_phone, same_person

NEW = "+263771112223"


class TestRegistering:
    def test_a_code_by_sms_opens_the_account(self, register):
        me = register("Rumbi Gwatidzo", NEW).get("/auth/me").json()
        assert (me["fullName"], me["phone"], me["role"], me["verified"]) == ("Rumbi Gwatidzo", NEW, "CUSTOMER", False)

    def test_the_wrong_code_does_not(self, visitor, code_in):
        who = visitor()
        who.post("/auth/register", {"fullName": "Rumbi Gwatidzo", "phone": NEW, "password": "a-password"})
        wrong = "000000" if code_in(NEW) != "000000" else "111111"
        assert who.post("/auth/register/confirm", {"phone": NEW, "code": wrong}).json()["code"] == "wrong_code"
        assert who.get("/auth/me").status_code == 401

    def test_guessing_the_code_is_stopped_even_if_the_last_guess_is_right(self, visitor, code_in):
        who = visitor()
        who.post("/auth/register", {"fullName": "Rumbi Gwatidzo", "phone": NEW, "password": "a-password"})
        right = code_in(NEW)
        wrong = "000000" if right != "000000" else "111111"
        for _ in range(5):
            who.post("/auth/register/confirm", {"phone": NEW, "code": wrong})
        assert who.post("/auth/register/confirm", {"phone": NEW, "code": right}).json()["code"] == "code_expired"

    def test_a_code_works_once(self, visitor, register, code_in):
        register("Rumbi Gwatidzo", NEW)
        assert visitor().post("/auth/register/confirm", {"phone": NEW, "code": code_in(NEW)}).status_code == 400

    def test_one_account_per_phone(self, visitor):
        response = visitor().post("/auth/register", {"fullName": "Not Tariro", "phone": "0770000001", "password": "a-password"})
        assert response.status_code == 409

    def test_an_older_customer_keeps_their_history(self, register):
        # Rudo (customer 3) is in seed.sql, with transfers, but has never used the app.
        assert register("Rudo Chikafu", "+263770000003").get("/auth/me").json()["customerId"] == 3


class TestSigningIn:
    @pytest.mark.parametrize("phone", [TARIRO, "0770000001", "+263 77 000 0001", "263770000001"])
    def test_the_phone_can_be_written_in_any_way(self, visitor, phone):
        assert visitor().post("/auth/sign-in", {"phone": phone, "password": PASSWORD}).status_code == 200

    def test_a_wrong_password_and_an_unknown_phone_look_the_same(self, visitor):
        wrong = visitor().post("/auth/sign-in", {"phone": TARIRO, "password": "wrong-password"})
        unknown = visitor().post("/auth/sign-in", {"phone": NEW, "password": "wrong-password"})
        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json()["message"] == unknown.json()["message"]

    def test_guessing_is_stopped(self, visitor):
        codes = [visitor().post("/auth/sign-in", {"phone": TARIRO, "password": "wrong-password"}).status_code for _ in range(6)]
        assert codes == [401] * 5 + [429]

    def test_looking_who_you_are_does_not_use_up_sign_in_attempts(self, tariro, visitor):
        assert {tariro.get("/auth/me").status_code for _ in range(40)} == {200}
        assert visitor().post("/auth/sign-in", {"phone": TARIRO, "password": PASSWORD}).status_code == 200

    def test_the_cookie_is_protected(self, visitor):
        cookie = visitor().post("/auth/sign-in", {"phone": TARIRO, "password": PASSWORD}).headers["set-cookie"]
        assert "HttpOnly" in cookie and "SameSite=strict" in cookie

    def test_signing_out_ends_the_session(self, tariro):
        assert tariro.get("/auth/me").status_code == 200
        tariro.post("/auth/sign-out")
        assert tariro.get("/auth/me").status_code == 401

    def test_the_database_has_no_usable_sessions_or_passwords(self, tariro, owner):
        assert owner.execute("SELECT count(*) FROM sessions WHERE token_hash = %s", (tariro.cookie,)).fetchone() == (0,)
        assert all(PASSWORD not in row[0] for row in owner.execute("SELECT password_hash FROM users"))

    def test_a_new_password_signs_everyone_else_out(self, visitor, tariro, code_in):
        who = visitor()
        who.post("/auth/reset", {"phone": TARIRO})
        assert who.post("/auth/reset/confirm", {"phone": TARIRO, "code": code_in(TARIRO), "password": "brand-new-one"}).status_code == 200
        assert tariro.get("/auth/me").status_code == 401
        assert visitor().post("/auth/sign-in", {"phone": TARIRO, "password": "brand-new-one"}).status_code == 200

    def test_resetting_does_not_tell_who_has_an_account(self, visitor):
        answers = [visitor().post("/auth/reset", {"phone": phone}) for phone in (TARIRO, NEW)]
        assert answers[0].status_code == answers[1].status_code
        assert answers[0].json() == answers[1].json()


class TestDemoPassword:
    @pytest.mark.parametrize(("sandbox", "shown"), [(True, PASSWORD), (False, None)])
    def test_it_is_shown_only_in_the_sandbox(self, visitor, monkeypatch, sandbox, shown):
        monkeypatch.setattr(settings, "sandbox", sandbox)
        assert visitor().get("/options").json()["demoPassword"] == shown


class TestIdentity:
    def test_a_pass_verifies_the_customer(self, nyasha, eventually):
        assert nyasha.get("/identity").json()["status"] == "NONE"
        assert nyasha.check_identity().status_code == 202
        eventually(lambda: nyasha.get("/identity").json()["status"] == "VERIFIED")

    @pytest.mark.parametrize(("result", "status"), [("failed", "FAILED"), ("manual_review", "REVIEW")])
    def test_anything_else_does_not(self, nyasha, sandbox, eventually, result, status):
        sandbox.post("/idswyft/next-result", json={"result": result})
        nyasha.check_identity()
        eventually(lambda: nyasha.get("/identity").json()["status"] == status)
        assert nyasha.get("/auth/me").json()["verified"] is False

    def test_somebody_elses_id_goes_to_a_person(self, nyasha, sandbox, eventually):
        sandbox.post("/idswyft/next-result", json={"result": "verified", "name": "TARIRO MOYO"})
        nyasha.check_identity()
        assert "Tariro Moyo" in eventually(lambda: nyasha.get("/identity").json()["status"] == "REVIEW" and nyasha.get("/identity").json()["reason"])

    def test_an_id_that_already_has_an_account_goes_to_a_person(self, nyasha, register, sandbox, eventually):
        for who, status in ((nyasha, "VERIFIED"), (register("Nyasha Banda", NEW), "REVIEW")):
            sandbox.post("/idswyft/next-result", json={"result": "verified", "name": "NYASHA BANDA", "number": "63-123456 B 42"})
            who.check_identity()
            eventually(lambda who=who, status=status: who.get("/identity").json()["status"] == status)

    def test_when_idswyft_is_down_a_person_takes_over(self, nyasha, eventually, monkeypatch):
        monkeypatch.setattr(settings, "idswyft_base_url", "http://localhost:1")
        nyasha.check_identity()
        eventually(lambda: nyasha.get("/identity").json()["status"] == "REVIEW")

    def test_an_expired_id_is_refused_at_once(self, nyasha, sandbox, eventually):
        sandbox.post("/idswyft/next-result", json={"result": "hard_rejected"})
        nyasha.check_identity()
        assert eventually(lambda: nyasha.get("/identity").json()["status"] == "FAILED" and nyasha.get("/identity").json()["reason"]) == "The ID has expired"

    def test_when_idswyft_never_decides_a_person_takes_over(self, nyasha, eventually, monkeypatch):
        monkeypatch.setattr(providers, "CHECK_TIMES", 1)     # the stand-in's first answer is always "still working on it"
        nyasha.check_identity()
        eventually(lambda: nyasha.get("/identity").json()["status"] == "REVIEW")

    def test_only_photos_are_accepted(self, nyasha):
        assert nyasha.check_identity(selfie=b"<script>").json()["code"] == "not_a_photo"
        assert nyasha.check_identity(selfie=JPEG + b"x" * 5 * 1024 * 1024).json()["code"] == "photo_too_large"

    def test_no_photo_is_kept(self, owner):
        columns = owner.execute("SELECT data_type FROM information_schema.columns WHERE table_schema = 'public'").fetchall()
        assert ("bytea",) not in columns


class TestProfile:
    def test_the_id_fills_in_the_details(self, nyasha, sandbox, eventually):
        sandbox.post("/idswyft/next-result", json={"result": "verified", "name": "NYASHA GRACE BANDA", "number": "63-123457 C 42"})
        nyasha.check_identity()
        eventually(lambda: nyasha.get("/auth/me").json()["verified"])
        profile = nyasha.get("/profile").json()
        assert profile["checkedHow"] == "SELFIE"
        assert profile["details"] == {
            "idKind": "NATIONAL_ID", "idNumber": "63123457C42", "fullName": "Nyasha Grace Banda", "dateOfBirth": "1994-06-14",
            "placeOfBirth": "Harare", "villageOfOrigin": "Chiweshe", "dateOfIssue": "2015-03-02",
        }

    def test_details_an_admin_approves_are_kept(self, nyasha, admin, sandbox, eventually):
        sandbox.post("/idswyft/next-result", json={"result": "manual_review"})
        nyasha.check_identity()
        review = eventually(lambda: admin.get("/staff/reviews").json())[0]
        assert nyasha.get("/profile").json()["details"] is None
        admin.post(f"/staff/reviews/{review['id']}", {"decision": "APPROVE"})
        assert nyasha.get("/profile").json()["details"]["villageOfOrigin"] == "Chiweshe"

    def test_staff_can_see_them_and_looking_is_recorded(self, tariro, teller, admin):
        them = tariro.get("/auth/me").json()["id"]
        seen = teller.get(f"/staff/customers/{them}").json()
        assert (seen["details"]["idNumber"], seen["details"]["dateOfBirth"], seen["checkedBy"]) == ("63123456B42", "1994-06-14", "Ruva Teller")
        assert seen["wallets"]["USD"] == "2500.00"
        assert admin.get("/staff/audit").json()[0]["detail"] == f"Looked at the details of Tariro Moyo ({TARIRO})"

    def test_the_database_cannot_be_read_without_the_key(self, owner):
        dump = " ".join(str(row) for row in owner.execute("SELECT * FROM kyc_checks")) + " ".join(str(row) for row in owner.execute("SELECT * FROM users"))
        assert "63123456B42" not in dump and "1994" not in dump and "Chiweshe" not in dump

    @pytest.mark.parametrize("wrong", [{"dateOfBirth": "2094-01-01"}, {"dateOfBirth": None}, {"dateOfIssue": "1990-01-01"}, {"idNumber": "63-123456 C 42"}])
    def test_staff_cannot_record_nonsense(self, teller, nyasha, wrong):
        them = nyasha.get("/auth/me").json()["id"]
        good = {"idNumber": "63-123457 C 42", "nameOnId": "Nyasha Banda", "dateOfBirth": "1994-06-14"}
        assert teller.post(f"/staff/customers/{them}/verify", {**good, **wrong}).status_code == 400
        assert teller.post(f"/staff/customers/{them}/verify", good).status_code == 200


class TestWhereCodesGo:
    def test_by_whatsapp_if_they_prefer(self, tariro, visitor, sandbox):
        assert tariro.call("PATCH", "/profile", {"messageChannel": "WHATSAPP"}).json()["messageChannel"] == "WHATSAPP"
        visitor().post("/auth/reset", {"phone": TARIRO})
        assert sandbox.get("/sms", params={"to": TARIRO}).json()[0]["channel"] == "WHATSAPP"

    def test_chosen_when_registering(self, visitor, sandbox, code_in):
        who = visitor()
        who.post("/auth/register", {"fullName": "Rumbi Gwatidzo", "phone": NEW, "password": "a-password", "channel": "WHATSAPP"})
        assert sandbox.get("/sms", params={"to": NEW}).json()[0]["channel"] == "WHATSAPP"
        who.post("/auth/register/confirm", {"phone": NEW, "code": code_in(NEW)})
        assert who.get("/profile").json()["messageChannel"] == "WHATSAPP"


class TestPermissions:
    TELLER_PATHS = ["/staff/customers"]
    ADMIN_PATHS = ["/staff/overview", "/staff/flags", "/staff/reviews", "/staff/rules", "/staff/team", "/staff/audit"]
    CUSTOMER_PATHS = ["/wallets", "/activity", "/sends", "/recipients", "/cards", "/identity"]

    @pytest.mark.parametrize("path", [*TELLER_PATHS, *ADMIN_PATHS, *CUSTOMER_PATHS])
    def test_strangers_get_nowhere(self, visitor, path):
        assert visitor().get(path).status_code == 401

    @pytest.mark.parametrize("path", [*TELLER_PATHS, *ADMIN_PATHS])
    def test_customers_cannot_do_staff_work(self, tariro, path):
        assert tariro.get(path).status_code == 403

    def test_tellers_cannot_do_admin_work(self, teller):
        assert {teller.get(path).status_code for path in self.TELLER_PATHS} == {200}
        assert {teller.get(path).status_code for path in self.ADMIN_PATHS} == {403}
        assert teller.call("PUT", "/staff/limits/VERIFIED", {"perTransfer": 1, "perDay": 1, "perMonth": 1}).status_code == 403

    def test_staff_have_no_wallet(self, admin):
        assert {admin.get(path).status_code for path in self.CUSTOMER_PATHS} == {403}

    def test_every_path_is_protected_unless_it_is_meant_to_be_open(self, visitor, running):
        """Guards against forgetting: a new endpoint must ask who you are, or be listed here."""
        open_paths = {"/v1/options", "/v1/auth/register", "/v1/auth/register/confirm", "/v1/auth/sign-in", "/v1/auth/sign-out", "/v1/auth/reset",
                      "/v1/auth/reset/confirm", "/v1/webhooks/card-authorizations"}
        for path, operations in running.get("/v1/openapi.json").json()["paths"].items():
            if path in open_paths:
                continue
            for method in operations:
                url = path.removeprefix("/v1").replace("{tier}", "VERIFIED").replace("{currency}", "ZAR")
                url = url.replace("{", "").replace("}", "")
                for name in ("transfer_id", "user_id", "card_id", "top_up_id", "voucher_id", "withdrawal_id"):
                    url = url.replace(name, "1")
                assert visitor().call(method.upper(), url, {}).status_code in (401, 429), (method, path)

    def test_a_frozen_customer_can_look_but_not_touch(self, tariro, admin):
        me = tariro.get("/auth/me").json()["id"]
        assert admin.post(f"/staff/customers/{me}/freeze", {"frozen": True}).status_code == 200
        assert tariro.get("/wallets").status_code == 200
        assert tariro.send().json()["code"] == "frozen"
        admin.post(f"/staff/customers/{me}/freeze", {"frozen": False})
        assert tariro.send().status_code == 201

    def test_frozen_staff_are_locked_out(self, teller, admin):
        them = teller.get("/auth/me").json()["id"]
        admin.post(f"/staff/team/{them}/freeze", {"frozen": True})
        assert teller.get("/staff/customers").status_code == 401

    def test_an_admin_cannot_lock_themselves_out(self, admin):
        me = admin.get("/auth/me").json()["id"]
        assert admin.post(f"/staff/team/{me}/freeze", {"frozen": True}).status_code == 409

    def test_a_new_teller_can_sign_in(self, admin, visitor):
        new = {"fullName": "Tino Teller", "phone": NEW, "role": "TELLER", "password": "long-enough-1"}
        assert admin.post("/staff/team", new).status_code == 201
        who = visitor()
        who.post("/auth/sign-in", {"phone": NEW, "password": "long-enough-1"})
        assert who.get("/staff/customers").status_code == 200
        assert admin.post("/staff/team", {**new, "phone": ADMIN}).status_code == 409


@pytest.mark.parametrize(("a", "b", "same"), [
    ("Chipo Moyo", "CHIPO MOYO", True), ("Chipo Moyo", "Moyo Chipo Grace", True), ("Chipo Moyo", "Chipo Dube", False),
    ("Chipo Moyo", "Moyo", False), ("Chipo", "Chipo", False), ("Anne-Marie Dube", "ANNE MARIE DUBE", True),
])
def test_same_person(a, b, same):
    assert same_person(a, b) is same


@pytest.mark.parametrize("text", ["abc", "123", "", "+12", "0" * 20])
def test_bad_phone_numbers(text):
    with pytest.raises(ValueError, match="phone"):
        normalise_phone(text)


def test_id_numbers():
    letter = "ZABCDEFGHJKLMNPQRSTVWXY"[63123456 % 23]
    assert clean_id_number("NATIONAL_ID", f"63-123456 {letter.lower()} 42") == f"63123456{letter}42"
    with pytest.raises(ValueError, match="mistake"):
        clean_id_number("NATIONAL_ID", "63-123457 " + letter + " 42")
    with pytest.raises(ValueError, match="not a Zimbabwean"):
        clean_id_number("NATIONAL_ID", "12345")
    assert clean_id_number("PASSPORT", "bn 123456") == "BN123456"




def test_reading_an_id_card():
    text = "REPUBLIC OF ZIMBABWE\nI.D NUMBER: 63-123456 B 42\nSURNAME\nMOYO\nFIRST NAME(S) Tariro Grace\nDate of Birth 14 JUN 1994\nVILLAGE OF ORIGIN: CHIWESHE."
    read = read_card(text)
    assert (read["id_number"], read["village_of_origin"], str(read["date_of_birth"])) == ("63123456B42", "Chiweshe", "1994-06-14")
    assert "place_of_birth" not in read
    assert read_card("") == {}


@pytest.mark.parametrize(("text", "expected"), [("14/06/1994", "1994-06-14"), ("1994-06-14", "1994-06-14"), ("31/02/1994", None), ("", None), (None, None)])
def test_reading_dates(text, expected):
    assert (str(read_date(text)) if read_date(text) else None) == expected
