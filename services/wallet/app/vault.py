"""
What somebody's ID says (number, date of birth, village...) is encrypted before it goes into the database. A stolen copy of
the database, or anyone with only a database login, sees nothing but noise.
"""

import base64
import hashlib

from cryptography.fernet import Fernet

from .config import settings
from .schemas import IdDetails

_fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"id-details:" + settings.secret_key.encode()).digest()))


def lock(details: IdDetails) -> str:
    return _fernet.encrypt(details.model_dump_json().encode()).decode()


def unlock(locked: str | None) -> IdDetails | None:
    return IdDetails.model_validate_json(_fernet.decrypt(locked.encode())) if locked else None
