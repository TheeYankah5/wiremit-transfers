"""
Rate limiting in Redis, shared by the API and the back office.

The method is GCRA. Each caller has one number in Redis: the time at which their allowance will be full again. Every
request pushes that time forward by one step (60s / limit). If it would land more than one full period ahead, the
request is refused. Compared with "count requests per minute" it uses one key per caller, and nobody can send a double
burst on either side of the minute mark.

It runs as a Lua script because Redis runs a script in one go: two simultaneous requests cannot both read the old value
and both be let through.
"""
import re
from dataclasses import dataclass

# KEYS[1] = the caller's key.  ARGV = microseconds per request, requests allowed per period, time now in microseconds.
# Returns {allowed (0 or 1), milliseconds until a retry would work, requests left}
SCRIPT = """
local step = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local full_at = tonumber(redis.call('GET', KEYS[1]))
if not full_at or full_at < now then full_at = now end

local next_full_at = full_at + step
local too_far_by = next_full_at - now - step * limit
if too_far_by > 0 then
  return {0, math.ceil(too_far_by / 1000), 0}
end

redis.call('SET', KEYS[1], string.format('%.0f', next_full_at), 'PX', math.ceil((next_full_at - now) / 1000) + 1000)
return {1, 0, math.floor((now + step * limit - next_full_at) / step)}
"""

_PERIODS = {"sec": 1, "min": 60, "hour": 3600}
_RATE = re.compile(r"^(\d+)/(sec|min|hour)$")


@dataclass(frozen=True)
class Rate:
    limit: int
    period_seconds: int

    @classmethod
    def parse(cls, text: str) -> "Rate":
        """'10/min' -> Rate(10, 60)"""
        match = _RATE.match(text.strip())
        if not match or int(match[1]) < 1:
            raise ValueError(f"Bad rate {text!r}: write it like 10/min, 5/sec or 100/hour")
        return cls(int(match[1]), _PERIODS[match[2]])

    def script_args(self, now_seconds: float) -> list[int]:
        return [self.period_seconds * 1_000_000 // self.limit, self.limit, int(now_seconds * 1_000_000)]


@dataclass(frozen=True)
class Decision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int

    @classmethod
    def from_script(cls, result: list, rate: Rate) -> "Decision":
        allowed, retry_ms, remaining = (int(value) for value in result)
        return cls(bool(allowed), rate.limit, remaining, -(-retry_ms // 1000))  # seconds, rounded up

    def headers(self) -> dict[str, str]:
        headers = {"X-RateLimit-Limit": str(self.limit), "X-RateLimit-Remaining": str(self.remaining)}
        if not self.allowed:
            headers["Retry-After"] = str(max(1, self.retry_after_seconds))
        return headers


def key(scope: str, caller: str) -> str:
    return f"wiremit:rl:{scope}:{caller}"
