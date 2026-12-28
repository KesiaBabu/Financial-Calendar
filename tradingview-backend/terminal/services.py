"""Business logic: quotes, history, movers, fundamentals, news, macro, search.

Status vocabulary (always explicit, never inferred by the UI):
  LIVE         fresh tick from a real-time capable provider, trade timestamp recent
  DELAYED      fetched just now, but the feed is delayed / end-of-day / market closed
  CACHED       provider failed *now*; serving the last good server-side copy (age + original time shown)
  SIMULATED    generated locally because no live data could be obtained  (NOT LIVE)
  UNAVAILABLE  nothing available and we refuse to invent a value
"""
from __future__ import annotations

import asyncio
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from . import catalog as cat
from . import providers as P
from . import sim
from .config import settings
from .core import AllFailed, ProviderError, cache, describe_error, first_success, humanize_age, iso

LIVE, DELAYED, CACHED, SIMULATED, UNAVAILABLE, MIXED = "LIVE", "DELAYED", "CACHED", "SIMULATED", "UNAVAILABLE", "MIXED"
LIVE_MAX_AGE = 300  # seconds: a tick older than this is not presented as LIVE

RANGES = {  # key: (yahoo range, yahoo interval, cache ttl s)
    "1D": ("1d", "5m", 60), "5D": ("5d", "15m", 180), "1M": ("1mo", "1d", 600), "3M": ("3mo", "1d", 900),
    "6M": ("6mo", "1d", 900), "YTD": ("ytd", "1d", 900), "1Y": ("1y", "1d", 1800), "5Y": ("5y", "1wk", 3600),
    "MAX": ("max", "1mo", 3600),
}


# ------------------------------------------------------------------ envelope
def aggregate(statuses: list[str]) -> str:
    s = set(statuses)
    if not s:
        return UNAVAILABLE
    if s <= {LIVE, DELAYED}:  # a blend of live and delayed rows is simply 'delayed' overall; rows keep their own status
        return DELAYED if DELAYED in s else LIVE
    return next(iter(s)) if len(s) == 1 else MIXED


def envelope(data: Any, status: str, source: str, as_of: Optional[float] = None, reason: Optional[str] = None,
             **extra) -> dict:
    return {"status": status, "source": source, "as_of": iso(as_of), "fetched_at": iso(time.time()),
            "reason": reason, "data": data, **extra}


def _reason(attempts_msg: str) -> str:
    return f"Live data unavailable — {attempts_msg}" if attempts_msg else "Live data unavailable"


# ------------------------------------------------------------------ quotes
def classify(inst: cat.Instrument, raw: dict, now: float) -> tuple[str, Optional[str]]:
    as_of = raw.get("as_of")
    if raw.get("daily"):
        return DELAYED, "End-of-day reference rate (not a live quote)"
    if raw.get("realtime"):
        if as_of is None:
            return DELAYED, "Provider returned no trade timestamp"
        age = now - as_of
        if age <= LIVE_MAX_AGE:
            return LIVE, None
        return DELAYED, f"Last trade {humanize_age(age)} ago — market closed or no recent trades"
    return DELAYED, f"{raw.get('source', 'Provider')} feed is delayed (≈15 min or end-of-day)"


def _decimals(inst: cat.Instrument, price: Optional[float]) -> int:
    if price is None:
        return 2
    if inst.cls == "forex":
        return 2 if price > 50 else 4
    if price < 1:
        return 4
    if price < 10 and inst.cls == "crypto":
        return 4
    return 2


