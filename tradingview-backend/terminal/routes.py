from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query

from . import catalog as cat
from . import events as ev
from . import services as svc
from .config import settings
from .core import BUDGETS, HEALTH, cache, iso
from .db import state as db_state

api = APIRouter(prefix="/api")
legacy = APIRouter()

RangeKey = Literal["1D", "5D", "1M", "3M", "6M", "YTD", "1Y", "5Y", "MAX"]


def _symbols(raw: str, max_n: int = 40) -> list[str]:
    syms = [cat.normalize(s) for s in raw.split(",") if s.strip()]
    if not syms:
        raise HTTPException(422, "symbols is required")
    if len(syms) > max_n:
        raise HTTPException(422, f"at most {max_n} symbols per request")
    bad = [s for s in syms if not cat.valid_symbol(s)]
    if bad:
        raise HTTPException(422, "invalid symbol format")
    return syms


def _date(s: str, name: str) -> date:
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(400, f"Invalid {name}. Use YYYY-MM-DD.")


# ------------------------------------------------------------------ system
@api.get("/health")
async def health():
    providers = {}
    for key, h in HEALTH.items():
        prov, ep = key.split(":", 1)
        p = providers.setdefault(prov, {"endpoints": {}})
        p["endpoints"][ep] = {"successes": h.successes, "failures": h.failures, "last_success": iso(h.last_success),
                              "last_error": h.last_error, "last_error_at": iso(h.last_error_at),
                              "paused_until": iso(h.open_until) if h.open_until > time.time() else None}
    meta = {"finnhub": ("Finnhub", True, bool(settings.finnhub_key), "Quotes (US stocks), profile, fundamentals, earnings calendar, news, search"),
            "yahoo": ("Yahoo Finance (unofficial)", False, True, "Indices, FX, futures, charts/history, quote fallback"),
            "coingecko": ("CoinGecko", False, True, "Crypto prices, 7d sparklines, OHLC"),
            "frankfurter": ("Frankfurter / ECB", False, True, "FX daily reference rates (fallback)"),
            "faireconomy": ("Economic calendar feed", False, True, "Economic events: this & next week"),
            "rss": ("RSS (Yahoo / CNBC / MarketWatch)", False, True, "News fallback"),
            "fred": ("FRED", True, bool(settings.fred_key), "Macro indicators (optional key)")}
    out = []
    for k, (name, needs_key, configured, used_for) in meta.items():
        b = BUDGETS.get(k)
        out.append({"id": k, "name": name, "needs_key": needs_key, "key_configured": configured if needs_key else None,
                    "used_for": used_for, "budget_per_min": b.per_minute if b else None, "used_last_min": b.used() if b else 0,
                    **providers.get(k, {"endpoints": {}})})
    return {"status": "ok", "version": settings.VERSION, "server_time": iso(time.time()),
            "database": {"backend": db_state.backend, "note": db_state.reason},
            "cache": cache.stats(), "providers": out}


@api.get("/catalog")
async def catalog():
    items = {i["symbol"]: {"name": i["name"], "cls": i["cls"], "region": i["region"]} for i in cat._CAT["items"]}
    return {"groups": cat.GROUPS, "items": items}


@api.get("/market-status")
async def market_status():
    return {"as_of": iso(time.time()), "basis": "Exchange schedules (public holidays not modelled)",
            "markets": cat.all_market_states()}


# ------------------------------------------------------------------ market data
@api.get("/quotes")
async def quotes(symbols: str = Query(..., max_length=800)):
    return svc.quotes_envelope(await svc.get_quotes(_symbols(symbols)))


@api.get("/markets/{group}")
async def markets(group: Literal["indices", "forex", "crypto", "commodities", "stocks", "etfs", "ticker"]):
    return svc.quotes_envelope(await svc.get_quotes(cat.GROUPS[group]))


@api.get("/history")
async def history(symbol: str = Query(..., max_length=15), range: RangeKey = "1M"):
    symbol = cat.normalize(symbol)
    if not cat.valid_symbol(symbol):
        raise HTTPException(422, "invalid symbol format")
    return await svc.get_history(symbol, range)


@api.get("/movers")
async def movers(limit: int = Query(8, ge=3, le=12)):
    return await svc.get_movers(limit)


@api.get("/fundamentals/{symbol}")
async def fundamentals(symbol: str):
    symbol = cat.normalize(symbol)
    if not cat.valid_symbol(symbol):
        raise HTTPException(422, "invalid symbol format")
    return await svc.get_fundamentals(symbol)


@api.get("/news")
async def news(category: Literal["general", "forex", "crypto", "merger"] = "general",
               symbol: Optional[str] = Query(None, max_length=15), q: Optional[str] = Query(None, max_length=60),
               limit: int = Query(30, ge=1, le=60)):
    if symbol and not cat.valid_symbol(symbol):
        raise HTTPException(422, "invalid symbol format")
    return await svc.get_news(category, symbol, q, limit)


@api.get("/macro")
async def macro():
    return await svc.get_macro()


@api.get("/search")
async def search(q: str = Query(..., min_length=1, max_length=40)):
    return await svc.search(q)


