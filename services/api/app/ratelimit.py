"""
Per-caller rate limits. Use as a dependency:  dependencies=[Depends(rate_limit("create"))]

If Redis is down, requests are let through: not being able to count is no reason to stop people sending money, and
nginx still applies its own limit in front of us.
"""
import logging
import time

from fastapi import Request, Response
from redis.exceptions import RedisError

from wiremit_common import ratelimit

from .config import settings
from .errors import ApiError

logger = logging.getLogger("wiremit.api")


def caller(request: Request) -> str:
    # nginx sets X-Real-IP itself, overwriting anything the client sent, and it is the only way in.
    return request.headers.get("x-real-ip") or request.client.host


def rate_limit(scope: str):
    async def check(request: Request, response: Response) -> None:
        rate = ratelimit.Rate.parse(getattr(settings, f"rate_limit_{scope}"))
        try:
            result = await request.app.state.redis.eval(
                ratelimit.SCRIPT, 1, ratelimit.key(scope, caller(request)), *rate.script_args(time.time())
            )
        except RedisError as exc:
            logger.error("rate limiter unavailable: %s", exc)
            return
        decision = ratelimit.Decision.from_script(result, rate)
        if not decision.allowed:
            headers = decision.headers()
            wait = headers["Retry-After"]
            message = f"Too many requests. Try again in {wait} second{'' if wait == '1' else 's'}."
            raise ApiError(429, "rate_limited", message, headers)
        response.headers.update(decision.headers())

    return check