def build_quote(inst: cat.Instrument, raw: Optional[dict], state: str, fetched_at: float, reason: Optional[str],
                failure: Optional[str] = None) -> dict:
    """state: fresh | stale | sim | none"""
    now = time.time()
    ms = cat.market_state(inst.region)
    base = {"symbol": inst.symbol, "name": inst.name, "asset_class": inst.cls, "region": inst.region,
            "market_state": ms["state"], "market_hours": ms["label"], "unit": inst.unit}
    if raw is None or state == "none":
        return {**base, "price": None, "change": None, "change_pct": None, "status": UNAVAILABLE, "source": None,
                "as_of": None, "fetched_at": iso(now), "age_seconds": None, "decimals": 2,
                "reason": _reason(failure or "no provider returned data for this symbol")}
    q = {**base,
         "name": inst.name if inst.in_catalog else (raw.get("name") or inst.name),
         "price": raw.get("price"), "change": raw.get("change"), "change_pct": raw.get("change_pct"),
         "open": raw.get("open"), "high": raw.get("high"), "low": raw.get("low"), "prev_close": raw.get("prev_close"),
         "volume": raw.get("volume"), "market_cap": raw.get("market_cap"), "w52_high": raw.get("w52_high"),
         "w52_low": raw.get("w52_low"), "spark": raw.get("spark"), "currency": raw.get("currency") or inst.currency or None,
         "exchange": raw.get("exchange"), "source": raw.get("source"), "decimals": _decimals(inst, raw.get("price")),
         "fetched_at": iso(fetched_at), "as_of": iso(raw.get("as_of"))}
    if state == "sim":
        q.update(status=SIMULATED, as_of=None, fetched_at=iso(now), age_seconds=0,
                 reason=f"SIMULATED DATA – NOT LIVE. {_reason(failure or '')}")
    elif state == "stale":
        orig, _ = classify(inst, raw, fetched_at)
        age = now - fetched_at
        q.update(status=CACHED, age_seconds=int(age), origin_status=orig,
                 reason=f"Providers failing now ({failure}). Last good data was fetched {humanize_age(age)} ago "
                        f"({iso(fetched_at)}); it is NOT current.")
    else:
        st, why = classify(inst, raw, now)
        q.update(status=st, reason=why, age_seconds=int(now - (raw.get("as_of") or fetched_at)))
    return q


async def _live_quote(inst: cat.Instrument, attempts: list[str]) -> dict:
    steps = []
    if inst.cls in ("equity", "etf"):
        steps = [("finnhub", lambda: P.finnhub_quote(inst.finnhub_symbol)), ("yahoo", lambda: P.yahoo_quote(inst.symbol))]
    else:
        steps = [("yahoo", lambda: P.yahoo_quote(inst.symbol))]
    raw, name = await first_success(attempts, steps)
    if name == "yahoo":
        raw["realtime"] = inst.realtime_feed
    # Finnhub 'quote' omits some fields; keep what we have
    return raw


async def _fx_daily_fallback(inst: cat.Instrument, attempts: list[str]) -> dict:
    base, quote = inst.symbol[:3], inst.symbol[3:6]
    end = date.today()
    series = await P.frankfurter_series(base, quote, end - timedelta(days=10), end)
    last = series[-1]
    prev = series[-2]["c"] if len(series) > 1 else None
    chg = last["c"] - prev if prev else None
    return {"price": last["c"], "change": chg, "change_pct": chg / prev * 100 if chg is not None and prev else None,
            "prev_close": prev, "as_of": last["t"], "daily": True, "source": "Frankfurter (ECB reference)",
            "realtime": False}


# Server-side cache lifetime per asset class. Delayed feeds (indices/futures ≈ 15 min behind) gain nothing from
# sub-minute refreshes, so they're cached longer - this is what keeps a busy dashboard inside the free-tier budgets.
QUOTE_TTL = {"equity": 30, "etf": 30, "crypto": 30, "forex": 60, "index": 120, "commodity": 120}


def _quote_ttl(inst) -> int:
    return QUOTE_TTL.get(inst.cls, 60)


