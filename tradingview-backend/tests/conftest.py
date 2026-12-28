"""Test harness: real FastAPI app + real services; only the network is replaced by a mock upstream."""
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.pop("DATABASE_URL", None)
os.environ["API_RATE_LIMIT_PER_MIN"] = "100000"

from fastapi.testclient import TestClient  # noqa: E402

import terminal.core as core  # noqa: E402
from terminal.config import settings  # noqa: E402

KEY = "SECRET-KEY-DO-NOT-LEAK-123"


class Upstream:
    """Programmable fake of all upstream providers. `fail` = set of provider names that return 500."""

    def __init__(self):
        self.fail, self.calls, self.now = set(), [], time.time()
        self.finnhub_age = 5  # seconds since last trade
        self.econ_next = True
        self.rss_body = None

    def provider(self, url: str) -> str:
        for name, frag in (("finnhub", "finnhub.io"), ("yahoo", "query1.finance.yahoo"), ("coingecko", "coingecko"),
                           ("frankfurter", "frankfurter"), ("faireconomy", "faireconomy"), ("fred", "stlouisfed"),
                           ("rss", "rss"), ("rss", "cnbc"), ("rss", "dowjones"), ("rss", "feeds.finance.yahoo")):
            if frag in url:
                return name
        return "other"

    def handler(self, req: httpx.Request) -> httpx.Response:
        url, path = str(req.url), req.url.path
        prov = self.provider(url)
        self.calls.append((prov, path, dict(req.url.params), dict(req.headers)))
        if prov in self.fail:
            return httpx.Response(500, json={"error": "boom"})
        p = dict(req.url.params)
        if prov == "finnhub":
            if req.headers.get("x-finnhub-token") != KEY:
                return httpx.Response(401, json={"error": "Invalid API key"})
            if path.endswith("/quote"):
                if p["symbol"] == "NOPE":
                    return httpx.Response(200, json={"c": 0, "d": None, "dp": None, "h": 0, "l": 0, "o": 0, "pc": 0, "t": 0})
                return httpx.Response(200, json={"c": 261.74, "d": 2.1, "dp": 0.81, "h": 263.3, "l": 259.8, "o": 260.5,
                                                 "pc": 259.64, "t": int(self.now - self.finnhub_age)})
            if path.endswith("/stock/profile2"):
                return httpx.Response(200, json={"country": "US", "currency": "USD", "exchange": "NASDAQ NMS - GLOBAL MARKET",
                                                 "finnhubIndustry": "Technology", "ipo": "1980-12-12", "logo": "https://static.finnhub.io/logo/x.png",
                                                 "marketCapitalization": 3900000, "name": "Apple Inc", "shareOutstanding": 14800,
                                                 "ticker": "AAPL", "weburl": "https://www.apple.com/"})
            if path.endswith("/stock/metric"):
                return httpx.Response(200, json={"metric": {"peTTM": 36.1, "epsTTM": 7.26, "beta": 1.2, "52WeekHigh": 288.6,
                                                            "52WeekLow": 169.2, "dividendYieldIndicatedAnnual": 0.4,
                                                            "10DayAverageTradingVolume": 48.2}, "series": {}})
            if path.endswith("/stock/recommendation"):
                return httpx.Response(200, json=[{"buy": 22, "hold": 15, "period": "2026-12-01", "sell": 2, "strongBuy": 12,
                                                  "strongSell": 0, "symbol": "AAPL"}])
            if path.endswith("/stock/earnings"):
                return httpx.Response(200, json=[{"actual": 1.85, "estimate": 1.78, "period": "2026-09-30", "quarter": 3,
                                                  "surprise": 0.07, "surprisePercent": 3.9, "symbol": "AAPL", "year": 2026}])
            if path.endswith("/calendar/earnings"):
                d0 = p["from"]
                return httpx.Response(200, json={"earningsCalendar": [
                    {"date": d0, "epsActual": 1.9, "epsEstimate": 1.8, "hour": "amc", "quarter": 4, "revenueActual": 94_000_000_000,
                     "revenueEstimate": 92_500_000_000, "symbol": "AAPL", "year": 2026},
                    {"date": d0, "epsActual": None, "epsEstimate": 0.5, "hour": "bmo", "quarter": 4, "revenueActual": None,
                     "revenueEstimate": None, "symbol": "ZZTOP", "year": 2026}]})
            if path.endswith("/news") or path.endswith("/company-news"):
                return httpx.Response(200, json=[{"category": "general", "datetime": int(self.now - 600), "headline": "Fed holds rates <b>steady</b>",
                                                  "id": 1, "image": "", "related": "", "source": "Reuters",
                                                  "summary": "Policy makers <script>alert(1)</script> signalled patience.", "url": "https://example.com/a"},
                                                 {"category": "general", "datetime": int(self.now - 60), "headline": "Bad link item", "id": 2,
                                                  "image": "", "related": "", "source": "X", "summary": "s", "url": "javascript:alert(1)"}])
            if path.endswith("/search"):
                return httpx.Response(200, json={"count": 1, "result": [{"description": "APPLE INC", "displaySymbol": "AAPL", "symbol": "AAPL", "type": "Common Stock"}]})
        if prov == "yahoo":
            sym = path.rsplit("/", 1)[-1]
            if sym == "NOPE":
                return httpx.Response(404, json={"chart": {"result": None, "error": {"code": "Not Found"}}})
            n, t0 = 20, int(self.now) - 20 * 300
            ts = [t0 + i * 300 for i in range(n)]
            cl = [100 + i * 0.1 for i in range(n)]
            cl[3] = None  # Yahoo emits nulls
            return httpx.Response(200, json={"chart": {"error": None, "result": [{
                "meta": {"currency": "USD", "symbol": sym, "fullExchangeName": "NasdaqGS", "longName": "Test Co",
                         "regularMarketTime": int(self.now - 30), "regularMarketPrice": 101.9, "chartPreviousClose": 100.0,
                         "regularMarketDayHigh": 102.5, "regularMarketDayLow": 99.4, "regularMarketVolume": 1234567,
                         "fiftyTwoWeekHigh": 120, "fiftyTwoWeekLow": 80},
                "timestamp": ts, "indicators": {"quote": [{"open": cl, "high": cl, "low": cl, "close": cl, "volume": [1000] * n}]}}]}})
        if prov == "coingecko":
            if path.endswith("/coins/markets"):
                return httpx.Response(200, json=[{"id": i, "current_price": 100.0 + k, "price_change_24h": 2.0, "price_change_percentage_24h": 2.04,
                                                  "high_24h": 105, "low_24h": 95, "total_volume": 1e9, "market_cap": 1e11,
                                                  "last_updated": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                                                  "sparkline_in_7d": {"price": [1, 2, 3]}}
                                                 for k, i in enumerate(p["ids"].split(","))])
            if path.endswith("/ohlc"):
                return httpx.Response(200, json=[[int(self.now * 1000) - 3600000 * i, 1, 2, 0.5, 1.5] for i in range(5)])
        if prov == "frankfurter":
            return httpx.Response(200, json={"base": "EUR", "rates": {"2026-12-10": {"USD": 1.16}, "2026-12-11": {"USD": 1.17}}})
        if prov == "faireconomy":
            if "nextweek" in path and not self.econ_next:
                return httpx.Response(404, text="not found")
            base = datetime.now(timezone.utc).replace(hour=12, minute=30, second=0, microsecond=0)
            if "nextweek" in path:
                base += timedelta(days=7)
            return httpx.Response(200, json=[
                {"title": "Core CPI m/m", "country": "USD", "date": base.astimezone(timezone(timedelta(hours=-5))).isoformat(),
                 "impact": "High", "forecast": "0.3%", "previous": "0.2%"},
                {"title": "Bank Holiday", "country": "GBP", "date": base.isoformat(), "impact": "Holiday", "forecast": "", "previous": ""}])
        if prov == "rss":
            if self.rss_body is not None:
                return httpx.Response(200, content=self.rss_body)
            return httpx.Response(200, content=("<rss><channel><item><title>RSS headline &amp; more</title><link>https://x.test/1</link>"
                                                "<pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate><description>&lt;p&gt;Body&lt;/p&gt;</description></item></channel></rss>").encode())
        if prov == "fred":
            return httpx.Response(200, json={"observations": [{"date": "2026-11-01", "value": "4.1"}, {"date": "2026-10-01", "value": "4.0"}]})
        return httpx.Response(404, json={})


@pytest.fixture()
def up():
    return Upstream()


@pytest.fixture()
def client(up, monkeypatch):
    import main

    monkeypatch.setattr(settings, "finnhub_key", KEY)
    monkeypatch.setattr(settings, "fred_key", "FRED-SECRET-456")
    core.HEALTH.clear()
    core.cache.data.clear()
    for b in core.BUDGETS.values():
        b.calls.clear()
    core._client = httpx.AsyncClient(transport=httpx.MockTransport(up.handler), headers={"User-Agent": "test"})
    from terminal.db import Event, SessionLocal, init_db, state

    init_db()
    db = SessionLocal()
    db.query(Event).filter(Event.source != "seed").delete()
    db.commit()
    db.close()
    with TestClient(main.app) as c:
        yield c
    core._client = None


def age_cache(seconds: float, prefix: str = ""):
    """Pretend cached entries were fetched `seconds` ago (so they are beyond TTL but within stale_max)."""
    for k, (ts, v) in list(core.cache.data.items()):
        if k.startswith(prefix):
            core.cache.data[k] = (ts - seconds, v)
    for h in core.HEALTH.values():
        h.open_until = 0
