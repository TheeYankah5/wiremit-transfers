import pytest
from django.contrib.admin.models import LogEntry
from django.db import connection

from ops.models import Transfer
from ops.reports import load_queries

LIST = "/backoffice/ops/transfer/"


def settle(client, action, transfers):
    return client.post(LIST, {"action": action, "_selected_action": [t.pk for t in transfers]}, follow=True)


@pytest.mark.parametrize("path", ["/backoffice/", "/backoffice/reports/", LIST, "/backoffice/ops/customer/"])
def test_strangers_are_sent_to_sign_in(client, db, path):
    response = client.get(path)
    assert response.status_code == 302
    assert "/backoffice/login/" in response.url


class TestSettling:
    @pytest.mark.parametrize(("action", "status"), [("mark_paid", "PAID"), ("mark_failed", "FAILED")])
    def test_pending_transfers_are_settled(self, staff, action, status):
        transfer = Transfer.objects.filter(status="PENDING").first()
        settle(staff, action, [transfer])
        transfer.refresh_from_db()
        assert transfer.status == status

    def test_settled_transfers_are_left_alone(self, staff):
        cancelled = Transfer.objects.filter(status="CANCELLED").first()
        pending = Transfer.objects.filter(status="PENDING").first()
        response = settle(staff, "mark_paid", [cancelled, pending])
        cancelled.refresh_from_db()
        pending.refresh_from_db()
        assert (cancelled.status, pending.status) == ("CANCELLED", "PAID")
        assert b"1 marked as PAID" in response.content
        assert b"1 left alone" in response.content

    def test_transfers_made_in_the_app_are_left_to_the_app(self, staff):
        transfer = Transfer.objects.filter(status="PENDING").first()
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO transfer_details (transfer_id, method, receive_currency, rate, receive_amount, stage) "
                "VALUES (%s, 'CASH', 'USD', 1, 50, 'READY_TO_COLLECT')", [transfer.pk])
        settle(staff, "mark_paid", [transfer])
        transfer.refresh_from_db()
        assert transfer.status == "PENDING"

    def test_who_did_it_is_recorded(self, staff, admin_user):
        transfer = Transfer.objects.filter(status="PENDING").first()
        settle(staff, "mark_paid", [transfer])
        entry = LogEntry.objects.get()
        assert (entry.user, entry.object_id, entry.change_message) == (admin_user, str(transfer.pk), "Marked as PAID")

    def test_looking_does_not_allow_settling(self, viewer):
        transfer = Transfer.objects.filter(status="PENDING").first()
        assert viewer.get(LIST).status_code == 200
        settle(viewer, "mark_paid", [transfer])
        transfer.refresh_from_db()
        assert transfer.status == "PENDING"


@pytest.mark.parametrize("path", ["add/", "1/delete/"])
def test_nothing_can_be_added_or_deleted(staff, path):
    assert staff.get(LIST + path).status_code == 403


def test_a_transfer_cannot_be_edited(staff):
    transfer = Transfer.objects.first()
    assert staff.post(f"{LIST}{transfer.pk}/change/", {"amount": "999"}).status_code == 403


class TestReports:
    def test_all_three_queries_are_found(self):
        assert [q["name"] for q in load_queries()] == ["stuck_pending", "monthly_totals", "never_sent"]

    def test_the_page(self, staff):
        stuck, monthly, never = staff.get("/backoffice/reports/").context["reports"]
        assert [row[1] for row in stuck["rows"]] == ["Tariro Moyo", "Farai Ndlovu"]
        totals = [row[3] for row in monthly["rows"]]
        assert totals == sorted(totals, reverse=True)
        assert [row[1] for row in never["rows"]] == ["Simba Dube", "Nyasha Banda"]

    def test_it_needs_permission(self, client, django_user_model):
        client.force_login(django_user_model.objects.create_user("new", is_staff=True))
        assert client.get("/backoffice/reports/").status_code == 403


class TestSignIn:
    WRONG = {"username": "boss", "password": "wrong"}

    def test_guessing_is_stopped(self, client, admin_user):
        codes = [client.post("/backoffice/login/", self.WRONG).status_code for _ in range(7)]
        assert codes == [200] * 5 + [429] * 2

    def test_even_the_right_password_waits_after_too_many_tries(self, client, admin_user):
        for _ in range(5):
            client.post("/backoffice/login/", self.WRONG)
        response = client.post("/backoffice/login/", {"username": "boss", "password": "a-long-test-password"})
        assert response.status_code == 429

    def test_signing_in(self, client, admin_user):
        response = client.post("/backoffice/login/?next=/backoffice/", {"username": "boss", "password": "a-long-test-password"})
        assert response.status_code == 302

    def test_refused_when_attempts_cannot_be_counted(self, client, admin_user, settings):
        settings.REDIS_URL = "redis://localhost:1"
        assert client.post("/backoffice/login/", self.WRONG).status_code == 503