async def _quote_one(inst: cat.Instrument, prefetched: Optional[dict], pre_state: str, pre_err: Optional[str],
                     pre_at: float) -> dict:
    if prefetched:
        return build_quote(inst, dict(prefetched), "stale" if pre_state == "stale" else "fresh", pre_at, None, pre_err)
    attempts: list[str] = []
    if pre_err:
        attempts.append(pre_err)

    async def fetch_live():
        try:
            return await _live_quote(inst, attempts)
        except AllFailed:
            if inst.cls == "forex" and len(inst.symbol) >= 6:
                try:
                    return await _fx_daily_fallback(inst, attempts)
                except Exception as e:  # ProviderError etc.
                    attempts.append(getattr(e, "human", lambda: "Frankfurter failed")())
            raise AllFailed(attempts)

    try:
        res = await cache.get_or_fetch(f"q:{inst.symbol}", _quote_ttl(inst), 1800, fetch_live)
        return build_quote(inst, dict(res.value), res.state, res.fetched_at, None, res.error)
    except AllFailed as e:
        msg = "; ".join(e.attempts)
        if inst.in_catalog:
            return build_quote(inst, sim.sim_quote(inst), "sim", time.time(), None, msg)
        return build_quote(inst, None, "none", time.time(), None, msg)


async def get_quotes(symbols: list[str]) -> list[dict]:
    seen, insts = set(), []
    for s in symbols:
        s = cat.normalize(s)
        if s and s not in seen and cat.valid_symbol(s):
            seen.add(s)
            insts.append(cat.resolve(s))
    # crypto: one CoinGecko call for the whole batch (saves free-tier budget)
    cg_map, cg_state, cg_err, cg_at = {}, "fresh", None, time.time()
    cg = [i for i in insts if i.cls == "crypto" and i.cg]
    if cg:
        ids = sorted({i.cg for i in cg})
        try:
            res = await cache.get_or_fetch("cgm:" + ",".join(ids), 30, 1800, lambda: P.coingecko_markets(ids))
            cg_map, cg_state, cg_at = res.value, res.state, res.fetched_at
            if res.state == "stale":
                cg_err = res.error
        except Exception as e:
            cg_err = describe_error(e)
    sem = asyncio.Semaphore(8)

    async def one(i):
        async with sem:
            pre = cg_map.get(i.cg) if i.cls == "crypto" and i.cg else None
            return await _quote_one(i, pre, cg_state, cg_err if i.cls == "crypto" else None, cg_at)

    return list(await asyncio.gather(*(one(i) for i in insts)))


def quotes_envelope(quotes: list[dict]) -> dict:
    sts = [q["status"] for q in quotes]
    srcs = sorted({q["source"] for q in quotes if q.get("source")})
    reasons = [q["reason"] for q in quotes if q.get("reason") and q["status"] in (SIMULATED, CACHED, UNAVAILABLE)]
    counts = {s: sts.count(s) for s in set(sts)}
    return envelope(quotes, aggregate(sts), ", ".join(srcs) or "—", reason=reasons[0] if reasons else None, counts=counts)


# ------------------------------------------------------------------ history
def _hist_status(inst, rng: str, raw: dict, state: str, fetched_at: float, err: Optional[str]) -> tuple[str, Optional[str]]:
    now = time.time()
    candles = raw["candles"]
    last_t = candles[-1]["t"] if candles else None
    if state == "stale":
        return CACHED, (f"Providers failing now ({err}). Chart data fetched {humanize_age(now - fetched_at)} ago "
                        f"({iso(fetched_at)}); it is NOT current.")
    if raw.get("daily"):
        return DELAYED, "End-of-day reference rates"
    if rng in ("1D", "5D") and raw.get("realtime") and last_t and now - last_t <= LIVE_MAX_AGE:
        return LIVE, None
    if rng in ("1D", "5D") and last_t:
        return DELAYED, f"Last bar {humanize_age(now - last_t)} ago — feed delayed or market closed"
    return DELAYED, "Historical candles; the most recent bar may be delayed"


