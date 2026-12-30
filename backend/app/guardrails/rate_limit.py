"""In-memory limits that protect a public deployment and the AI quota."""
import ipaddress
import math
import time
from collections import deque
from collections.abc import Callable

from starlette.requests import Request

from app.schemas.review import ReviewError

MAX_TRACKED = 10_000


class SlidingWindow:
    """Allow `limit` events per key in any window. A limit of 0 turns it off."""

    def __init__(self, limit: int, seconds: int, code: str, clock: Callable[[], float] = time.monotonic):
        self.limit, self.seconds, self.code, self.clock = limit, seconds, code, clock
        self._events: dict[str, deque[float]] = {}

    def check(self, key: str) -> None:
        """Raise when the key has no allowance left. Nothing is counted."""
        if not self.limit:
            return
        now = self.clock()
        events = self._events.get(key, deque())
        while events and events[0] <= now - self.seconds:
            events.popleft()
        if len(events) >= self.limit:
            raise ReviewError(self.code, 429, math.ceil(events[0] + self.seconds - now))

    def add(self, key: str) -> None:
        if not self.limit:
            return
        if key not in self._events and len(self._events) >= MAX_TRACKED:
            cutoff = self.clock() - self.seconds
            self._events = {k: v for k, v in self._events.items() if v and v[-1] > cutoff}
            if len(self._events) >= MAX_TRACKED:  # refuse rather than forget active limits
                raise ReviewError(self.code, 429, self.seconds)
        self._events.setdefault(key, deque()).append(self.clock())

    def take(self, key: str) -> None:
        self.check(key)
        self.add(key)


def client_key(request: Request, trusted_hops: int) -> str:
    """Identify the caller. Forwarded addresses count only behind known proxies.

    Callers can invent X-Forwarded-For entries, but only on the left. Each trusted
    proxy appends one address on the right.
    """
    address = request.client.host if request.client else "unknown"
    if trusted_hops:
        chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(chain) >= trusted_hops:
            address = chain[-trusted_hops]
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return "unknown"
    if isinstance(parsed, ipaddress.IPv6Address):  # one subscriber usually holds a whole /64
        return str(ipaddress.ip_network((parsed, 64), strict=False))
    return str(parsed)
