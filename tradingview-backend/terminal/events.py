"""Calendar events (Economic / Earnings / Dividends / Revenue).

Per-day source policy (the *day* is the unit of provenance, so a week can legitimately be MIXED):
  1. live provider covers the day           -> LIVE (or CACHED if the provider failed and we serve a stale copy)
  2. previously stored live rows in the DB  -> CACHED (shows when they were fetched)
  3. original seed rows from the v1 project -> SIMULATED
  4. deterministic generator                -> SIMULATED
"""
from __future__ import annotations

import asyncio
import hashlib
import time
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi.concurrency import run_in_threadpool

from . import catalog as cat
from . import providers as P
from . import sim
from .core import AllFailed, ProviderError, cache, humanize_age, iso
from .db import Event, SessionLocal

CATS = ("Economic", "Earnings", "Dividends", "Revenue")
LIVE, CACHED, SIMULATED = "LIVE", "CACHED", "SIMULATED"
UTC = timezone.utc
MAX_ROWS_PER_DAY = 200

CCY = {  # currency code -> (country, flag)
    "USD": ("United States", "🇺🇸"), "EUR": ("Euro Area", "🇪🇺"), "GBP": ("United Kingdom", "🇬🇧"),
    "JPY": ("Japan", "🇯🇵"), "CAD": ("Canada", "🇨🇦"), "AUD": ("Australia", "🇦🇺"), "NZD": ("New Zealand", "🇳🇿"),
    "CHF": ("Switzerland", "🇨🇭"), "CNY": ("China", "🇨🇳"), "ALL": ("Global", "🌐"),
}
HOUR_LABEL = {"bmo": "Pre-market", "amc": "After close", "dmh": "Midday", "": "—"}
HOUR_ORDER = {"bmo": 0, "dmh": 1, "amc": 2, "": 3}


def get_tz(name: Optional[str]) -> ZoneInfo:
    try:
        return ZoneInfo(name) if name and len(name) < 40 else ZoneInfo("UTC")
    except Exception:
        return ZoneInfo("UTC")


def _row(category: str, **kw) -> dict:
    base = {k: None for k in ("id", "day", "time", "datetime", "country", "flag", "currency", "event", "impact", "actual",
                               "forecast", "prior", "symbol", "estimate_eps", "actual_eps", "surprise", "market_cap",
                               "dividend_amount", "dividend_yield", "revenue_estimate", "revenue_actual", "hour",
                               "status", "source", "as_of", "reason")}
    base.update(category=category, **kw)
    return base


def _money(x: Optional[float]) -> Optional[str]:
    if x is None:
        return None
    a = abs(x)
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return f"${x / div:,.2f}{suf}"
    return f"${x:,.2f}"


def _eps(x: Optional[float]) -> Optional[str]:
    return None if x is None else f"{x:.2f}"


def _surprise(act, est) -> Optional[str]:
    if act is None or est in (None, 0):
        return None
    return f"{(act - est) / abs(est) * 100:+.1f}%"


def _mcap(sym: str) -> Optional[str]:
    i = cat.resolve(sym)
    if not i.in_catalog or not i.mcap_b:
        return None
    v = i.mcap_b
    return f"{v / 1000:.2f}T USD" if v >= 1000 else f"{v:.0f}B USD"


# ------------------------------------------------------------------ DB helpers (sync, run in threadpool)
def _ext_key(*parts) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()


def _db_load(start: date, end: date, w0: datetime, w1: datetime, cats: set[str]) -> list[dict]:
    from sqlalchemy import and_, or_

    db = SessionLocal()
    try:
        q = db.query(Event).filter(Event.category.in_(cats)).filter(or_(
            and_(Event.datetime_utc.isnot(None), Event.datetime_utc >= w0, Event.datetime_utc < w1),
            and_(Event.datetime_utc.is_(None), Event.day >= start, Event.day <= end)))
        out = []
        for e in q.all():
            out.append({c.name: getattr(e, c.name) for c in Event.__table__.columns})
        return out
    finally:
        db.close()


def _db_upsert(rows: list[dict]):
    if not rows:
        return
    db = SessionLocal()
    try:
        keys = [r["ext_key"] for r in rows]
        existing = {}
        for i in range(0, len(keys), 400):
            for e in db.query(Event).filter(Event.ext_key.in_(keys[i:i + 400])).all():
                existing[e.ext_key] = e
        now = datetime.utcnow()
        for r in rows:
            e = existing.get(r["ext_key"])
            if e is None:
                e = Event()
                db.add(e)
            for k, v in r.items():
                setattr(e, k, v)
            e.fetched_at = now
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


