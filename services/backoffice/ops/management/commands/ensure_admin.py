"""Create the first staff login from BACKOFFICE_ADMIN_USER and BACKOFFICE_ADMIN_PASSWORD. Does nothing if it exists."""
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = __doc__

    def handle(self, *args, **options):
        User = get_user_model()
        username = os.environ["BACKOFFICE_ADMIN_USER"]
        password = os.environ["BACKOFFICE_ADMIN_PASSWORD"]
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"Staff login {username!r} already exists")
            return
        user = User(username=username)
        validate_password(password, user)
        User.objects.create_superuser(username, password=password)
        self.stdout.write(f"Created staff login {username!r}")
