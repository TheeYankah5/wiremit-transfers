"""
Rate limits for FastAPI. As a dependency, per IP address:  dependencies=[Depends(rate_limit("create"))]
The rate is the service's setting called rate_limit_<scope>.

If Redis is down, requests are let through: not being able to count is no reason to stop people sending money, and
nginx still applies its own limit in front of us. Where the danger is guessing (passwords, codes), pass
fail_closed=True and they are refused instead.
"""
import logging
import time

from fastapi import Request, Response
from redis.exceptions import RedisError

from wiremit_common import ratelimit

from .errors import ApiError

logger = logging.getLogger("wiremit")


def caller(request: Request) -> str:
    # nginx sets X-Real-IP itself, overwriting anything the client sent, and it is the only way in.
    return request.headers.get("x-real-ip") or request.client.host


async def hit(request: Request, scope: str, who: str, fail_closed: bool = False) -> dict[str, str]:
    """Count one attempt by `who`. Raises a 429 when there have been too many; otherwise returns headers to send back."""
    rate = ratelimit.Rate.parse(getattr(request.app.state.settings, f"rate_limit_{scope}"))
    try:
        result = await request.app.state.redis.eval(ratelimit.SCRIPT, 1, ratelimit.key(scope, who), *rate.script_args(time.time()))
    except RedisError as exc:
        logger.error("rate limiter unavailable: %s", exc)
        if fail_closed:
            raise ApiError(503, "unavailable", "The service is temporarily unavailable. Please try again.") from exc
        return {}
    decision = ratelimit.Decision.from_script(result, rate)
    if not decision.allowed:
        headers = decision.headers()
        wait = headers["Retry-After"]
        raise ApiError(429, "rate_limited", f"Too many requests. Try again in {wait} second{'' if wait == '1' else 's'}.", headers)
    return decision.headers()


def rate_limit(scope: str, fail_closed: bool = False):
    async def check(request: Request, response: Response) -> None:
        response.headers.update(await hit(request, scope, caller(request), fail_closed))

    return check
