"""Free-API adapters. Every function returns normalised dicts or raises ProviderError."""
from __future__ import annotations

import hashlib
import html
import re
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Optional
from urllib.parse import quote as urlq

from defusedxml import ElementTree as SafeET

from .config import settings
from .core import ProviderError, fetch

# ------------------------------------------------------------------ text hygiene
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def clean_text(s, limit: int = 400) -> str:
    if not s:
        return ""
    s = html.unescape(_TAG.sub(" ", str(s)))
    s = _WS.sub(" ", _CTRL.sub("", s)).strip()
    return s[:limit]


def safe_url(u) -> Optional[str]:
    u = (u or "").strip()
    return u if re.match(r"^https?://", u, re.I) and len(u) < 2048 else None


def _num(x) -> Optional[float]:
    try:
        if x is None or x == "":
            return None
        f = float(x)
        return f if f == f and abs(f) != float("inf") else None
    except (TypeError, ValueError):
        return None


# ================================================================== Finnhub (free plan)
def _fh_headers() -> dict:
    if not settings.finnhub_key:
        raise ProviderError("finnhub", "no_key")
    return {"X-Finnhub-Token": settings.finnhub_key}


async def finnhub_get(endpoint: str, params: dict):
    return await fetch("finnhub", endpoint, f"{settings.finnhub_url}/{endpoint}", params=params, headers=_fh_headers())


async def finnhub_quote(symbol: str) -> dict:
    d = await finnhub_get("quote", {"symbol": symbol})
    if not isinstance(d, dict) or _num(d.get("c")) is None:
        raise ProviderError("finnhub", "parse")
    if d.get("c") == 0 and not d.get("t"):
        raise ProviderError("finnhub", "not_found")
    price, prev = _num(d["c"]), _num(d.get("pc"))
    return {
        "price": price, "change": _num(d.get("d")), "change_pct": _num(d.get("dp")),
        "open": _num(d.get("o")), "high": _num(d.get("h")), "low": _num(d.get("l")),
        "prev_close": prev, "as_of": float(d.get("t") or 0) or None, "source": "Finnhub", "realtime": True,
    }


async def finnhub_profile(symbol: str) -> dict:
    d = await finnhub_get("stock/profile2", {"symbol": symbol})
    if not isinstance(d, dict) or not d:
        raise ProviderError("finnhub", "not_found")
    return {
        "name": clean_text(d.get("name"), 120), "ticker": d.get("ticker"), "exchange": clean_text(d.get("exchange"), 80),
        "industry": clean_text(d.get("finnhubIndustry"), 80), "country": clean_text(d.get("country"), 40),
        "currency": clean_text(d.get("currency"), 8), "ipo": d.get("ipo"), "logo": safe_url(d.get("logo")),
        "website": safe_url(d.get("weburl")),
        "market_cap": (_num(d.get("marketCapitalization")) or 0) * 1e6 or None,
        "shares_outstanding": (_num(d.get("shareOutstanding")) or 0) * 1e6 or None,
    }


async def finnhub_metrics(symbol: str) -> dict:
    d = await finnhub_get("stock/metric", {"symbol": symbol, "metric": "all"})
    m = (d or {}).get("metric") if isinstance(d, dict) else None
    if not m:
        raise ProviderError("finnhub", "not_found")
    g = lambda *keys: next((_num(m.get(k)) for k in keys if _num(m.get(k)) is not None), None)  # noqa: E731
    return {
        "pe": g("peTTM", "peBasicExclExtraTTM", "peNormalizedAnnual"), "eps": g("epsTTM", "epsBasicExclExtraItemsTTM"),
        "beta": g("beta"), "dividend_yield": g("dividendYieldIndicatedAnnual", "currentDividendYieldTTM"),
        "w52_high": g("52WeekHigh"), "w52_low": g("52WeekLow"),
        "avg_volume_10d": (g("10DayAverageTradingVolume") or 0) * 1e6 or None,
        "ps": g("psTTM"), "pb": g("pbQuarterly", "pbAnnual"), "roe": g("roeTTM"),
        "net_margin": g("netProfitMarginTTM"), "gross_margin": g("grossMarginTTM"),
        "revenue_growth": g("revenueGrowthTTMYoy"), "current_ratio": g("currentRatioQuarterly"),
        "debt_to_equity": g("totalDebt/totalEquityQuarterly"),
    }