async def get_history(symbol: str, rng: str) -> dict:
    inst = cat.resolve(symbol)
    yr, yi, ttl = RANGES[rng]
    attempts: list[str] = []

    async def fetch_live():
        steps = [("yahoo", lambda: P.yahoo_chart(inst.symbol, yr, yi))]
        if inst.cls == "crypto" and inst.cg and rng not in ("5Y", "MAX"):
            days = {"1D": 1, "5D": 7, "1M": 30, "3M": 90, "6M": 180, "YTD": 365, "1Y": 365}[rng]
            steps.append(("coingecko", lambda: P.coingecko_ohlc(inst.cg, days)))
        if inst.cls == "forex" and len(inst.symbol) >= 6 and rng not in ("1D", "5D"):
            span = {"1M": 35, "3M": 95, "6M": 190, "YTD": 370, "1Y": 370, "5Y": 1830, "MAX": 3650}[rng]
            steps.append(("frankfurter", lambda: P.frankfurter_series(inst.symbol[:3], inst.symbol[3:6],
                                                                     date.today() - timedelta(days=span), date.today())))
        out, name = await first_success(attempts, steps)
        if name == "yahoo":
            if not out["candles"]:
                raise AllFailed(attempts + ["yahoo: no candles returned"])
            return {"candles": out["candles"], "source": "Yahoo Finance", "realtime": inst.realtime_feed}
        if name == "coingecko":
            return {"candles": out, "source": "CoinGecko", "realtime": True}
        return {"candles": out, "source": "Frankfurter (ECB reference)", "realtime": False, "daily": True}

    try:
        res = await cache.get_or_fetch(f"h:{inst.symbol}:{rng}", ttl, 86400, fetch_live)
        st, why = _hist_status(inst, rng, res.value, res.state, res.fetched_at, res.error)
        raw = res.value
        last = raw["candles"][-1]["t"] if raw["candles"] else None
        return envelope({"symbol": inst.symbol, "name": inst.name, "range": rng, "candles": raw["candles"],
                         "has_volume": any(c["v"] for c in raw["candles"])}, st, raw["source"], last, why)
    except AllFailed as e:
        msg = "; ".join(e.attempts)
        if inst.in_catalog:
            c = sim.sim_history(inst, rng)
            return envelope({"symbol": inst.symbol, "name": inst.name, "range": rng, "candles": c,
                             "has_volume": inst.cls != "forex"}, SIMULATED, "Simulation engine", None,
                            f"SIMULATED DATA – NOT LIVE. {_reason(msg)}")
        return envelope({"symbol": inst.symbol, "name": inst.name, "range": rng, "candles": [], "has_volume": False},
                        UNAVAILABLE, "—", None, _reason(msg or "no provider returned data for this symbol"))


# ------------------------------------------------------------------ movers
async def get_movers(limit: int = 8) -> dict:
    qs = await get_quotes(cat.GROUPS["movers"])
    ok = [q for q in qs if q.get("price") is not None and q.get("change_pct") is not None]
    by = sorted(ok, key=lambda q: q["change_pct"], reverse=True)
    with_vol = [q for q in ok if q.get("volume")]
    active = sorted(with_vol, key=lambda q: q["volume"] * q["price"], reverse=True)[:limit] if len(with_vol) >= len(ok) / 2 else []
    sectors = {i["symbol"]: i.get("sector") for i in cat._CAT["items"]}
    heat = [{"symbol": q["symbol"], "name": q["name"], "change_pct": q["change_pct"], "price": q["price"],
             "status": q["status"], "sector": sectors.get(q["symbol"]),
             "weight": (cat.resolve(q["symbol"]).mcap_b or 100)} for q in ok]
    env = quotes_envelope(qs)
    env["data"] = {"gainers": by[:limit], "losers": list(reversed(by[-limit:])), "active": active,
                   "active_available": bool(active), "heatmap": heat,
                   "universe": "Tracked universe: 24 large-cap US stocks (not the full market)"}
    return env


