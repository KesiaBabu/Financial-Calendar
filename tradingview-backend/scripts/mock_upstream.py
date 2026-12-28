"""Local stand-in for ALL upstream market-data providers (development / end-to-end testing only).

It answers in each provider's documented response format so the *real* backend code path can be exercised
without internet access or API keys. Point the backend at it with the *_BASE_URL variables (see README).

    python scripts/mock_upstream.py            # listens on :9100
    FINNHUB_API_KEY=demo FINNHUB_BASE_URL=http://127.0.0.1:9100/finnhub ... uvicorn main:app
"""
import sys, time, random
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi import FastAPI, Request, Response  # noqa: E402
from terminal import catalog as cat, sim  # noqa: E402

app = FastAPI()
YR = {"1d": "1D", "5d": "5D", "1mo": "1M", "3mo": "3M", "6mo": "6M", "ytd": "YTD", "1y": "1Y", "5y": "5Y", "max": "MAX"}
NOW = lambda: datetime.now(timezone.utc)  # noqa: E731


@app.get("/finnhub/quote")
def fh_quote(symbol: str):
    i = cat.resolve(symbol)
    if not i.in_catalog:
        return {"c": 0, "d": None, "dp": None, "h": 0, "l": 0, "o": 0, "pc": 0, "t": 0}
    q = sim.sim_quote(i)
    return {"c": q["price"], "d": q["change"], "dp": q["change_pct"], "h": q["high"], "l": q["low"], "o": q["open"], "pc": q["prev_close"], "t": int(time.time()) - 3}


@app.get("/finnhub/stock/profile2")
def fh_profile(symbol: str):
    i = cat.resolve(symbol)
    return {"country": "US", "currency": "USD", "exchange": "NASDAQ NMS - GLOBAL MARKET", "finnhubIndustry": i.sector or "Technology", "ipo": "1990-01-01",
            "marketCapitalization": (i.mcap_b or 100) * 1000, "name": i.name, "shareOutstanding": 1000, "ticker": symbol, "weburl": "https://example.com/"}


@app.get("/finnhub/stock/metric")
def fh_metric(symbol: str):
    f = sim.sim_fundamentals(cat.resolve(symbol))["metrics"]
    return {"metric": {"peTTM": f["pe"], "epsTTM": f["eps"], "beta": f["beta"], "52WeekHigh": f["w52_high"], "52WeekLow": f["w52_low"], "dividendYieldIndicatedAnnual": f["dividend_yield"],
                       "10DayAverageTradingVolume": 30.5, "psTTM": f["ps"], "pbQuarterly": f["pb"], "roeTTM": f["roe"], "netProfitMarginTTM": f["net_margin"],
                       "revenueGrowthTTMYoy": f["revenue_growth"], "totalDebt/totalEquityQuarterly": f["debt_to_equity"]}, "series": {}}


@app.get("/finnhub/stock/recommendation")
def fh_rec(symbol: str):
    return [{"buy": 21, "hold": 12, "period": "2026-12-01", "sell": 2, "strongBuy": 14, "strongSell": 1, "symbol": symbol}]


@app.get("/finnhub/stock/earnings")
def fh_earn(symbol: str, limit: int = 4):
    return [{"actual": 1.85 + i * .05, "estimate": 1.78 + i * .05, "period": f"2026-{m:02d}-30", "quarter": q, "surprise": .07, "surprisePercent": 3.9 - i, "symbol": symbol, "year": 2026}
            for i, (m, q) in enumerate(((9, 3), (6, 2), (3, 1)))]


@app.get("/finnhub/calendar/earnings")
def fh_cal(request: Request):
    kw = request.query_params
    d0 = datetime.fromisoformat(kw["from"]).date(); d1 = datetime.fromisoformat(kw["to"]).date(); rows = []
    stocks = [i for i in cat._CAT["items"] if i["cls"] == "equity"]
    d = d0
    while d <= d1:
        r = random.Random(d.isoformat())
        if d.weekday() < 5:
            for s in r.sample(stocks, 6):
                est = s["base"] / max(s["pe"], 15) / 4
                rows.append({"date": d.isoformat(), "epsActual": est * 1.04 if d < NOW().date() else None, "epsEstimate": est, "hour": r.choice(["bmo", "amc"]), "quarter": 4, "year": 2026,
                             "revenueActual": s["mcap_b"] * 1e9 / 24 * 1.01 if d < NOW().date() else None, "revenueEstimate": s["mcap_b"] * 1e9 / 24, "symbol": s["symbol"]})
        d += timedelta(days=1)
    return {"earningsCalendar": rows}


@app.get("/finnhub/news")
def fh_news(category: str = "general"):
    heads = ["Fed officials signal patience as inflation cools", "Chipmakers rally on strong AI demand outlook", "Oil slips as inventories build", "Dollar edges higher ahead of payrolls",
             "Tech earnings season kicks off with upbeat guidance", "Gold steadies near record as yields ease", "Europe's STOXX 600 hits fresh high on bank gains", "Bitcoin holds above key level as ETF inflows persist"]
    return [{"category": category, "datetime": int(time.time()) - 900 * i, "headline": h, "id": 100 + i, "image": "", "related": "", "source": ["Reuters", "Bloomberg", "CNBC", "MarketWatch"][i % 4],
             "summary": "Markets digest the latest developments as investors weigh the outlook for growth, inflation and central bank policy.", "url": f"https://example.com/news/{i}"} for i, h in enumerate(heads)]