async def finnhub_recommendations(symbol: str) -> list[dict]:
    d = await finnhub_get("stock/recommendation", {"symbol": symbol})
    if not isinstance(d, list):
        raise ProviderError("finnhub", "parse")
    return [
        {"period": r.get("period"), "strong_buy": r.get("strongBuy", 0), "buy": r.get("buy", 0),
         "hold": r.get("hold", 0), "sell": r.get("sell", 0), "strong_sell": r.get("strongSell", 0)}
        for r in d[:6]
    ]


async def finnhub_earnings_history(symbol: str) -> list[dict]:
    d = await finnhub_get("stock/earnings", {"symbol": symbol, "limit": 8})
    if not isinstance(d, list):
        raise ProviderError("finnhub", "parse")
    return [
        {"period": r.get("period"), "quarter": r.get("quarter"), "year": r.get("year"), "actual": _num(r.get("actual")),
         "estimate": _num(r.get("estimate")), "surprise_pct": _num(r.get("surprisePercent"))}
        for r in d
    ]


async def finnhub_earnings_calendar(start: date, end: date) -> list[dict]:
    d = await finnhub_get("calendar/earnings", {"from": start.isoformat(), "to": end.isoformat()})
    rows = (d or {}).get("earningsCalendar") if isinstance(d, dict) else None
    if rows is None:
        raise ProviderError("finnhub", "parse")
    out = []
    for r in rows:
        sym = clean_text(r.get("symbol"), 16)
        if not sym or not r.get("date"):
            continue
        out.append({
            "symbol": sym, "date": r["date"], "hour": r.get("hour") or "", "quarter": r.get("quarter"), "year": r.get("year"),
            "eps_est": _num(r.get("epsEstimate")), "eps_act": _num(r.get("epsActual")),
            "rev_est": _num(r.get("revenueEstimate")), "rev_act": _num(r.get("revenueActual")),
        })
    return out


def _fh_news_items(d, category: str) -> list[dict]:
    if not isinstance(d, list):
        raise ProviderError("finnhub", "parse")
    out = []
    for r in d:
        url, head = safe_url(r.get("url")), clean_text(r.get("headline"), 300)
        if not head or not r.get("datetime"):
            continue
        out.append({
            "id": f"fh-{r.get('id')}", "headline": head, "summary": clean_text(r.get("summary"), 400), "url": url,
            "source": clean_text(r.get("source"), 60) or "Finnhub", "image": safe_url(r.get("image")),
            "ts": float(r["datetime"]), "related": clean_text(r.get("related"), 60), "category": category,
        })
    return out


async def finnhub_news(category: str) -> list[dict]:
    return _fh_news_items(await finnhub_get("news", {"category": category}), category)


async def finnhub_company_news(symbol: str, start: date, end: date) -> list[dict]:
    d = await finnhub_get("company-news", {"symbol": symbol, "from": start.isoformat(), "to": end.isoformat()})
    return _fh_news_items(d, "company")


async def finnhub_search(q: str) -> list[dict]:
    d = await finnhub_get("search", {"q": q})
    res = (d or {}).get("result") if isinstance(d, dict) else None
    if res is None:
        raise ProviderError("finnhub", "parse")
    return [
        {"symbol": clean_text(r.get("symbol"), 20), "name": clean_text(r.get("description"), 80),
         "type": clean_text(r.get("type"), 30), "source": "Finnhub"}
        for r in res[:15] if r.get("symbol")
    ]