# ------------------------------------------------------------------ live economic feed
async def _econ_feed() -> tuple[Optional[dict], str, Optional[float], Optional[str]]:
    async def fetch():
        errs, events, weeks = [], [], []
        try:
            events += await P.economic_feed("thisweek")
            weeks.append("thisweek")
        except ProviderError as e:
            raise AllFailed([e.human()])
        try:
            events += await P.economic_feed("nextweek")
            weeks.append("nextweek")
        except ProviderError:
            pass  # next week is often not published until mid-week; this is normal
        return {"events": events, "weeks": weeks}

    try:
        res = await cache.get_or_fetch("econ:feed", 1800, 7 * 86400, fetch)
        return res.value, res.state, res.fetched_at, res.error
    except AllFailed as e:
        return None, "fail", None, "; ".join(e.attempts)


def _coverage(feed: dict) -> Optional[tuple[date, date]]:
    ev = feed["events"]
    if not ev:
        return None
    d0 = min(e["dt"].date() for e in ev)
    mon = d0 - timedelta(days=d0.weekday())
    weeks = 2 if "nextweek" in feed["weeks"] else 1
    return mon - timedelta(days=1), mon + timedelta(days=7 * weeks - 1)  # Sun..Sat span


# ------------------------------------------------------------------ simulated generators
_ECON = [
    ("Core CPI m/m", "USD", "High", "%", 0.3, 0.1), ("Non-Farm Employment Change", "USD", "High", "K", 150, 60),
    ("Unemployment Rate", "USD", "High", "%", 4.3, 0.1), ("ISM Manufacturing PMI", "USD", "High", "", 49, 1.5),
    ("Retail Sales m/m", "USD", "High", "%", 0.4, 0.4), ("Initial Jobless Claims", "USD", "Medium", "K", 225, 15),
    ("Crude Oil Inventories", "USD", "Medium", "M", -1.0, 2.5), ("CB Consumer Confidence", "USD", "Medium", "", 98, 4),
    ("ECB President Speaks", "EUR", "High", None, 0, 0), ("German Ifo Business Climate", "EUR", "Medium", "", 88, 1.5),
    ("CPI Flash Estimate y/y", "EUR", "High", "%", 2.1, 0.2), ("BOE Gov Bailey Speaks", "GBP", "Medium", None, 0, 0),
    ("GDP m/m", "GBP", "Medium", "%", 0.1, 0.2), ("Claimant Count Change", "GBP", "Medium", "K", 10, 15),
    ("BOJ Outlook Report", "JPY", "High", None, 0, 0), ("Tokyo Core CPI y/y", "JPY", "Medium", "%", 2.4, 0.2),
    ("Employment Change", "CAD", "High", "K", 20, 30), ("RBA Meeting Minutes", "AUD", "Medium", None, 0, 0),
    ("Caixin Manufacturing PMI", "CNY", "Medium", "", 50.5, 1.0), ("SNB Chairman Speaks", "CHF", "Medium", None, 0, 0),
]