@app.get("/finnhub/company-news")
def fh_cnews(symbol: str):
    return [{"category": "company", "datetime": int(time.time()) - 1800 * i, "headline": f"{symbol}: analysts update outlook after latest results ({i + 1})", "id": 200 + i, "image": "", "related": symbol,
             "source": "Reuters", "summary": f"Coverage of {symbol}.", "url": f"https://example.com/{symbol}/{i}"} for i in range(8)]


@app.get("/finnhub/search")
def fh_search(q: str):
    return {"count": 1, "result": [{"description": q.upper() + " INC", "displaySymbol": q.upper(), "symbol": q.upper(), "type": "Common Stock"}]}


@app.get("/yahoo/v8/finance/chart/{symbol}")
def y_chart(symbol: str, range: str = "1d", interval: str = "5m"):
    i = cat.resolve(symbol)
    if not i.in_catalog:
        return Response('{"chart":{"result":null,"error":{"code":"Not Found"}}}', 404, media_type="application/json")
    c = sim.sim_history(i, YR.get(range, "1M")); q = sim.sim_quote(i)
    return {"chart": {"error": None, "result": [{"meta": {"currency": "USD", "symbol": symbol, "fullExchangeName": "Mock", "longName": i.name, "regularMarketTime": int(time.time()) - 20,
                                                           "regularMarketPrice": q["price"], "chartPreviousClose": q["prev_close"], "regularMarketDayHigh": q["high"], "regularMarketDayLow": q["low"],
                                                           "regularMarketVolume": q["volume"], "fiftyTwoWeekHigh": q["w52_high"], "fiftyTwoWeekLow": q["w52_low"]},
                                                  "timestamp": [b["t"] for b in c], "indicators": {"quote": [{k: [b[x] for b in c] for k, x in (("open", "o"), ("high", "h"), ("low", "l"), ("close", "c"), ("volume", "v"))}]}}]}}


@app.get("/coingecko/coins/markets")
def cg_markets(ids: str):
    by = {i["cg"]: i for i in cat._CAT["items"] if i.get("cg")}; out = []
    for cid in ids.split(","):
        if cid in by:
            q = sim.sim_quote(cat.resolve(by[cid]["symbol"]))
            out.append({"id": cid, "current_price": q["price"], "price_change_24h": q["change"], "price_change_percentage_24h": q["change_pct"], "high_24h": q["high"], "low_24h": q["low"],
                        "total_volume": 2e10, "market_cap": by[cid]["base"] * 1e7, "last_updated": NOW().isoformat().replace("+00:00", "Z"), "sparkline_in_7d": {"price": q["spark"] * 3}})
    return out


@app.get("/faireconomy/ff_calendar_{week}.json")
def econ(week: str):
    monday = NOW().date() - timedelta(days=NOW().weekday()) + (timedelta(days=7) if week == "nextweek" else timedelta())
    r = random.Random(monday.isoformat()); rows = []
    pool = [("Core CPI m/m", "USD", "High", "0.3%", "0.2%"), ("Non-Farm Employment Change", "USD", "High", "150K", "142K"), ("Unemployment Rate", "USD", "High", "4.3%", "4.3%"),
            ("ISM Services PMI", "USD", "High", "52.1", "51.6"), ("Initial Jobless Claims", "USD", "Medium", "225K", "221K"), ("ECB Press Conference", "EUR", "High", "", ""),
            ("German Ifo Business Climate", "EUR", "Medium", "88.4", "87.9"), ("BOE Gov Bailey Speaks", "GBP", "Medium", "", ""), ("GDP m/m", "GBP", "Medium", "0.1%", "0.0%"),
            ("Tokyo Core CPI y/y", "JPY", "Low", "2.4%", "2.5%"), ("Employment Change", "CAD", "High", "20.0K", "14.1K"), ("Caixin Manufacturing PMI", "CNY", "Medium", "50.6", "50.5")]
    for d in range(7):
        day = monday + timedelta(days=d)
        if day.weekday() >= 5:
            continue
        for t, c, imp, f, p in r.sample(pool, 5):
            dt = datetime(day.year, day.month, day.day, r.randint(6, 18), r.choice((0, 30)), tzinfo=timezone(timedelta(hours=-5)))
            rows.append({"title": t, "country": c, "date": dt.isoformat(), "impact": imp, "forecast": f, "previous": p})
    return rows


@app.get("/rss/{name}")
def rss(name: str):
    items = "".join(f"<item><title>{h}</title><link>https://example.com/rss/{i}</link><pubDate>{(NOW() - timedelta(minutes=20 * i)).strftime('%a, %d %b %Y %H:%M:%S GMT')}</pubDate><description>&lt;p&gt;Summary {i}&lt;/p&gt;</description></item>"
                    for i, h in enumerate(["Stocks edge higher as yields slip", "Dollar firm ahead of data", "Oil steadies on supply worries"]))
    return Response(f"<rss><channel>{items}</channel></rss>", media_type="application/xml")


@app.get("/fred/series/observations")
def fred(series_id: str):
    base = {"CPIAUCSL": 322.1, "UNRATE": 4.3, "FEDFUNDS": 4.1, "DGS10": 4.2, "T10Y2Y": .55, "PAYEMS": 159500, "GDPC1": 23700}.get(series_id, 1)
    return {"observations": [{"date": "2026-11-01", "value": str(base)}, {"date": "2026-10-01", "value": str(base * .995)}]}


@app.get("/frankfurter/{span}")
def fx(span: str, base: str = "EUR", symbols: str = "USD"):
    return {"base": base, "rates": {(NOW() - timedelta(days=1)).date().isoformat(): {symbols: 1.17}, NOW().date().isoformat(): {symbols: 1.172}}}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=9100, log_level="warning")
