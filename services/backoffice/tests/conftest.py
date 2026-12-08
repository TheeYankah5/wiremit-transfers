from pathlib import Path

import pytest
import redis
from django.contrib.auth.models import Permission, User
from django.db import connection


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """Django makes an empty test database; add our own tables and sample data to it."""
    with django_db_blocker.unblock(), connection.cursor() as cursor:
        cursor.execute(Path("/db/schema.sql").read_text())
        cursor.execute(Path("/db/seed.sql").read_text())
        cursor.execute(Path("/db/wallet.sql").read_text())


@pytest.fixture(autouse=True)
def quick_and_steady(settings):
    """The tests must not depend on how fast the machine is."""
    # Real password hashing is slow on purpose. Nothing here is worth protecting.
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    # With 5/min, a slow machine earns a new attempt (one every 12 seconds) in the middle of a test.
    settings.LOGIN_RATE_LIMIT = "5/hour"
    redis.from_url(settings.REDIS_URL).flushdb()


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser("boss", password="a-long-test-password")


@pytest.fixture
def staff(client, admin_user):
    client.force_login(admin_user)
    return client


@pytest.fixture
def viewer(client, db):
    """A colleague who may look at transfers but not settle them."""
    user = User.objects.create_user("viewer", password="a-long-test-password", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_transfer"))
    client.force_login(user)
    return client
