"""
Limits sign-in attempts to the back office, so passwords cannot be guessed by trying thousands.

Same limiter as the API, with one difference: if Redis is down, sign-in is refused. Here the risk of letting a guesser
through is worse than the risk of keeping a colleague waiting.
"""
import logging
import time

import redis
from django.conf import settings
from django.http import HttpResponse

from wiremit_common import ratelimit

logger = logging.getLogger("wiremit.backoffice")


class LoginRateLimit:
    def __init__(self, get_response):
        self.get_response = get_response
        self.redis = redis.from_url(settings.REDIS_URL, socket_timeout=0.5, socket_connect_timeout=0.5)

    def __call__(self, request):
        if request.method == "POST" and request.path == "/backoffice/login/":
            refusal = self.check(request)
            if refusal:
                return refusal
        return self.get_response(request)

    def check(self, request):
        caller = request.headers.get("X-Real-IP") or request.META["REMOTE_ADDR"]
        rate = ratelimit.Rate.parse(settings.LOGIN_RATE_LIMIT)
        try:
            result = self.redis.eval(ratelimit.SCRIPT, 1, ratelimit.key("login", caller), *rate.script_args(time.time()))
        except redis.RedisError as exc:
            logger.error("rate limiter unavailable, refusing sign-in: %s", exc)
            return HttpResponse("Sign-in is temporarily unavailable.", status=503, content_type="text/plain")
        decision = ratelimit.Decision.from_script(result, rate)
        if decision.allowed:
            return None
        return HttpResponse("Too many sign-in attempts. Wait a minute and try again.", status=429,
                            headers=decision.headers(), content_type="text/plain")
