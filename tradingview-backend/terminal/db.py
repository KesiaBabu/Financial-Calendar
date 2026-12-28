"""SQLAlchemy models, engine bootstrap (Postgres/SQLite with graceful fallback) and a non-destructive migration."""
from __future__ import annotations

import logging
from datetime import datetime
from types import SimpleNamespace

from sqlalchemy import Column, Date, DateTime, Integer, String, Text, create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import BASE_DIR, settings

log = logging.getLogger("terminal.db")
Base = declarative_base()
SessionLocal = sessionmaker(autoflush=False, autocommit=False)
state = SimpleNamespace(engine=None, backend="uninitialised", reason=None)


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    day = Column(Date, index=True)
    time = Column(String(32))
    country = Column(String(128))
    flag = Column(String(32))
    event = Column(Text)
    category = Column(String(64))
    actual = Column(String(128), nullable=True)
    forecast = Column(String(128), nullable=True)
    prior = Column(String(128), nullable=True)

    # Extra columns for Earnings / Revenue / Dividends
    symbol = Column(String(64), nullable=True)
    estimate_eps = Column(String(64), nullable=True)
    actual_eps = Column(String(64), nullable=True)
    surprise = Column(String(64), nullable=True)
    market_cap = Column(String(64), nullable=True)
    dividend_amount = Column(String(64), nullable=True)
    dividend_yield = Column(String(64), nullable=True)
    revenue_estimate = Column(String(64), nullable=True)
    revenue_actual = Column(String(64), nullable=True)

    # --- added in v2 (migrated in place; existing rows are kept) ---
    source = Column(String(32), index=True, nullable=True)  # seed | finnhub | faireconomy
    ext_key = Column(String(64), index=True, nullable=True)  # dedupe key for upserts
    impact = Column(String(16), nullable=True)
    currency = Column(String(8), nullable=True)
    datetime_utc = Column(DateTime, nullable=True)  # naive UTC
    hour = Column(String(8), nullable=True)  # bmo | amc | dmh
    fetched_at = Column(DateTime, nullable=True)  # naive UTC


# --------------------------------------------------------------------------------------------
# Original dummy seed data. Kept so nothing is lost, but every row is now tagged source='seed'
# and is ALWAYS presented as SIMULATED by the API.
# --------------------------------------------------------------------------------------------
EVENTS_BY_DAY = {
    "2025-09-24": [
        {"time": "00:00", "country": "Canada", "flag": "🇨🇦", "event": "BoC Macklem Speech", "category": "Economic"},
        {"time": "00:30", "country": "Argentina", "flag": "🇦🇷", "event": "Retail Sales YoY", "category": "Economic", "actual": "19.6%", "prior": "27.8%"},
        {"time": "06:00", "country": "United States", "flag": "🇺🇸", "event": "Microsoft Earnings", "category": "Earnings",
         "symbol": "MSFT", "estimate_eps": "2.92", "actual_eps": "2.95", "surprise": "+1%", "market_cap": "2.4T USD"},
        {"time": "07:00", "country": "China", "flag": "🇨🇳", "event": "Alibaba Revenue Report", "category": "Revenue",
         "revenue_estimate": "¥210B", "revenue_actual": "¥215B"},
    ],
    "2025-09-25": [
        {"time": "07:00", "country": "Italy", "flag": "🇮🇹", "event": "Consumer Confidence Index", "category": "Economic", "actual": "98.2"},
        {"time": "07:30", "country": "United States", "flag": "🇺🇸", "event": "Apple Earnings", "category": "Earnings",
         "symbol": "AAPL", "estimate_eps": "1.39", "actual_eps": "1.42", "surprise": "+2%", "market_cap": "2.8T USD"},
        {"time": "08:00", "country": "United Kingdom", "flag": "🇬🇧", "event": "Shell Dividend", "category": "Dividends",
         "dividend_amount": "0.25 GBP", "dividend_yield": "3.5%"},
    ],
}

NEW_COLUMNS = ["source", "ext_key", "impact", "currency", "datetime_utc", "hour", "fetched_at"]


def _normalize_url(url: str) -> str:
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


def _sqlite_url() -> str:
    path = "/tmp/financial_terminal.db" if settings.on_vercel else str(BASE_DIR / "financial_terminal.db")
    return f"sqlite:///{path}"


def _make_engine(url: str):
    kw = {"future": True, "echo": False, "pool_pre_ping": True}
    if url.startswith("sqlite"):
        kw["connect_args"] = {"check_same_thread": False}
    elif url.startswith("postgresql"):
        kw["connect_args"] = {"connect_timeout": 5}
    return create_engine(url, **kw)


def _migrate(engine):
    insp = inspect(engine)
    if "events" not in insp.get_table_names():
        return
    existing = {c["name"] for c in insp.get_columns("events")}
    with engine.begin() as conn:
        for name in NEW_COLUMNS:
            if name not in existing:
                col = Event.__table__.c[name]
                conn.execute(text(f'ALTER TABLE events ADD COLUMN {name} {col.type.compile(engine.dialect)}'))
        # rows created by v1 are the old dummy seed rows
        conn.execute(text("UPDATE events SET source='seed' WHERE source IS NULL"))


def _seed(engine):
    db = SessionLocal()
    try:
        if db.query(Event).count() == 0:
            for day_iso, items in EVENTS_BY_DAY.items():
                d = datetime.strptime(day_iso, "%Y-%m-%d").date()
                for ev in items:
                    db.add(Event(day=d, source="seed", **{k: v for k, v in ev.items()}))
            db.commit()
    finally:
        db.close()


def init_db():
    url = _normalize_url(settings.database_url) if settings.database_url else _sqlite_url()
    engine, reason = None, None
    try:
        engine = _make_engine(url)
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        state.backend = "postgresql" if url.startswith("postgresql") else "sqlite"
    except Exception as e:  # never log the URL (contains credentials)
        reason = f"Configured database unreachable ({type(e).__name__}); using local SQLite instead"
        log.error(reason)
        engine = _make_engine(_sqlite_url())
        state.backend = "sqlite-fallback"
    state.engine, state.reason = engine, reason
    SessionLocal.configure(bind=engine)
    Base.metadata.create_all(bind=engine)
    _migrate(engine)
    _seed(engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