# ================================================================== Yahoo Finance (unofficial public endpoint, no key)
async def yahoo_chart(symbol: str, rng: str, interval: str) -> dict:
    d = await fetch(
        "yahoo", "chart", f"{settings.yahoo_url}/v8/finance/chart/{urlq(symbol, safe='')}",
        params={"range": rng, "interval": interval, "includePrePost": "false"},
    )
    chart = (d or {}).get("chart") if isinstance(d, dict) else None
    if not chart:
        raise ProviderError("yahoo", "parse")
    res = chart.get("result")
    if not res:
        raise ProviderError("yahoo", "not_found")
    r = res[0]
    meta = r.get("meta") or {}
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    ts = r.get("timestamp") or []
    candles = []
    for i, t in enumerate(ts):
        c = _num((q.get("close") or [None] * len(ts))[i])
        if c is None:
            continue
        o = _num((q.get("open") or [None] * len(ts))[i])
        h = _num((q.get("high") or [None] * len(ts))[i])
        lo = _num((q.get("low") or [None] * len(ts))[i])
        v = _num((q.get("volume") or [None] * len(ts))[i])
        candles.append({"t": int(t), "o": o if o is not None else c, "h": h if h is not None else c,
                        "l": lo if lo is not None else c, "c": c, "v": v or 0})
    return {"meta": meta, "candles": candles}


async def yahoo_quote(symbol: str) -> dict:
    ch = await yahoo_chart(symbol, "1d", "5m")
    m, cs = ch["meta"], ch["candles"]
    price = _num(m.get("regularMarketPrice")) or (cs[-1]["c"] if cs else None)
    if price is None:
        raise ProviderError("yahoo", "not_found")
    prev = _num(m.get("chartPreviousClose")) or _num(m.get("previousClose"))
    chg = price - prev if prev else None
    return {
        "price": price, "change": chg, "change_pct": (chg / prev * 100) if chg is not None and prev else None,
        "open": cs[0]["o"] if cs else None, "high": _num(m.get("regularMarketDayHigh")),
        "low": _num(m.get("regularMarketDayLow")), "prev_close": prev, "volume": _num(m.get("regularMarketVolume")),
        "as_of": _num(m.get("regularMarketTime")) or (cs[-1]["t"] if cs else None),
        "name": clean_text(m.get("longName") or m.get("shortName"), 100) or None,
        "currency": clean_text(m.get("currency"), 8) or None, "exchange": clean_text(m.get("fullExchangeName"), 40) or None,
        "w52_high": _num(m.get("fiftyTwoWeekHigh")), "w52_low": _num(m.get("fiftyTwoWeekLow")),
        "spark": [c["c"] for c in cs][-60:] or None, "source": "Yahoo Finance", "realtime": False,
    }


# ================================================================== CoinGecko (public API, optional free demo key)
def _cg_headers() -> dict:
    return {"x-cg-demo-api-key": settings.coingecko_key} if settings.coingecko_key else {}


async def coingecko_markets(ids: list[str]) -> dict[str, dict]:
    d = await fetch(
        "coingecko", "markets", f"{settings.coingecko_url}/coins/markets",
        params={"vs_currency": "usd", "ids": ",".join(ids), "sparkline": "true", "price_change_percentage": "24h",
                "per_page": 100},
        headers=_cg_headers(),
    )
    if not isinstance(d, list):
        raise ProviderError("coingecko", "parse")
    out = {}
    for r in d:
        price = _num(r.get("current_price"))
        if price is None:
            continue
        ts = None
        try:
            ts = datetime.fromisoformat(str(r.get("last_updated")).replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError):
            pass
        chg = _num(r.get("price_change_24h"))
        out[r.get("id")] = {
            "price": price, "change": chg, "change_pct": _num(r.get("price_change_percentage_24h")),
            "high": _num(r.get("high_24h")), "low": _num(r.get("low_24h")), "volume": _num(r.get("total_volume")),
            "market_cap": _num(r.get("market_cap")), "prev_close": price - chg if chg is not None else None,
            "as_of": ts, "spark": ((r.get("sparkline_in_7d") or {}).get("price") or [])[-48:] or None,
            "source": "CoinGecko", "realtime": True,
        }
    if not out:
        raise ProviderError("coingecko", "not_found")
    return out


async def coingecko_ohlc(coin_id: str, days: int) -> list[dict]:
    d = await fetch("coingecko", "ohlc", f"{settings.coingecko_url}/coins/{urlq(coin_id, safe='')}/ohlc",
                    params={"vs_currency": "usd", "days": days}, headers=_cg_headers())
    if not isinstance(d, list) or not d:
        raise ProviderError("coingecko", "parse")
    return [{"t": int(r[0] / 1000), "o": r[1], "h": r[2], "l": r[3], "c": r[4], "v": 0} for r in d if len(r) >= 5]


