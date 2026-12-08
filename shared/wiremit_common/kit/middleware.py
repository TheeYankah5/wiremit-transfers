"""
Gives every request an id, adds security headers to every response, and writes one JSON log line per request.
It is also the last stop for unexpected errors, so that a 500 gets the same headers as everything else.
"""
import json
import logging
import re
import time
import uuid

from fastapi import Request

from .errors import unexpected

logger = logging.getLogger("wiremit.access")

_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")     # anything else from outside could forge log lines
_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cache-control", b"no-store"),
]
# API answers are data: a browser should run and load nothing from them. The /docs page does need its scripts.
_STRICT_CSP = (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'")


class RequestContext:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        headers = dict(scope["headers"])
        incoming = headers.get(b"x-request-id", b"").decode("latin-1")
        request_id = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        began, status = time.perf_counter(), None

        async def send_with_headers(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                extra = [*_HEADERS, (b"x-request-id", request_id.encode())]
                if not scope["path"].endswith("/docs"):
                    extra.append(_STRICT_CSP)
                message["headers"] = [*message["headers"], *extra]
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            logger.exception("unhandled error, request %s", request_id)
            if status is not None:      # the answer is already on its way; it cannot be replaced
                raise
            await unexpected(Request(scope))(scope, receive, send_with_headers)
        finally:
            if not scope["path"].endswith("/health"):      # polled every few seconds; it would drown everything else
                logger.info(json.dumps({
                    "method": scope["method"], "path": scope["path"], "status": status,
                    "ms": round((time.perf_counter() - began) * 1000, 1), "requestId": request_id,
                }))
