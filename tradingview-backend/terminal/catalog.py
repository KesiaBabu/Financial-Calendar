"""Instrument catalog, symbol validation/resolution and exchange-hours logic."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

_CAT = json.loads((Path(__file__).parent / "data" / "catalog.json").read_text(encoding="utf-8"))
HOURS: dict = _CAT["hours"]
REGION_NAMES: dict = _CAT["region_names"]
GROUPS: dict = _CAT["groups"]
_BY_SYMBOL = {i["symbol"]: i for i in _CAT["items"]}
SYMBOL_RE = re.compile(r"^[A-Za-z0-9.\-^=]{1,15}$")


@dataclass
class Instrument:
    symbol: str
    name: str
    cls: str  # equity | etf | index | forex | crypto | commodity
    region: str = "US"
    base: Optional[float] = None
    vol: float = 1.5
    currency: str = ""
    cg: Optional[str] = None
    fh: Optional[str] = None  # finnhub symbol if different
    sector: Optional[str] = None
    mcap_b: Optional[float] = None
    pe: Optional[float] = None
    dy: Optional[float] = None
    unit: Optional[str] = None
    in_catalog: bool = False
    extra: dict = field(default_factory=dict)

    @property
    def finnhub_symbol(self) -> str:
        return self.fh or self.symbol

    @property
    def realtime_feed(self) -> bool:
        """Is Yahoo's feed for this class considered real-time? (Conservative: only crypto and FX.)"""
        return self.cls in ("crypto", "forex")


def valid_symbol(sym: str) -> bool:
    return bool(SYMBOL_RE.match(sym or ""))


def normalize(sym: str) -> str:
    return sym.strip().upper()


def resolve(sym: str) -> Instrument:
    sym = normalize(sym)
    it = _BY_SYMBOL.get(sym)
    if it:
        d = {k: v for k, v in it.items() if k in Instrument.__dataclass_fields__}
        return Instrument(**d, in_catalog=True)
    # unknown symbol -> infer class from Yahoo-style naming
    if sym.startswith("^") or sym.endswith(".SS"):
        cls = "index"
    elif sym.endswith("=X"):
        cls = "forex"
    elif sym.endswith("=F"):
        cls = "commodity"
    elif sym.endswith("-USD") or sym.endswith("-USDT"):
        cls = "crypto"
    else:
        cls = "equity"
    return Instrument(symbol=sym, name=sym, cls=cls, region="CRYPTO" if cls == "crypto" else "US")


def search_local(q: str, limit: int = 12) -> list[dict]:
    q = q.strip().lower()
    if not q:
        return []
    out = []
    for it in _CAT["items"]:
        sym, name = it["symbol"].lower(), it["name"].lower()
        score = 0
        if sym == q:
            score = 100
        elif sym.startswith(q):
            score = 80
        elif name.startswith(q):
            score = 60
        elif q in sym or q in name:
            score = 40
        if score:
            out.append((score, {"symbol": it["symbol"], "name": it["name"], "type": it["cls"], "source": "catalog"}))
    out.sort(key=lambda x: (-x[0], x[1]["symbol"]))
    return [o[1] for o in out[:limit]]


# ------------------------------------------------------------------ market hours
def _hm(s: str) -> dtime:
    h, m = s.split(":")
    return dtime(int(h), int(m))


def market_state(region: str, now: Optional[datetime] = None) -> dict:
    """Schedule-based state (public holidays are NOT modelled)."""
    now = now or datetime.now(timezone.utc)
    if region == "CRYPTO":
        return {"state": "OPEN", "label": "24/7"}
    if region in ("FX", "FUT"):
        ny = now.astimezone(ZoneInfo("America/New_York"))
        wd, hr = ny.weekday(), ny.hour
        closed = wd == 5 or (wd == 4 and hr >= 17) or (wd == 6 and hr < 17)
        if region == "FUT" and not closed and hr == 17:  # CME daily maintenance hour
            closed = True
        return {"state": "CLOSED" if closed else "OPEN", "label": "24/5"}
    cfg = HOURS.get(region)
    if not cfg:
        return {"state": "UNKNOWN", "label": ""}
    tz, o, c = cfg
    local = now.astimezone(ZoneInfo(tz))
    if local.weekday() >= 5:
        return {"state": "CLOSED", "label": f"{o}-{c}"}
    t = local.time()
    if _hm(o) <= t < _hm(c):
        return {"state": "OPEN", "label": f"{o}-{c}"}
    if region == "US" and dtime(4, 0) <= t < _hm(o):
        return {"state": "PRE", "label": f"{o}-{c}"}
    if region == "US" and _hm(c) <= t < dtime(20, 0):
        return {"state": "POST", "label": f"{o}-{c}"}
    return {"state": "CLOSED", "label": f"{o}-{c}"}


def all_market_states(now: Optional[datetime] = None) -> list[dict]:
    out = []
    for region, name in REGION_NAMES.items():
        st = market_state(region, now)
        out.append({"region": region, "name": name, **st})
    return out


def session_bounds_utc(region: str, day: datetime) -> Optional[tuple[datetime, datetime]]:
    """UTC open/close for the local trading day containing `day` (used by simulated intraday bars)."""
    cfg = HOURS.get(region)
    if not cfg:
        return None
    tz = ZoneInfo(cfg[0])
    d = day.astimezone(tz).date()
    o = datetime.combine(d, _hm(cfg[1]), tzinfo=tz).astimezone(timezone.utc)
    c = datetime.combine(d, _hm(cfg[2]), tzinfo=tz).astimezone(timezone.utc)
    return o, c
