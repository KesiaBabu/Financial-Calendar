"""Resilience primitives: TTL+stale cache, single-flight, rate budgets, circuit breakers, HTTP."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import OrderedDict, deque
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional

import httpx

from .config import settings

log = logging.getLogger("terminal")


# ------------------------------------------------------------------ errors
class ProviderError(Exception):
    """kind: no_key | budget | breaker_open | network | server | rate_limited | auth | not_found | parse"""

    def __init__(self, provider: str, kind: str, detail: str = ""):
        super().__init__(f"{provider}:{kind}:{detail}")
        self.provider, self.kind, self.detail = provider, kind, detail

    NAMES = {"finnhub": "Finnhub", "yahoo": "Yahoo Finance", "coingecko": "CoinGecko", "frankfurter": "Frankfurter",
             "faireconomy": "Economic calendar feed", "rss": "RSS news feeds", "fred": "FRED"}

    def human(self) -> str:
        name = self.NAMES.get(self.provider, self.provider)
        msg = {
            "no_key": "API key not configured",
            "budget": "local free-tier request budget exhausted",
            "breaker_open": "temporarily paused after repeated failures",
            "network": f"network error ({self.detail})" if self.detail else "network error",
            "server": f"provider error ({self.detail})" if self.detail else "provider error",
            "rate_limited": "rate limit reached",
            "auth": "request rejected (invalid key or endpoint not on free plan)",
            "not_found": "symbol/data not found",
            "parse": "unexpected response format",
        }.get(self.kind, self.kind)
        return f"{name}: {msg}"


class AllFailed(Exception):
    def __init__(self, attempts: list[str]):
        super().__init__("; ".join(attempts))
        self.attempts = attempts


# ------------------------------------------------------------------ rate budget
class RateBudget:
    def __init__(self, per_minute: int):
        self.per_minute = max(1, per_minute)
        self.calls: deque[float] = deque()

    def _trim(self, now: float):
        while self.calls and now - self.calls[0] > 60:
            self.calls.popleft()

    def try_acquire(self) -> bool:
        now = time.monotonic()
        self._trim(now)
        if len(self.calls) >= self.per_minute:
            return False
        self.calls.append(now)
        return True

    def used(self) -> int:
        self._trim(time.monotonic())
        return len(self.calls)


BUDGETS = {k: RateBudget(v) for k, v in settings.budgets.items()}


# ------------------------------------------------------------------ health + breaker
@dataclass
class EndpointHealth:
    successes: int = 0
    failures: int = 0
    consecutive: int = 0
    last_success: Optional[float] = None
    last_error: Optional[str] = None
    last_error_at: Optional[float] = None
    open_until: float = 0.0


HEALTH: dict[str, EndpointHealth] = {}
TRIPPING = {"network", "server", "rate_limited", "auth"}


def _h(key: str) -> EndpointHealth:
    return HEALTH.setdefault(key, EndpointHealth())


def breaker_open(key: str) -> bool:
    return _h(key).open_until > time.time()


def record_success(key: str):
    h = _h(key)
    h.successes += 1
    h.consecutive = 0
    h.open_until = 0.0
    h.last_success = time.time()


def record_failure(key: str, err: ProviderError, retry_after: float = 0):
    h = _h(key)
    h.failures += 1
    h.last_error = err.human()
    h.last_error_at = time.time()
    if err.kind in TRIPPING:
        h.consecutive += 1
        if err.kind == "auth":
            cool = 600
        elif err.kind == "rate_limited":
            cool = max(60, retry_after)
        elif h.consecutive >= 3:
            cool = min(300, 15 * 2 ** (h.consecutive - 3))
        else:
            cool = 0
        if cool:
            h.open_until = time.time() + cool


# ------------------------------------------------------------------ HTTP
_client: Optional[httpx.AsyncClient] = None
UA = "Mozilla/5.0 (compatible; FinancialTerminal/2.0; +https://github.com/)"


def client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.read_timeout, connect=settings.connect_timeout),
            limits=httpx.Limits(max_connections=40, max_keepalive_connections=10),
            headers={"User-Agent": UA, "Accept": "application/json, text/xml, */*"},
            follow_redirects=True,
        )
    return _client


async def close_client():
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


async def fetch(
    provider: str,
    endpoint: str,
    url: str,
    *,
    params: Optional[dict] = None,
    headers: Optional[dict] = None,
    kind: str = "json",
) -> Any:
    """GET with breaker + budget + error classification. Error details never contain URLs/keys."""
    key = f"{provider}:{endpoint}"
    if breaker_open(key):
        raise ProviderError(provider, "breaker_open")
    budget = BUDGETS.get(provider)
    if budget and not budget.try_acquire():
        raise ProviderError(provider, "budget")
    retry_after = 0.0
    try:
        resp = await client().get(url, params=params, headers=headers)
        sc = resp.status_code
        if sc == 404:
            err = ProviderError(provider, "not_found")
        elif sc in (401, 403):
            err = ProviderError(provider, "auth", str(sc))
        elif sc == 429:
            try:
                retry_after = float(resp.headers.get("retry-after", 0))
            except ValueError:
                retry_after = 0
            err = ProviderError(provider, "rate_limited", "429")
        elif sc >= 400:
            err = ProviderError(provider, "server", str(sc))
        else:
            err = None
    except httpx.TimeoutException:
        err = ProviderError(provider, "network", "timeout")
    except httpx.HTTPError as e:
        err = ProviderError(provider, "network", type(e).__name__)
    if err:
        record_failure(key, err, retry_after)
        raise err
    try:
        data = resp.json() if kind == "json" else resp.content
    except ValueError:
        e = ProviderError(provider, "parse")
        record_failure(key, e)
        raise e
    record_success(key)
    return data


def describe_error(e: BaseException) -> str:
    """Human-readable, secret-free description of any failure (never the raw exception text)."""
    if isinstance(e, ProviderError):
        return e.human()
    if isinstance(e, AllFailed):
        return "; ".join(e.attempts)
    return type(e).__name__


# ------------------------------------------------------------------ cache
@dataclass
class CacheResult:
    value: Any
    state: str  # "fresh" (cached within ttl or just fetched) | "stale" (provider failed, old value)
    fetched_at: float
    error: Optional[str] = None


class TTLCache:
    def __init__(self, max_items: int = 3000):
        self.data: "OrderedDict[str, tuple[float, Any]]" = OrderedDict()
        self.max = max_items
        self.inflight: dict[str, asyncio.Future] = {}
        self.hits = self.misses = self.stale_served = 0

    def peek(self, key: str):
        v = self.data.get(key)
        return v

    def put(self, key: str, value: Any):
        self.data[key] = (time.time(), value)
        self.data.move_to_end(key)
        while len(self.data) > self.max:
            self.data.popitem(last=False)

    def put_at(self, key: str, value: Any, ts: float):
        self.put(key, value)
        self.data[key] = (ts, value)

    async def get_or_fetch(
        self, key: str, ttl: float, stale_max: float, fetch_fn: Callable[[], Awaitable[Any]]
    ) -> CacheResult:
        now = time.time()
        hit = self.data.get(key)
        if hit and now - hit[0] <= ttl:
            self.hits += 1
            return CacheResult(hit[1], "fresh", hit[0])
        # single-flight: concurrent identical requests share one upstream call
        fut = self.inflight.get(key)
        if fut is not None:
            return await asyncio.shield(fut)  # shares success *or* failure of the leader

        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        self.inflight[key] = fut
        self.misses += 1
        try:
            value = await fetch_fn()
            self.put(key, value)
            res = CacheResult(value, "fresh", time.time())
            fut.set_result(res)
            return res
        except Exception as e:  # provider chain failed
            hit = self.data.get(key)
            if hit and time.time() - hit[0] <= stale_max:
                self.stale_served += 1
                res = CacheResult(hit[1], "stale", hit[0], describe_error(e))
                fut.set_result(res)
                return res
            fut.set_exception(e)
            fut.exception()  # mark retrieved
            raise
        finally:
            self.inflight.pop(key, None)

    def stats(self) -> dict:
        return {"items": len(self.data), "hits": self.hits, "misses": self.misses, "stale_served": self.stale_served}


cache = TTLCache()


# ------------------------------------------------------------------ helpers
def iso(ts: Optional[float]) -> Optional[str]:
    if ts is None:
        return None
    from datetime import datetime, timezone

    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def humanize_age(seconds: float) -> str:
    s = int(max(0, seconds))
    if s < 90:
        return f"{s}s"
    if s < 5400:
        return f"{s // 60}m"
    if s < 172800:
        return f"{s // 3600}h"
    return f"{s // 86400}d"


async def first_success(attempts: list[str], steps: list[tuple[str, Callable[[], Awaitable[Any]]]]):
    """Run provider steps in order; return (value, provider_name). Raise AllFailed with reasons."""
    for name, fn in steps:
        try:
            return await fn(), name
        except ProviderError as e:
            attempts.append(e.human())
        except Exception as e:  # defensive: never let a parser bug take the endpoint down
            log.warning("provider %s unexpected failure: %s", name, type(e).__name__)
            attempts.append(f"{name}: unexpected {type(e).__name__}")
    raise AllFailed(attempts)
