"""
An optional key for the API. The brief's endpoints have no sign-in, so by default anyone who can reach them may use them.
Set API_KEY, and callers must send it in X-API-Key.
"""
import secrets
from typing import Annotated

from fastapi import Security
from fastapi.security import APIKeyHeader

from wiremit_common.kit.errors import ApiError

from .config import settings

_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def require_key(key: Annotated[str | None, Security(_header)]) -> None:
    # compare_digest takes the same time however wrong the key is, so it cannot be guessed letter by letter.
    if settings.api_key and not secrets.compare_digest((key or "").encode(), settings.api_key.encode()):
        raise ApiError(401, "unauthorized", "Send the API key in the X-API-Key header")