def _sim_day(category: str, d: date, tz: ZoneInfo, now: datetime) -> list[dict]:
    if d.weekday() >= 5:
        return []
    r = sim._rnd("evt", category, d.isoformat())
    rows = []
    stocks = [i for i in cat._CAT["items"] if i["cls"] == "equity"]
    if category == "Economic":
        for name, ccy, imp, unit, mid, sd in r.sample(_ECON, r.randint(4, 7)):
            dt = datetime.combine(d, dtime(r.randint(6, 19), r.choice((0, 15, 30, 45))), UTC)
            fmt = lambda v: None if unit is None else f"{v:.1f}{unit}" if unit in ("%", "") else f"{v:.0f}{unit}"  # noqa: E731
            prior = mid + r.gauss(0, sd) if unit is not None else None
            fc = mid + r.gauss(0, sd / 2) if unit is not None else None
            act = fc + r.gauss(0, sd / 2) if unit is not None and dt < now else None
            c, f = CCY[ccy]
            local = dt.astimezone(tz)
            rows.append(_row("Economic", day=local.date().isoformat(), time=local.strftime("%H:%M"), datetime=iso(dt.timestamp()),
                             country=c, flag=f, currency=ccy, event=name, impact=imp, actual=fmt(act) if act is not None else None,
                             forecast=fmt(fc) if fc is not None else None, prior=fmt(prior) if prior is not None else None))
    elif category in ("Earnings", "Revenue"):
        r2 = sim._rnd("evt", "Earnings", d.isoformat())  # Revenue mirrors the same companies
        for s in r2.sample(stocks, r2.randint(4, 8)):
            hour = r2.choice(("bmo", "amc"))
            est = (s["base"] / max(s["pe"], 15)) / 4 * (1 + r2.gauss(0, 0.05))
            act = est * (1 + r2.gauss(0.03, 0.06)) if d < now.date() else None
            rev_e = s["mcap_b"] * 1e9 / 6 / 4 * (1 + r2.gauss(0, 0.03))
            rev_a = rev_e * (1 + r2.gauss(0.01, 0.03)) if act is not None else None
            if category == "Earnings":
                rows.append(_row("Earnings", day=d.isoformat(), time=HOUR_LABEL[hour], hour=hour, country="United States", flag="🇺🇸",
                                 event=s["name"], symbol=s["symbol"], estimate_eps=_eps(est), actual_eps=_eps(act),
                                 surprise=_surprise(act, est), market_cap=_mcap(s["symbol"])))
            else:
                rows.append(_row("Revenue", day=d.isoformat(), time=HOUR_LABEL[hour], hour=hour, country="United States", flag="🇺🇸",
                                 event=s["name"], symbol=s["symbol"], revenue_estimate=_money(rev_e), revenue_actual=_money(rev_a)))
    elif category == "Dividends":
        for s in r.sample(stocks, r.randint(2, 4)):
            amt = s["base"] * (s["dy"] or 1) / 100 / 4
            rows.append(_row("Dividends", day=d.isoformat(), time="—", country="United States", flag="🇺🇸", event=s["name"],
                             symbol=s["symbol"], dividend_amount=f"{amt:.2f} USD", dividend_yield=f"{s['dy']:.2f}%"))
    return rows


# ------------------------------------------------------------------ main entry
def _stamp(rows, status, source, as_of, reason):
    for r in rows:
        r.update(status=status, source=source, as_of=as_of, reason=reason)
    return rows


def _db_to_row(e: dict, tz: ZoneInfo, status: str, source: str, as_of: Optional[str], reason: Optional[str]) -> dict:
    day, tm, dt = e["day"].isoformat() if e["day"] else None, e["time"], None
    if e["datetime_utc"]:
        u = e["datetime_utc"].replace(tzinfo=UTC)
        loc = u.astimezone(tz)
        day, tm, dt = loc.date().isoformat(), loc.strftime("%H:%M"), iso(u.timestamp())
    r = _row(e["category"], id=e["id"], day=day, time=tm, datetime=dt, country=e["country"], flag=e["flag"],
             currency=e["currency"], event=e["event"], impact=e["impact"], actual=e["actual"], forecast=e["forecast"],
             prior=e["prior"], symbol=e["symbol"], estimate_eps=e["estimate_eps"], actual_eps=e["actual_eps"],
             surprise=e["surprise"], market_cap=e["market_cap"], dividend_amount=e["dividend_amount"],
             dividend_yield=e["dividend_yield"], revenue_estimate=e["revenue_estimate"],
             revenue_actual=e["revenue_actual"], hour=e["hour"])
    r.update(status=status, source=source, as_of=as_of, reason=reason)
    return r


def _prio(sym: str) -> int:
    return 0 if cat.resolve(sym).in_catalog else 1


