"""The core promise: LIVE / DELAYED / CACHED / SIMULATED / UNAVAILABLE are never confused."""
from conftest import KEY, age_cache


def q(client, syms):
    r = client.get("/api/quotes", params={"symbols": syms})
    assert r.status_code == 200
    return {x["symbol"]: x for x in r.json()["data"]}, r.json()


def test_finnhub_fresh_trade_is_live(client, up):
    d, env = q(client, "AAPL")
    a = d["AAPL"]
    assert a["status"] == "LIVE" and a["source"] == "Finnhub" and a["price"] == 261.74 and a["reason"] is None
    assert a["as_of"] and a["fetched_at"]
    assert env["status"] == "LIVE"


def test_old_trade_is_delayed_not_live(client, up):
    up.finnhub_age = 4 * 3600  # market closed: last trade hours ago
    a = q(client, "AAPL")[0]["AAPL"]
    assert a["status"] == "DELAYED" and "Last trade" in a["reason"]


def test_yahoo_equity_is_delayed_but_crypto_fx_realtime(client, up, monkeypatch):
    from terminal.config import settings
    monkeypatch.setattr(settings, "finnhub_key", "")  # no Finnhub -> Yahoo
    d, _ = q(client, "MSFT,EURUSD=X")
    assert d["MSFT"]["status"] == "DELAYED" and d["MSFT"]["source"] == "Yahoo Finance"
    assert d["EURUSD=X"]["status"] == "LIVE"


def test_crypto_batch_single_coingecko_call(client, up):
    d, _ = q(client, "BTC-USD,ETH-USD,SOL-USD")
    assert all(x["status"] == "LIVE" and x["source"] == "CoinGecko" for x in d.values())
    assert [c for c in up.calls if c[0] == "coingecko"].__len__() == 1


def test_provider_failure_after_success_serves_cached_with_age(client, up):
    assert q(client, "AAPL")[0]["AAPL"]["status"] == "LIVE"
    up.fail |= {"finnhub", "yahoo"}
    age_cache(120, "q:")  # beyond 20s ttl, inside 30 min stale window
    a = q(client, "AAPL")[0]["AAPL"]
    assert a["status"] == "CACHED"
    assert a["origin_status"] == "LIVE"
    assert a["age_seconds"] >= 120 and "NOT current" in a["reason"] and a["price"] == 261.74


def test_too_old_cache_is_never_served_falls_to_simulated(client, up):
    q(client, "AAPL")
    up.fail |= {"finnhub", "yahoo"}
    age_cache(3 * 3600, "q:")  # beyond the 30 min stale limit
    a = q(client, "AAPL")[0]["AAPL"]
    assert a["status"] == "SIMULATED"


def test_all_providers_down_is_simulated_and_explains(client, up):
    up.fail |= {"finnhub", "yahoo", "coingecko", "frankfurter"}
    d, env = q(client, "AAPL,^GSPC,BTC-USD,EURUSD=X,GC=F")
    for x in d.values():
        assert x["status"] == "SIMULATED" and x["reason"].startswith("SIMULATED DATA – NOT LIVE")
        assert x["as_of"] is None and x["price"] > 0
    assert env["status"] == "SIMULATED"
    assert "Finnhub" in d["AAPL"]["reason"]  # tells the user *why*


def test_no_key_is_explained(client, up, monkeypatch):
    from terminal.config import settings
    monkeypatch.setattr(settings, "finnhub_key", "")
    up.fail |= {"yahoo"}
    a = q(client, "AAPL")[0]["AAPL"]
    assert a["status"] == "SIMULATED" and "API key not configured" in a["reason"]


def test_unknown_symbol_is_unavailable_not_invented(client, up):
    up.fail |= {"finnhub", "yahoo"}
    a = q(client, "ZZZZ")[0]["ZZZZ"]
    assert a["status"] == "UNAVAILABLE" and a["price"] is None


def test_finnhub_zero_quote_for_bad_symbol_falls_through_to_next_provider(client, up):
    a = q(client, "NOPE")[0]["NOPE"]  # finnhub says zeros, yahoo says 404
    assert a["status"] == "UNAVAILABLE"


def test_forex_daily_fallback_is_labelled_delayed_reference(client, up):
    up.fail |= {"yahoo"}
    a = q(client, "EURUSD=X")[0]["EURUSD=X"]
    assert a["status"] == "DELAYED" and "End-of-day" in a["reason"] and a["source"].startswith("Frankfurter")


def test_history_statuses(client, up):
    r = client.get("/api/history", params={"symbol": "AAPL", "range": "1D"}).json()
    assert r["status"] in ("LIVE", "DELAYED") and len(r["data"]["candles"]) == 19  # null bar dropped
    up.fail |= {"yahoo"}
    age_cache(7200, "h:")
    r = client.get("/api/history", params={"symbol": "AAPL", "range": "1D"}).json()
    assert r["status"] == "CACHED"
    up.fail |= {"yahoo"}
    r = client.get("/api/history", params={"symbol": "MSFT", "range": "1M"}).json()
    assert r["status"] == "SIMULATED" and r["data"]["candles"]
    r = client.get("/api/history", params={"symbol": "ZZZZ", "range": "1M"}).json()
    assert r["status"] == "UNAVAILABLE" and r["data"]["candles"] == []


def test_breaker_stops_hammering_a_dead_provider(client, up):
    up.fail |= {"yahoo"}
    for s in ("^GSPC", "^DJI", "^IXIC", "^FTSE", "^N225", "^HSI"):
        q(client, s)
    yahoo_calls = [c for c in up.calls if c[0] == "yahoo"]
    assert len(yahoo_calls) <= 3  # breaker opened after 3 consecutive failures


def test_local_budget_protects_free_tier(client, up):
    import terminal.core as core
    core.BUDGETS["finnhub"].per_minute = 2
    try:
        q(client, "AAPL,MSFT,NVDA,AMZN,META")
        assert len([c for c in up.calls if c[0] == "finnhub"]) == 2
    finally:
        core.BUDGETS["finnhub"].per_minute = 50


def test_single_flight_dedupes_identical_concurrent_requests(client, up):
    import asyncio
    from terminal import services as svc

    async def go():
        return await asyncio.gather(*[svc.get_quotes(["TSLA"]) for _ in range(10)])

    asyncio.run(go())
    assert len([c for c in up.calls if c[0] == "finnhub" and c[1].endswith("/quote")]) == 1


def test_cached_reason_is_human_readable_even_when_breaker_is_open(client, up):
    """Regression: the reason used to leak the internal string 'coingecko:breaker_open:'."""
    assert q(client, "BTC-USD,ETH-USD")[0]["BTC-USD"]["status"] == "LIVE"
    up.fail |= {"coingecko", "yahoo"}
    age_cache(120)
    for _ in range(4):  # trip the breaker
        q(client, "BTC-USD,ETH-USD"); age_cache(120)
    a = q(client, "BTC-USD,ETH-USD")[0]["BTC-USD"]
    assert a["status"] == "CACHED" and "breaker_open" not in a["reason"] and "CoinGecko" in a["reason"]