# ================================================================== Frankfurter (ECB reference rates, no key)
async def frankfurter_series(base: str, quote_ccy: str, start: date, end: date) -> list[dict]:
    d = await fetch("frankfurter", "series", f"{settings.frankfurter_url}/{start.isoformat()}..{end.isoformat()}",
                    params={"base": base, "symbols": quote_ccy})
    rates = (d or {}).get("rates") if isinstance(d, dict) else None
    if not rates:
        raise ProviderError("frankfurter", "parse")
    out = []
    for day in sorted(rates):
        v = _num((rates[day] or {}).get(quote_ccy))
        if v is None:
            continue
        t = int(datetime.fromisoformat(day).replace(hour=15, tzinfo=timezone.utc).timestamp())  # ~16:00 CET fixing
        out.append({"t": t, "o": v, "h": v, "l": v, "c": v, "v": 0})
    if not out:
        raise ProviderError("frankfurter", "not_found")
    return out


# ================================================================== Economic calendar feed (Faire Economy weekly JSON)
async def economic_feed(week: str) -> list[dict]:
    d = await fetch("faireconomy", f"cal_{week}", f"{settings.faireconomy_url}/ff_calendar_{week}.json")
    if not isinstance(d, list):
        raise ProviderError("faireconomy", "parse")
    out = []
    for r in d:
        try:
            dt = datetime.fromisoformat(str(r["date"]).replace("Z", "+00:00"))
        except (KeyError, ValueError):
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        title = clean_text(r.get("title"), 160)
        if not title:
            continue
        out.append({
            "title": title, "currency": clean_text(r.get("country"), 8).upper() or "ALL",
            "dt": dt.astimezone(timezone.utc), "impact": clean_text(r.get("impact"), 12) or "Low",
            "forecast": clean_text(r.get("forecast"), 40) or None, "previous": clean_text(r.get("previous"), 40) or None,
            "actual": clean_text(r.get("actual"), 40) or None,
        })
    return out


# ================================================================== RSS (Yahoo Finance, CNBC, MarketWatch)
async def rss(name: str, url: str, params: Optional[dict] = None, limit: int = 25) -> list[dict]:
    raw = await fetch("rss", name, url, params=params, kind="bytes")
    try:
        root = SafeET.fromstring(raw)  # defusedxml: blocks XXE / entity expansion
    except Exception:
        raise ProviderError("rss", "parse")
    out = []
    for it in root.iter("item"):
        head = clean_text(it.findtext("title"), 300)
        link = safe_url(it.findtext("link"))
        if not head:
            continue
        try:
            ts = parsedate_to_datetime(it.findtext("pubDate") or "").timestamp()
        except (TypeError, ValueError):
            continue
        out.append({"id": f"rss-{name}-{int(hashlib.sha1((link or head).encode()).hexdigest()[:10], 16)}", "headline": head,
                    "summary": clean_text(it.findtext("description"), 400), "url": link,
                    "source": {"yahoo": "Yahoo Finance", "cnbc": "CNBC", "marketwatch": "MarketWatch"}.get(name, name),
                    "image": None, "ts": ts, "related": "", "category": "general"})
        if len(out) >= limit:
            break
    if not out:
        raise ProviderError("rss", "parse")
    return out


# ================================================================== FRED (optional free key)
async def fred_latest(series_id: str) -> dict:
    if not settings.fred_key:
        raise ProviderError("fred", "no_key")
    d = await fetch("fred", "observations", f"{settings.fred_url}/series/observations",
                    params={"series_id": series_id, "api_key": settings.fred_key, "file_type": "json",
                            "sort_order": "desc", "limit": 3})
    obs = [o for o in ((d or {}).get("observations") or []) if _num(o.get("value")) is not None]
    if not obs:
        raise ProviderError("fred", "not_found")
    return {"value": _num(obs[0]["value"]), "date": obs[0]["date"],
            "prior": _num(obs[1]["value"]) if len(obs) > 1 else None}