# ------------------------------------------------------------------ fundamentals
async def _section(key: str, ttl: int, fn):
    try:
        res = await cache.get_or_fetch(key, ttl, 86400, fn)
        return res.value, res.state, res.fetched_at, res.error
    except AllFailed as e:
        return None, "fail", None, "; ".join(e.attempts)
    except Exception as e:
        return None, "fail", None, getattr(e, "human", lambda: type(e).__name__)()


def _wrap(fn):
    async def inner():
        attempts: list[str] = []
        v, _ = await first_success(attempts, [("finnhub", fn)])
        return v
    return inner


async def get_fundamentals(symbol: str) -> dict:
    inst = cat.resolve(symbol)
    if inst.cls not in ("equity", "etf"):
        return envelope({"symbol": inst.symbol, "applicable": False, "sections": {}}, UNAVAILABLE, "—", None,
                        "Company fundamentals apply to stocks/ETFs only.")
    s = inst.finnhub_symbol
    names = ["profile", "metrics", "recommendations", "earnings"]
    fns = [lambda: P.finnhub_profile(s), lambda: P.finnhub_metrics(s), lambda: P.finnhub_recommendations(s),
           lambda: P.finnhub_earnings_history(s)]
    ttls = [3600, 3600, 6 * 3600, 6 * 3600]
    results = await asyncio.gather(*[_section(f"f:{n}:{inst.symbol}", t, _wrap(f)) for n, t, f in zip(names, ttls, fns)])
    simf = sim.sim_fundamentals(inst) if inst.in_catalog else None
    data, sections = {"symbol": inst.symbol, "name": inst.name, "applicable": True}, {}
    for n, (val, state, fat, err) in zip(names, results):
        if val is not None:
            st = CACHED if state == "stale" else LIVE
            sections[n] = {"status": st, "source": "Finnhub", "as_of": iso(fat),
                           "reason": f"Providers failing now ({err}); last good copy from {iso(fat)}" if st == CACHED else None}
            data[n] = val
        elif simf:
            sections[n] = {"status": SIMULATED, "source": "Simulation engine", "as_of": None,
                           "reason": f"SIMULATED DATA – NOT LIVE. {_reason(err or '')}"}
            data[n] = simf[n]
        else:
            sections[n] = {"status": UNAVAILABLE, "source": None, "as_of": None, "reason": _reason(err or "")}
            data[n] = None
    data["sections"] = sections
    sts = [v["status"] for v in sections.values()]
    first_bad = next((v["reason"] for v in sections.values() if v["reason"]), None)
    return envelope(data, aggregate(sts), "Finnhub", None, first_bad)


# ------------------------------------------------------------------ news
_KW = {"forex": ("dollar", "euro", "yen", "sterling", "currency", "forex", "fx ", "central bank"),
       "crypto": ("bitcoin", "crypto", "ethereum", "blockchain", "token", "stablecoin"),
       "merger": ("merger", "acquisition", "acquire", "takeover", "buyout", "deal")}