async def get_events(start: date, end: date, categories: Optional[list[str]] = None, tz_name: str = "UTC") -> dict:
    tz = get_tz(tz_name)
    need = set(categories) if categories else set(CATS)
    need &= set(CATS)
    now = datetime.now(UTC)
    w0 = datetime.combine(start, dtime.min, tz).astimezone(UTC).replace(tzinfo=None)
    w1 = datetime.combine(end + timedelta(days=1), dtime.min, tz).astimezone(UTC).replace(tzinfo=None)
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]

    # ---- live fetches (concurrent)
    async def earn_live():
        if not need & {"Earnings", "Revenue"}:
            return None
        async def fetch():
            try:
                return await P.finnhub_earnings_calendar(start, end)
            except ProviderError as e:
                raise AllFailed([e.human()])
        try:
            res = await cache.get_or_fetch(f"earn:{start}:{end}", 900, 7 * 86400, fetch)
            return res.value, res.state, res.fetched_at, res.error
        except AllFailed as e:
            return None, "fail", None, "; ".join(e.attempts)

    econ_t = _econ_feed() if "Economic" in need else asyncio.sleep(0)
    econ, earn, stored = await asyncio.gather(econ_t, earn_live(), run_in_threadpool(_db_load, start, end, w0, w1, set(CATS)))

    rows: list[dict] = []
    day_status: dict[str, dict[str, str]] = {c: {} for c in need}
    reasons: dict[str, Optional[str]] = {c: None for c in need}
    sources: dict[str, set] = {c: set() for c in need}
    to_store: list[dict] = []

    def stored_for(cat_name, d):
        return [e for e in stored if e["category"] == cat_name and (
            (e["datetime_utc"] and get_day(e["datetime_utc"]) == d) or (not e["datetime_utc"] and e["day"] == d))]

    def get_day(naive_utc):
        return naive_utc.replace(tzinfo=UTC).astimezone(tz).date()

    def fallback(cat_name: str, d: date, why: str):
        """DB-stored live rows -> seed rows -> generator."""
        rs = stored_for(cat_name, d)
        real = [e for e in rs if e["source"] not in (None, "seed")]
        if real:
            fa = max((e["fetched_at"] for e in real if e["fetched_at"]), default=None)
            at = iso(fa.replace(tzinfo=UTC).timestamp()) if fa else None
            reason = f"{why} Showing rows stored from an earlier live fetch ({at or 'time unknown'}); may be outdated."
            sources[cat_name].add(real[0]["source"])
            return CACHED, [_db_to_row(e, tz, CACHED, real[0]["source"], at, reason) for e in real], reason
        seeds = [e for e in rs if e["source"] == "seed"]
        reason = f"SIMULATED DATA – NOT LIVE. {why}"
        # a day that carries original seed rows keeps exactly those rows (v1 behaviour): never pad it with generated ones
        day_has_seed = any(e["source"] == "seed" and e["day"] == d for e in stored)
        if seeds or day_has_seed:
            sources[cat_name].add("Sample data")
            return SIMULATED, [_db_to_row(e, tz, SIMULATED, "Sample data (v1 seed)", None, reason) for e in seeds], reason
        sources[cat_name].add("Simulation engine")
        return SIMULATED, _stamp(_sim_day(cat_name, d, tz, now), SIMULATED, "Simulation engine", None, reason), reason

    # ---------------- Economic
    if "Economic" in need:
        feed, st, fat, err = econ
        cov = _coverage(feed) if feed else None
        if feed and st == "stale":
            reasons["Economic"] = f"Economic-calendar provider failing now ({err}); using copy fetched {humanize_age(time.time() - fat)} ago."
        econ_rows: list[tuple[date, dict]] = []  # per-request (never mutate the shared cached feed)
        if feed:
            persist = []
            for e in feed["events"]:
                c, f = CCY.get(e["currency"], (e["currency"], "🏳️"))
                loc = e["dt"].astimezone(tz)
                econ_rows.append((loc.date(), _row(
                    "Economic", day=loc.date().isoformat(), time=loc.strftime("%H:%M"), datetime=iso(e["dt"].timestamp()),
                    country=c, flag=f, currency=e["currency"], event=e["title"], impact=e["impact"],
                    actual=e["actual"], forecast=e["forecast"], prior=e["previous"])))
                persist.append({"ext_key": _ext_key("faireconomy", e["title"], e["currency"], e["dt"].isoformat()),
                                "source": "faireconomy", "category": "Economic", "day": e["dt"].date(),
                                "time": e["dt"].strftime("%H:%M"), "datetime_utc": e["dt"].replace(tzinfo=None),
                                "country": c, "flag": f, "currency": e["currency"], "event": e["title"],
                                "impact": e["impact"], "actual": e["actual"], "forecast": e["forecast"], "prior": e["previous"]})
            if st != "stale":
                await run_in_threadpool(_db_upsert, persist)
        for d in days:
            if feed and cov and cov[0] <= d <= cov[1]:
                status = CACHED if st == "stale" else LIVE
                at = iso(fat)
                rs = [dict(r) for ld, r in econ_rows if ld == d]
                _stamp(rs, status, "Economic calendar feed (Faire Economy)", at, reasons["Economic"])
                sources["Economic"].add("Economic calendar feed (Faire Economy)")
                rows += rs
                day_status["Economic"][d.isoformat()] = status
            else:
                why = (f"Live economic calendar unavailable ({err})." if not feed else
                       "The free economic-calendar feed only covers the current and next week.")
                status, rs, rsn = fallback("Economic", d, why)
                rows += rs
                day_status["Economic"][d.isoformat()] = status
                reasons["Economic"] = reasons["Economic"] or rsn

    # ---------------- Earnings + Revenue (same Finnhub call)
    if need & {"Earnings", "Revenue"}:
        e_rows = earn[0] if earn else None
        est_state = earn[1] if earn else "fail"
        fat = earn[2] if earn else None
        err = earn[3] if earn else None
        ordered = sorted(e_rows, key=lambda x: (_prio(x["symbol"]), x["symbol"])) if e_rows else []
        if e_rows and est_state != "stale":
            persist = []
            for r in ordered[:150]:
                dday = date.fromisoformat(r["date"])
                name = cat.resolve(r["symbol"]).name
                base = {"source": "finnhub", "day": dday, "time": HOUR_LABEL.get(r["hour"], "—"), "hour": r["hour"],
                        "country": "United States", "flag": "🇺🇸", "event": name, "symbol": r["symbol"]}
                persist.append({**base, "category": "Earnings", "ext_key": _ext_key("finnhub", "E", r["symbol"], r["date"]),
                                "estimate_eps": _eps(r["eps_est"]), "actual_eps": _eps(r["eps_act"]),
                                "surprise": _surprise(r["eps_act"], r["eps_est"]), "market_cap": _mcap(r["symbol"])})
                if r["rev_est"] is not None or r["rev_act"] is not None:
                    persist.append({**base, "category": "Revenue", "ext_key": _ext_key("finnhub", "R", r["symbol"], r["date"]),
                                    "revenue_estimate": _money(r["rev_est"]), "revenue_actual": _money(r["rev_act"])})
            await run_in_threadpool(_db_upsert, persist)
        for d in days:
            ds = d.isoformat()
            for cname in need & {"Earnings", "Revenue"}:
                if e_rows is not None:
                    status = CACHED if est_state == "stale" else LIVE
                    at = iso(fat)
                    rsn = (f"Earnings provider failing now ({err}); using copy fetched {humanize_age(time.time() - fat)} ago."
                           if status == CACHED else None)
                    todays = [r for r in ordered if r["date"] == ds]
                    truncated = len(todays) > MAX_ROWS_PER_DAY
                    out = []
                    for r in todays[:MAX_ROWS_PER_DAY]:
                        nm = cat.resolve(r["symbol"]).name
                        if cname == "Earnings":
                            out.append(_row("Earnings", day=ds, time=HOUR_LABEL.get(r["hour"], "—"), hour=r["hour"], country="United States",
                                            flag="🇺🇸", event=nm, symbol=r["symbol"], estimate_eps=_eps(r["eps_est"]),
                                            actual_eps=_eps(r["eps_act"]), surprise=_surprise(r["eps_act"], r["eps_est"]),
                                            market_cap=_mcap(r["symbol"])))
                        elif r["rev_est"] is not None or r["rev_act"] is not None:
                            out.append(_row("Revenue", day=ds, time=HOUR_LABEL.get(r["hour"], "—"), hour=r["hour"], country="United States",
                                            flag="🇺🇸", event=nm, symbol=r["symbol"], revenue_estimate=_money(r["rev_est"]),
                                            revenue_actual=_money(r["rev_act"])))
                    _stamp(out, status, "Finnhub", at, rsn)
                    if truncated:
                        reasons[cname] = f"Showing first {MAX_ROWS_PER_DAY} of {len(todays)} reports on {ds} (tracked large caps first)."
                    rows += out
                    sources[cname].add("Finnhub")
                    day_status[cname][ds] = status
                    reasons[cname] = reasons[cname] or rsn
                else:
                    why = f"Live earnings calendar unavailable ({err})."
                    status, rs, rsn = fallback(cname, d, why)
                    rows += rs
                    day_status[cname][ds] = status
                    reasons[cname] = reasons[cname] or rsn

    # ---------------- Dividends (no free dividend-calendar API exists)
    if "Dividends" in need:
        for d in days:
            status, rs, rsn = fallback("Dividends", d, "No free dividend-calendar API is available.")
            rows += rs
            day_status["Dividends"][d.isoformat()] = status
            reasons["Dividends"] = rsn

    rows.sort(key=lambda r: (r["day"] or "", HOUR_ORDER.get(r["hour"] or "", 3) if r["category"] in ("Earnings", "Revenue") else 0,
                             r["time"] or "", r["event"] or ""))
    meta = {}
    for c in need:
        sts = set(day_status[c].values())
        meta[c] = {"status": next(iter(sts)) if len(sts) == 1 else ("MIXED" if sts else "UNAVAILABLE"),
                   "source": ", ".join(sorted(sources[c])) or "—", "reason": reasons[c], "day_status": day_status[c]}
    return {"rows": rows, "meta": meta, "tz": str(tz)}
