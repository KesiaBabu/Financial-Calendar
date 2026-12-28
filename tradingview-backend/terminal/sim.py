"""Deterministic SIMULATED market data.

Used only when live providers fail. Everything produced here is tagged SIMULATED by the callers.
Values are anchored to the catalog's approximate reference levels - they are NOT market prices.
"""
from __future__ import annotations

import hashlib
import math
import random
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional

from .catalog import Instrument, session_bounds_utc

EPOCH = date(2016, 1, 1)
RANGE_SPEC = {  # key: (calendar days back or None, interval seconds, intraday?)
    "1D": (1, 300, True), "5D": (5, 900, True), "1M": (30, 86400, False), "3M": (91, 86400, False),
    "6M": (182, 86400, False), "YTD": (None, 86400, False), "1Y": (365, 86400, False),
    "5Y": (1826, 7 * 86400, False), "MAX": (3650, 30 * 86400, False),
}


def _rnd(*parts) -> random.Random:
    h = hashlib.sha1("|".join(map(str, parts)).encode()).digest()
    return random.Random(int.from_bytes(h[:8], "big"))


def _g(*parts) -> float:
    return _rnd(*parts).gauss(0, 1)


def _is_24h(inst: Instrument) -> bool:
    return inst.cls == "crypto"


def _trades_weekends(inst: Instrument) -> bool:
    return inst.cls == "crypto"


def _trading_day(inst: Instrument, d: date) -> bool:
    return _trades_weekends(inst) or d.weekday() < 5


@lru_cache(maxsize=256)
def _cum(symbol: str, vol: float, trades_weekends: bool, upto: int) -> tuple:
    """Cumulative log-return by day ordinal since EPOCH (deterministic random walk)."""
    out, c = [], 0.0
    for i in range(upto + 2):
        d = EPOCH + timedelta(days=i)
        if trades_weekends or d.weekday() < 5:
            c += vol / 100 * _g(symbol, "d", i)
        out.append(c)
    return tuple(out)


def _level(inst: Instrument, d: date, today: date) -> float:
    """Close level for day d, normalised so that `today` ≈ base reference price."""
    base = inst.base or 100.0
    vol = inst.vol if inst.cls != "index" or inst.symbol != "^VIX" else 5
    cum = _cum(inst.symbol, vol, _trades_weekends(inst), (today - EPOCH).days)
    i = max(0, min((d - EPOCH).days, len(cum) - 1))
    lvl = base * math.exp(cum[i] - cum[(today - EPOCH).days])
    if inst.symbol == "USDAED=X":
        return 3.6725 + 0.0001 * _g(inst.symbol, "aed", i)
    return lvl


def _session(inst: Instrument, d: date) -> tuple[datetime, datetime]:
    ref = datetime(d.year, d.month, d.day, 12, tzinfo=timezone.utc)
    if inst.cls in ("equity", "etf", "index"):
        b = session_bounds_utc(inst.region, ref)
        if b:
            return b
    start = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    return start, start + timedelta(days=1)


def _prev_trading_day(inst: Instrument, d: date) -> date:
    d -= timedelta(days=1)
    while not _trading_day(inst, d):
        d -= timedelta(days=1)
    return d


def _vol_scale(inst):
    return {"equity": 2e7, "etf": 4e7, "index": 3e8, "forex": 0, "crypto": 1e9, "commodity": 3e5}.get(inst.cls, 1e6)


