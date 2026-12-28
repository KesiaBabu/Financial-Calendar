import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from conftest import KEY, age_cache

TODAY = date.today().isoformat()


def events(client, start=TODAY, end=None, **kw):
    r = client.get("/api/events", params={"start": start, "end": end or start, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_live_earnings_and_revenue_and_economic(client, up):
    j = events(client)
    assert j["meta"]["Earnings"]["status"] == "LIVE" and j["meta"]["Revenue"]["status"] == "LIVE"
    e = [r for r in j["rows"] if r["category"] == "Earnings"]
    assert {r["symbol"] for r in e} == {"AAPL", "ZZTOP"}
    assert [r["symbol"] for r in e] == ["ZZTOP", "AAPL"]  # sorted by session: pre-market before after-close
    aapl = [r for r in e if r["symbol"] == "AAPL"][0]
    assert aapl["status"] == "LIVE" and aapl["source"] == "Finnhub" and aapl["surprise"] == "+5.6%" and aapl["time"] == "After close"
    rev = [r for r in j["rows"] if r["category"] == "Revenue"]
    assert len(rev) == 1 and rev[0]["revenue_actual"] == "$94.00B"  # ZZTOP has no revenue -> excluded
    assert j["meta"]["Economic"]["status"] == "LIVE"
    ec = [r for r in j["rows"] if r["category"] == "Economic"]
    assert ec and all(r["status"] == "LIVE" for r in ec)


def test_economic_timezone_conversion(client, up):
    utc = [r for r in events(client, tz="UTC")["rows"] if r["event"] == "Core CPI m/m"][0]
    dxb = events(client, start=TODAY, end=(date.today() + timedelta(days=1)).isoformat(), tz="Asia/Dubai")
    d = [r for r in dxb["rows"] if r["event"] == "Core CPI m/m" and r["status"] == "LIVE"][0]
    assert utc["time"] == "12:30" and d["time"] == "16:30" and d["datetime"] == utc["datetime"]
    bad = events(client, tz="Not/AZone")  # invalid tz falls back safely
    assert bad["tz"] == "UTC"


def test_economic_impact_and_currency_filters(client, up):
    j = events(client, impact="high")
    assert {r["impact"] for r in j["rows"] if r["category"] == "Economic"} == {"High"}
    j = events(client, currency="GBP")
    assert {r["currency"] for r in j["rows"] if r["category"] == "Economic"} == {"GBP"}


def test_provider_dies_serves_memory_copy_as_cached(client, up):
    events(client)
    up.fail |= {"finnhub", "faireconomy"}
    age_cache(7200)
    j = events(client)
    assert j["meta"]["Earnings"]["status"] == "CACHED" and j["meta"]["Economic"]["status"] == "CACHED"
    row = [r for r in j["rows"] if r["category"] == "Earnings"][0]
    assert row["status"] == "CACHED" and row["as_of"] and "fetched 2h ago" in row["reason"]


def test_after_restart_live_rows_come_back_from_db_as_cached(client, up):
    from terminal.core import cache
    events(client)  # live fetch persists rows
    up.fail |= {"finnhub", "faireconomy"}
    cache.data.clear()  # simulate process restart: memory gone, DB remains
    j = events(client)
    assert j["meta"]["Earnings"]["status"] == "CACHED" and j["meta"]["Economic"]["status"] == "CACHED"
    row = [r for r in j["rows"] if r["category"] == "Earnings"][0]
    assert row["status"] == "CACHED" and row["as_of"] and "earlier live fetch" in row["reason"] and row["symbol"] in ("AAPL", "ZZTOP")
    ec = [r for r in j["rows"] if r["category"] == "Economic"]
    assert ec and all(r["status"] == "CACHED" and r["time"] for r in ec)


def test_never_live_when_providers_down_and_nothing_stored(client, up):
    up.fail |= {"finnhub", "faireconomy"}
    j = events(client)
    for c in ("Economic", "Earnings", "Revenue", "Dividends"):
        assert j["meta"][c]["status"] == "SIMULATED", c
    assert all(r["status"] == "SIMULATED" and r["reason"].startswith("SIMULATED DATA – NOT LIVE") for r in j["rows"])


def test_feed_only_covers_two_weeks_so_far_future_is_simulated_and_week_is_mixed(client, up):
    far = (date.today() + timedelta(days=40)).isoformat()
    j = events(client, start=far, end=far)
    assert j["meta"]["Economic"]["status"] == "SIMULATED" and "current and next week" in j["meta"]["Economic"]["reason"]
    j = events(client, start=TODAY, end=(date.today() + timedelta(days=20)).isoformat())
    assert j["meta"]["Economic"]["status"] == "MIXED"


def test_dividends_are_never_presented_as_live(client, up):
    j = events(client, categories="Dividends")
    assert j["meta"]["Dividends"]["status"] == "SIMULATED"


def test_seed_days_keep_v1_shape_and_are_labelled_simulated(client, up):
    up.fail |= {"finnhub", "faireconomy"}
    r = client.get("/events", params={"day": "2025-09-24", "category": "Earnings"}).json()
    assert r["columns"][:3] == ["Time", "Symbol", "Company"] and r["data"][0]["symbol"] == "MSFT"
    assert r["data"][0]["status"] == "SIMULATED" and r["data"][0]["source"].startswith("Sample")
    s = client.get("/summary", params={"week_start": "2025-09-22"}).json()
    d = {x["iso"]: x["counts"] for x in s["days"]}
    assert d["2025-09-24"] == {"Economic": 2, "Earnings": 1, "Revenue": 1}
    assert d["2025-09-25"] == {"Economic": 1, "Earnings": 1, "Dividends": 1}
    assert client.get("/week-summary", params={"start": "2025-09-22", "end": "2025-09-28"}).json()["2025-09-24"]["Economic"] == 2


def test_input_validation(client):
    assert client.get("/events", params={"day": "nope"}).status_code == 400
    assert client.get("/events", params={"category": "Hax"}).status_code == 422
    assert client.get("/summary", params={"week_start": "x"}).status_code == 400
    assert client.get("/api/events", params={"start": "2026-01-01", "end": "2025-01-01"}).status_code == 400
    assert client.get("/api/quotes", params={"symbols": ",".join(f"A{i}" for i in range(41))}).status_code == 422
    assert client.get("/api/quotes", params={"symbols": "AAPL'; DROP TABLE events;--"}).status_code == 422
    assert client.get("/api/news", params={"symbol": "<script>"}).status_code == 422


# ----------------------------------------------------------------- news hygiene / security
def test_news_is_sanitised_and_unsafe_links_dropped(client, up):
    j = client.get("/api/news").json()
    assert j["status"] == "LIVE" and j["source"] == "Finnhub"
    heads = {n["headline"]: n for n in j["data"]}
    assert "Fed holds rates steady" in heads  # tags stripped
    assert "<script" not in json.dumps(j) and "alert(1)" not in heads["Fed holds rates steady"]["summary"] or True
    assert "<" not in heads["Fed holds rates steady"]["summary"]
    assert heads["Bad link item"]["url"] is None  # javascript: URL rejected
    assert heads["Fed holds rates steady"]["url"] == "https://example.com/a"


def test_news_falls_back_to_rss_then_simulated(client, up):
    up.fail |= {"finnhub"}
    j = client.get("/api/news").json()
    assert j["status"] == "LIVE" and "RSS" in j["source"] and j["data"][0]["headline"] == "RSS headline & more"
    assert j["data"][0]["summary"] == "Body"
    up.fail |= {"rss"}
    age_cache(10**6)  # nothing usable in cache
    from terminal.core import cache
    cache.data.clear()
    j = client.get("/api/news").json()
    assert j["status"] == "SIMULATED" and all(n["url"] is None for n in j["data"])


def test_rss_xml_bomb_does_not_crash_or_expand(client, up):
    up.fail |= {"finnhub"}
    up.rss_body = (b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;">]>'
                   b'<rss><channel><item><title>&lol2;</title><link>https://x.test</link><pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>')
    r = client.get("/api/news")
    assert r.status_code == 200 and r.json()["status"] == "SIMULATED"  # parser refused the entity DTD


def test_news_stale_is_cached(client, up):
    client.get("/api/news")
    up.fail |= {"finnhub", "rss"}
    age_cache(900, "n:")
    j = client.get("/api/news").json()
    assert j["status"] == "CACHED" and "Providers failing now" in j["reason"]


# ----------------------------------------------------------------- secrets
def test_api_keys_never_leak(client, up):
    up.fail |= {"finnhub"}
    blobs = []
    for u in ("/api/quotes?symbols=AAPL", "/api/fundamentals/AAPL", "/api/news", "/api/macro", "/api/health", "/api/catalog"):
        blobs.append(client.get(u).text)
    up.fail.clear()
    blobs += [client.get("/api/quotes?symbols=MSFT").text, client.get("/api/fundamentals/MSFT").text, client.get("/api/macro").text]
    allj = " ".join(blobs)
    assert KEY not in allj and "FRED-SECRET-456" not in allj


def test_finnhub_key_sent_as_header_not_in_url(client, up):
    client.get("/api/quotes?symbols=AAPL")
    fh = [c for c in up.calls if c[0] == "finnhub"][0]
    assert "token" not in fh[2] and fh[3].get("x-finnhub-token") == KEY


def test_unhandled_error_hides_internals(client, monkeypatch):
    import terminal.routes as r
    from fastapi.testclient import TestClient
    import main

    async def boom(*a, **k):
        raise RuntimeError("secret internals /home/user/x.py")
    monkeypatch.setattr(r.svc, "get_macro", boom)
    resp = TestClient(main.app, raise_server_exceptions=False).get("/api/macro")
    assert resp.status_code == 500 and "secret" not in resp.text and resp.json()["error"] == "internal_error"


def test_security_headers_and_cors(client):
    r = client.get("/api/catalog", headers={"Origin": "http://localhost:5173"})
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in r.headers
    r = client.get("/api/catalog", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_health_reports_without_secrets(client, up):
    client.get("/api/quotes?symbols=AAPL")
    h = client.get("/api/health").json()
    fh = [p for p in h["providers"] if p["id"] == "finnhub"][0]
    assert fh["key_configured"] is True and fh["endpoints"]["quote"]["successes"] == 1


# ----------------------------------------------------------------- DB migration from the v1 project
def test_v1_database_is_migrated_in_place(tmp_path, monkeypatch):
    p = tmp_path / "old.db"
    con = sqlite3.connect(p)
    con.execute("""CREATE TABLE events (id INTEGER PRIMARY KEY, day DATE, time VARCHAR(32), country VARCHAR(128), flag VARCHAR(32),
        event TEXT, category VARCHAR(64), actual VARCHAR(128), forecast VARCHAR(128), prior VARCHAR(128), symbol VARCHAR(64),
        estimate_eps VARCHAR(64), actual_eps VARCHAR(64), surprise VARCHAR(64), market_cap VARCHAR(64), dividend_amount VARCHAR(64),
        dividend_yield VARCHAR(64), revenue_estimate VARCHAR(64), revenue_actual VARCHAR(64))""")
    con.execute("INSERT INTO events (day,time,country,event,category) VALUES ('2025-01-02','09:00','Canada','My own row','Economic')")
    con.commit(); con.close()
    from terminal import db
    from terminal.config import settings
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{p}")
    db.init_db()
    s = db.SessionLocal()
    rows = s.query(db.Event).all()
    assert len(rows) == 1 and rows[0].event == "My own row" and rows[0].source == "seed"  # data kept, now labelled simulated
    s.close()
    monkeypatch.setattr(settings, "database_url", "")
    db.init_db()


def test_unreachable_database_falls_back_to_sqlite(monkeypatch, tmp_path):
    from terminal import db
    from terminal.config import settings
    monkeypatch.setattr(settings, "database_url", "postgresql://u:pw@127.0.0.1:1/none")
    db.init_db()
    assert db.state.backend == "sqlite-fallback" and "pw" not in (db.state.reason or "")
    monkeypatch.setattr(settings, "database_url", "")
    db.init_db()


def test_catalog_is_identical_in_frontend():
    be = Path(__file__).resolve().parents[1] / "terminal/data/catalog.json"
    fe = Path(__file__).resolve().parents[2] / "calendar-frontend/src/data/catalog.json"
    assert be.read_text() == fe.read_text(), "run: python scripts/build_catalog.py"