async def get_news(category: str, symbol: Optional[str], q: Optional[str], limit: int) -> dict:
    sym = cat.normalize(symbol) if symbol else None
    attempts: list[str] = []

    async def fetch_live():
        steps = []
        if sym:
            f = cat.resolve(sym).finnhub_symbol
            end = date.today()
            steps.append(("finnhub", lambda: P.finnhub_company_news(f, end - timedelta(days=7), end)))
            steps.append(("rss", lambda: P.rss("yahoo", settings.yahoo_symbol_rss,
                                               {"s": sym, "region": "US", "lang": "en-US"})))
        else:
            steps.append(("finnhub", lambda: P.finnhub_news(category)))

            async def rss_all():
                rs = await asyncio.gather(*[P.rss(n, u) for n, u in settings.rss_feeds.items()], return_exceptions=True)
                items = [i for r in rs if isinstance(r, list) for i in r]
                if category in _KW:
                    items = [i for i in items if any(k in (i["headline"] + i["summary"]).lower() for k in _KW[category])]
                if not items:
                    errs = [r for r in rs if isinstance(r, ProviderError)]
                    raise errs[0] if errs else ProviderError("rss", "not_found")  # report the real cause
                return items
            steps.append(("rss", rss_all))
        items, name = await first_success(attempts, steps)
        return {"items": items, "source": "Finnhub" if name == "finnhub" else "RSS (Yahoo Finance / CNBC / MarketWatch)"}

    try:
        res = await cache.get_or_fetch(f"n:{category}:{sym}", 300, 6 * 3600, fetch_live)
        items = res.value["items"]
        source = res.value["source"]
        status = CACHED if res.state == "stale" else LIVE
        reason = (f"Providers failing now ({res.error}); headlines fetched {humanize_age(time.time() - res.fetched_at)} ago"
                  if status == CACHED else None)
        as_of = res.fetched_at
    except AllFailed as e:
        items = sim.sim_news(category, sym, limit=limit)
        source, status, as_of = "SIMULATED", SIMULATED, None
        reason = f"SIMULATED DATA – NOT LIVE. {_reason('; '.join(e.attempts))}"
    if q:
        ql = q.lower()
        items = [i for i in items if ql in i["headline"].lower() or ql in i["summary"].lower()]
    seen, out = set(), []
    for i in sorted(items, key=lambda x: x["ts"], reverse=True):
        k = i["headline"].lower()[:80]
        if k in seen:
            continue
        seen.add(k)
        out.append({**i, "ts_iso": iso(i["ts"])})
    return envelope(out[:limit], status, source, as_of, reason)


# ------------------------------------------------------------------ macro
async def get_macro() -> dict:
    async def one(sid, label, unit):
        try:
            res = await cache.get_or_fetch(f"m:{sid}", 6 * 3600, 7 * 86400, lambda: _wrap(lambda: P.fred_latest(sid))())
            v = res.value
            return {"id": sid, "label": label, "unit": unit, "value": v["value"], "prior": v["prior"], "date": v["date"],
                    "status": CACHED if res.state == "stale" else LIVE, "source": "FRED", "reason": None}
        except AllFailed as e:
            return {"id": sid, "status": UNAVAILABLE, "err": "; ".join(e.attempts)}

    rows = await asyncio.gather(*[one(s, l, u) for s, l, u, *_ in sim.MACRO])
    fallback = {r["id"]: r for r in sim.sim_macro()}
    out = []
    for r in rows:
        if r["status"] == UNAVAILABLE:
            f = fallback[r["id"]]
            out.append({**f, "status": SIMULATED, "source": "Simulation engine",
                        "reason": f"SIMULATED DATA – NOT LIVE. {_reason(r['err'])}"})
        else:
            out.append(r)
    sts = [r["status"] for r in out]
    return envelope(out, aggregate(sts), "FRED" if LIVE in sts or CACHED in sts else "Simulation engine", None,
                    next((r["reason"] for r in out if r.get("reason")), None))


# ------------------------------------------------------------------ search
async def search(q: str) -> dict:
    local = cat.search_local(q)
    remote, reason = [], None
    if settings.finnhub_key and len(q) >= 2:
        try:
            res = await cache.get_or_fetch(f"s:{q.lower()}", 600, 3600, _wrap(lambda: P.finnhub_search(q)))
            remote = [r for r in res.value if cat.valid_symbol(r["symbol"]) and "." not in r["symbol"]][:10]
        except Exception as e:
            reason = "Finnhub search unavailable; showing built-in catalog only"
    seen, out = set(), []
    for r in local + remote:
        if r["symbol"] not in seen:
            seen.add(r["symbol"])
            out.append(r)
    return envelope(out[:15], "LOCAL" if not remote else LIVE, "Finnhub + built-in catalog" if remote else "Built-in catalog",
                    None, reason)