def _day_bars(inst: Instrument, d: date, today: date, now: datetime, step: int) -> list[dict]:
    """Intraday bars for trading day d (truncated at `now`)."""
    if not _trading_day(inst, d):
        return []
    o_t, c_t = _session(inst, d)
    prev = _level(inst, _prev_trading_day(inst, d), today)
    close = _level(inst, d, today)
    n = max(1, int((c_t - o_t).total_seconds() // step))
    sig = inst.vol / 100 / math.sqrt(max(n, 1)) * 0.9
    w, ws = 0.0, []
    for j in range(n):
        w += _g(inst.symbol, "i", d.isoformat(), j)
        ws.append(w)
    wn = ws[-1]
    bars, last = [], prev
    for j in range(n):
        t = o_t + timedelta(seconds=j * step)
        if t > now:
            break
        frac = (j + 1) / n
        bridge = sig * (ws[j] - frac * wn)
        c = (prev + (close - prev) * frac) * math.exp(bridge)
        o = last
        rr = abs(_g(inst.symbol, "r", d.isoformat(), j)) * sig * 0.6
        bars.append({"t": int(t.timestamp()), "o": o, "h": max(o, c) * (1 + rr), "l": min(o, c) * (1 - rr), "c": c,
                     "v": int(_vol_scale(inst) / n * (0.4 + _rnd(inst.symbol, "v", d.isoformat(), j).random()))})
        last = c
    return bars


def _recent_intraday(inst: Instrument, now: datetime, step: int, days: int) -> list[dict]:
    today = now.date()
    ds = []
    d = today
    while len(ds) < days:
        if _trading_day(inst, d) and (_session(inst, d)[0] <= now or d < today):
            ds.append(d)
        d -= timedelta(days=1)
        if (today - d).days > 14:
            break
    bars = []
    for d in sorted(ds):
        bars += _day_bars(inst, d, today, now, step)
    return bars


def sim_history(inst: Instrument, rng: str, now: Optional[datetime] = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    days_back, step, intraday = RANGE_SPEC.get(rng, RANGE_SPEC["1M"])
    today = now.date()
    if intraday:
        if rng == "1D":
            if _is_24h(inst):
                bars = _recent_intraday(inst, now, step, 2)
                cutoff = int((now - timedelta(hours=24)).timestamp())
                return [b for b in bars if b["t"] >= cutoff]
            bars = _recent_intraday(inst, now, step, 1)
            return bars
        return _recent_intraday(inst, now, step, 5)
    start = date(today.year, 1, 1) if rng == "YTD" else today - timedelta(days=days_back)
    stride = max(1, step // 86400)
    bars, d, k = [], start, 0
    while d <= today:
        if _trading_day(inst, d):
            if k % stride == 0 or stride == 1:
                c = _level(inst, d, today)
                o = _level(inst, _prev_trading_day(inst, d), today)
                rr = abs(_g(inst.symbol, "hr", d.isoformat())) * inst.vol / 100 * 0.5 * math.sqrt(stride)
                bars.append({"t": int(datetime(d.year, d.month, d.day, 21, tzinfo=timezone.utc).timestamp()), "o": o,
                             "h": max(o, c) * (1 + rr), "l": min(o, c) * (1 - rr), "c": c,
                             "v": int(_vol_scale(inst) * stride * (0.5 + _rnd(inst.symbol, "dv", d.isoformat()).random()))})
            k += 1
        d += timedelta(days=1)
    return bars


def sim_quote(inst: Instrument, now: Optional[datetime] = None) -> dict:
    now = now or datetime.now(timezone.utc)
    bars = sim_history(inst, "1D", now)
    today = now.date()
    if not bars:  # market not yet opened today: use last session
        last_day = today
        while not _trading_day(inst, last_day):
            last_day -= timedelta(days=1)
        bars = _day_bars(inst, last_day, today, now + timedelta(days=1), 300)
    price = bars[-1]["c"]
    if _is_24h(inst):
        prev = bars[0]["o"]
    else:
        prev = _level(inst, _prev_trading_day(inst, datetime.fromtimestamp(bars[-1]["t"], timezone.utc).date()), today)
    ws = list(_level(inst, today - timedelta(days=i), today) for i in range(0, 365, 3))
    chg = price - prev
    dec = 4 if inst.cls == "forex" and (inst.base or 1) < 20 else 2
    return {
        "price": round(price, 6), "change": round(chg, 6), "change_pct": chg / prev * 100 if prev else 0.0,
        "open": bars[0]["o"], "high": max(b["h"] for b in bars), "low": min(b["l"] for b in bars), "prev_close": prev,
        "volume": sum(b["v"] for b in bars) or None, "as_of": None, "name": inst.name, "currency": inst.currency or None,
        "w52_high": max(ws + [price]), "w52_low": min(ws + [price]), "spark": [b["c"] for b in bars][-60:],
        "market_cap": (inst.mcap_b or 0) * 1e9 or None, "source": "Simulation engine", "realtime": False, "_dec": dec,
    }


# ------------------------------------------------------------------ fundamentals / news / macro
def sim_fundamentals(inst: Instrument) -> dict:
    r = _rnd(inst.symbol, "fund")
    mc = (inst.mcap_b or 50) * 1e9
    pe = inst.pe if inst.pe else None
    base = inst.base or 100
    return {
        "profile": {"name": inst.name, "ticker": inst.symbol, "exchange": inst.region, "industry": inst.sector or "—",
                    "country": "US", "currency": inst.currency or "USD", "ipo": None, "logo": None, "website": None,
                    "market_cap": mc, "shares_outstanding": mc / base},
        "metrics": {"pe": pe, "eps": round(base / pe, 2) if pe else None, "beta": round(0.7 + r.random() * 1.1, 2),
                    "dividend_yield": inst.dy, "w52_high": base * 1.18, "w52_low": base * 0.74,
                    "avg_volume_10d": 2e7 * (0.5 + r.random()), "ps": round(2 + r.random() * 9, 2),
                    "pb": round(1.5 + r.random() * 12, 2), "roe": round(8 + r.random() * 35, 1),
                    "net_margin": round(5 + r.random() * 28, 1), "gross_margin": round(25 + r.random() * 50, 1),
                    "revenue_growth": round(-2 + r.random() * 25, 1), "current_ratio": round(0.8 + r.random() * 1.6, 2),
                    "debt_to_equity": round(0.1 + r.random() * 1.8, 2)},
        "recommendations": [{"period": f"2026-{m:02d}-01", "strong_buy": 8 + r.randint(0, 8), "buy": 14 + r.randint(0, 8),
                             "hold": 7 + r.randint(0, 6), "sell": r.randint(0, 3), "strong_sell": r.randint(0, 2)}
                            for m in (12, 11, 10, 9)],
        "earnings": [{"period": p, "quarter": q, "year": y, "estimate": round(est, 2),
                      "actual": round(est * (1 + (r.random() - 0.3) * 0.12), 2), "surprise_pct": None}
                     for (p, q, y), est in zip((("2026-09-30", 3, 2026), ("2026-06-30", 2, 2026), ("2026-03-31", 1, 2026),
                                                ("2025-12-31", 4, 2025)),
                                               [(base / (pe or 20)) / 4 * (1 + 0.03 * i) for i in (3, 2, 1, 0)])],
    }


_NEWS = [
    "{c} shares move as investors weigh latest guidance", "Analysts raise price target on {c} ahead of earnings",
    "{c} announces share repurchase programme", "Why {c} is drawing attention from institutional investors",
    "{c} outlines AI spending plans for the coming year", "Options activity spikes in {c} ahead of data releases",
    "{c} faces regulatory scrutiny, sources say", "{c} expands partnership in cloud and data-centre services",
]
_MACRO_NEWS = [
    "Treasury yields edge lower as traders await inflation data", "Dollar steadies against major peers in quiet trade",
    "Oil prices drift as market weighs supply outlook", "Global equities mixed as central bank speakers take the stage",
    "Gold holds near highs on safe-haven demand", "Bitcoin consolidates as ETF flows slow",
    "Asian shares track Wall Street cues; Nikkei and Hang Seng diverge", "European stocks open flat; banks lead",
    "Fed officials signal data-dependent path for rates", "China data in focus for commodity demand outlook",
]


def sim_news(category: str, symbol: Optional[str], now: Optional[datetime] = None, limit: int = 20) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    r = _rnd("news", category, symbol or "", now.strftime("%Y%m%d%H"))
    out = []
    if symbol:
        name = symbol
        for i in range(min(limit, 8)):
            out.append((_NEWS[i % len(_NEWS)].format(c=name), f"Simulated item {i + 1}"))
    else:
        pool = list(_MACRO_NEWS)
        r.shuffle(pool)
        out = [(h, "Simulated item") for h in pool[:limit]]
    return [{"id": f"sim-{i}", "headline": h, "summary": "Placeholder text generated because live news is unavailable.",
             "url": None, "source": "SIMULATED", "image": None, "ts": now.timestamp() - (i * 1800 + r.randint(0, 900)),
             "related": symbol or "", "category": category} for i, (h, _) in enumerate(out)]


MACRO = [  # id, label, unit, level, step
    ("CPIAUCSL", "CPI (index, 1982-84=100)", "idx", 322.0, 0.35), ("UNRATE", "Unemployment rate", "%", 4.3, 0.1),
    ("FEDFUNDS", "Fed funds effective rate", "%", 4.1, 0.1), ("DGS10", "10-year Treasury yield", "%", 4.2, 0.06),
    ("T10Y2Y", "10y–2y Treasury spread", "%", 0.55, 0.05), ("PAYEMS", "Nonfarm payrolls", "k", 159500, 90),
    ("GDPC1", "Real GDP (bn, chained 2017$)", "bn", 23700, 80),
]


def sim_macro() -> list[dict]:
    out = []
    for sid, label, unit, lvl, step in MACRO:
        v = lvl + _g("macro", sid) * step
        out.append({"id": sid, "label": label, "unit": unit, "value": round(v, 2), "prior": round(v - _g("macro2", sid) * step, 2),
                    "date": None})
    return out
