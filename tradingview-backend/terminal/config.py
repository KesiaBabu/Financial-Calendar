"""Central configuration. All secrets come from environment / .env, never from code."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")
load_dotenv()  # also honour a .env in the working directory (previous behaviour)

# httpx logs full request URLs at INFO (would leak ?api_key=... for FRED) -> silence it.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


def _env(name: str, default: str = "") -> str:
    v = os.getenv(name)
    return v.strip() if v and v.strip() else default


def _int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


class Settings:
    VERSION = "2.0.0"
    # --- secrets (all optional; app degrades gracefully to labelled simulated data) ---
    finnhub_key = _env("FINNHUB_API_KEY") or _env("FINNHUB_KEY")
    coingecko_key = _env("COINGECKO_API_KEY")  # optional free "demo" key
    fred_key = _env("FRED_API_KEY")  # optional free key

    # --- database ---
    database_url = _env("DATABASE_URL")
    on_vercel = bool(os.getenv("VERCEL"))

    # --- web ---
    cors_origins = [
        o.strip()
        for o in _env(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,https://financial-calendar.vercel.app",
        ).split(",")
        if o.strip()
    ]
    api_rate_limit_per_min = _int("API_RATE_LIMIT_PER_MIN", 240)
    trust_proxy = _env("TRUST_PROXY", "false").lower() in ("1", "true", "yes")

    # --- upstream base URLs (overridable so tests can point at a local mock) ---
    finnhub_url = _env("FINNHUB_BASE_URL", "https://finnhub.io/api/v1")
    yahoo_url = _env("YAHOO_BASE_URL", "https://query1.finance.yahoo.com")
    coingecko_url = _env("COINGECKO_BASE_URL", "https://api.coingecko.com/api/v3")
    frankfurter_url = _env("FRANKFURTER_BASE_URL", "https://api.frankfurter.dev/v1")
    faireconomy_url = _env("FAIRECONOMY_BASE_URL", "https://nfs.faireconomy.media")
    fred_url = _env("FRED_BASE_URL", "https://api.stlouisfed.org/fred")
    rss_feeds = {
        "yahoo": _env("RSS_YAHOO_URL", "https://finance.yahoo.com/news/rssindex"),
        "cnbc": _env("RSS_CNBC_URL", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
        "marketwatch": _env("RSS_MARKETWATCH_URL", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    }
    yahoo_symbol_rss = _env("RSS_YAHOO_SYMBOL_URL", "https://feeds.finance.yahoo.com/rss/2.0/headline")

    # --- free-tier budgets (calls per minute we allow ourselves) ---
    budgets = {
        "finnhub": _int("BUDGET_FINNHUB", 50),  # free plan: 60/min
        "yahoo": _int("BUDGET_YAHOO", 90),
        "coingecko": _int("BUDGET_COINGECKO", 20),  # public API ~ 5-30/min
        "frankfurter": _int("BUDGET_FRANKFURTER", 30),
        "faireconomy": _int("BUDGET_FAIRECONOMY", 4),  # very strict upstream
        "rss": _int("BUDGET_RSS", 30),
        "fred": _int("BUDGET_FRED", 30),
    }
    connect_timeout = float(_env("HTTP_CONNECT_TIMEOUT", "3"))
    read_timeout = float(_env("HTTP_READ_TIMEOUT", "6"))


settings = Settings()