# ------------------------------------------------------------------ calendar (new API)
@api.get("/events")
async def events(start: str, end: str, categories: Optional[str] = None, tz: str = "UTC",
                 impact: Optional[str] = None, currency: Optional[str] = None):
    s, e = _date(start, "start"), _date(end, "end")
    if e < s or (e - s).days > 31:
        raise HTTPException(400, "range must be 0-31 days")
    cats = [c for c in (categories or "").split(",") if c] or None
    if cats and any(c not in ev.CATS for c in cats):
        raise HTTPException(422, "unknown category")
    res = await ev.get_events(s, e, cats, tz)
    rows = res["rows"]
    if impact:
        want = {x.lower() for x in impact.split(",")}
        rows = [r for r in rows if r["category"] != "Economic" or (r["impact"] or "").lower() in want]
    if currency:
        want = {x.upper() for x in currency.split(",")}
        rows = [r for r in rows if r["category"] != "Economic" or (r["currency"] or "").upper() in want]
    return {"rows": rows, "meta": res["meta"], "tz": res["tz"], "fetched_at": iso(time.time())}


# ------------------------------------------------------------------ legacy endpoints (contract preserved, additive fields only)
COLS = {
    "Economic": (["Time", "Country", "Event", "Impact", "Actual", "Forecast", "Prior"],
                 lambda r: {"time": r["time"], "flag": r["flag"], "country": r["country"], "event": r["event"],
                            "impact": r["impact"], "actual": r["actual"], "forecast": r["forecast"], "prior": r["prior"]}),
    "Earnings": (["Time", "Symbol", "Company", "Estimate EPS", "Actual EPS", "Surprise", "Market Cap"],
                 lambda r: {"time": r["time"], "symbol": r["symbol"], "company": r["event"], "estimate_eps": r["estimate_eps"],
                            "actual_eps": r["actual_eps"], "surprise": r["surprise"], "market_cap": r["market_cap"]}),
    "Dividends": (["Time", "Company", "Amount", "Yield"],
                  lambda r: {"time": r["time"], "company": r["event"], "dividend_amount": r["dividend_amount"],
                             "dividend_yield": r["dividend_yield"], "symbol": r["symbol"]}),
    "Revenue": (["Time", "Company", "Estimate Revenue", "Actual Revenue"],
                lambda r: {"time": r["time"], "company": r["event"], "revenue_estimate": r["revenue_estimate"],
                           "revenue_actual": r["revenue_actual"], "symbol": r["symbol"]}),
}
_FLAT = ("day", "time", "country", "flag", "event", "category", "actual", "forecast", "prior", "symbol", "estimate_eps",
         "actual_eps", "surprise", "market_cap", "dividend_amount", "dividend_yield", "revenue_estimate", "revenue_actual")


@legacy.get("/events")
async def get_events(day: Optional[str] = Query(None), category: Optional[str] = Query(None), tz: str = "UTC",
                     impact: Optional[str] = None, currency: Optional[str] = None):
    if category and category not in ev.CATS:
        raise HTTPException(422, "unknown category")
    d = _date(day, "date") if day else date.today()
    res = await ev.get_events(d, d, [category] if category else None, tz)
    rows = res["rows"]
    if impact:
        want = {x.lower() for x in impact.split(",")}
        rows = [r for r in rows if r["category"] != "Economic" or (r["impact"] or "").lower() in want]
    if currency:
        want = {x.upper() for x in currency.split(",")}
        rows = [r for r in rows if r["category"] != "Economic" or (r["currency"] or "").upper() in want]
    if category:
        columns, shape = COLS[category]
        data = [{**shape(r), "status": r["status"], "source": r["source"], "as_of": r["as_of"], "reason": r["reason"]} for r in rows]
    else:
        data = [{**{k: r[k] for k in _FLAT}, "status": r["status"], "source": r["source"], "reason": r["reason"]} for r in rows]
        columns = list(data[0].keys()) if data else []
    return {"columns": columns, "data": data, "meta": res["meta"], "tz": res["tz"]}


async def _week(start_date: date, tz: str):
    end_date = start_date + timedelta(days=6)
    res = await ev.get_events(start_date, end_date, None, tz)
    days = []
    for i in range(7):
        d = start_date + timedelta(days=i)
        iso_d = d.isoformat()
        counts = {}
        for r in res["rows"]:
            if r["day"] == iso_d:
                counts[r["category"]] = counts.get(r["category"], 0) + 1
        days.append({"iso": iso_d, "label": d.strftime("%a %d"), "counts": counts,
                     "status": {c: m["day_status"].get(iso_d) for c, m in res["meta"].items()}})
    return days, res["meta"], end_date


@legacy.get("/week-summary")
async def get_week_summary(start: str = Query(...), end: str = Query(...), tz: str = "UTC"):
    s, e = _date(start, "start"), _date(end, "end")
    if e < s or (e - s).days > 31:
        raise HTTPException(400, "range must be 0-31 days")
    res = await ev.get_events(s, e, None, tz)
    summary = {(s + timedelta(days=i)).isoformat(): {} for i in range((e - s).days + 1)}
    for r in res["rows"]:
        if r["day"] in summary:
            summary[r["day"]][r["category"]] = summary[r["day"]].get(r["category"], 0) + 1
    return summary


@legacy.get("/summary")
async def get_summary(week_start: Optional[str] = Query(None), tz: str = "UTC"):
    if week_start:
        start_date = _date(week_start, "week_start")
    else:
        today = date.today()
        start_date = today - timedelta(days=today.weekday())
    days, meta, end_date = await _week(start_date, tz)
    return {"week_start": start_date.isoformat(), "week_end": end_date.isoformat(), "days": days, "meta": meta}
