"""Global Financial Market Intelligence Platform - API.

Run:  uvicorn main:app --reload --port 8000
"""
from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from terminal.config import settings
from terminal.core import close_client
from terminal.db import init_db
from terminal.routes import api, legacy

log = logging.getLogger("terminal")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

_initialised = False


def _ensure_db():
    global _initialised
    if not _initialised:
        init_db()
        _initialised = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    _ensure_db()
    yield
    await close_client()


app = FastAPI(title="Global Financial Market Intelligence API", version=settings.VERSION, lifespan=lifespan)

app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,  # no cookies/sessions are used
    allow_methods=["GET", "HEAD", "OPTIONS"],
    allow_headers=["*"],
)

# ---- per-client request throttle: protects our free-tier upstream budgets from abuse
_hits: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method != "OPTIONS":
        ip = request.client.host if request.client else "unknown"
        if settings.trust_proxy:
            ip = request.headers.get("x-forwarded-for", ip).split(",")[0].strip()
        now = time.monotonic()
        q = _hits[ip]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= settings.api_rate_limit_per_min:
            return JSONResponse({"error": "rate_limited", "message": "Too many requests. Please slow down."}, status_code=429,
                                headers={"Retry-After": "30"})
        q.append(now)
        if len(_hits) > 5000:  # bound memory
            for k in [k for k, v in _hits.items() if not v or now - v[-1] > 60]:
                _hits.pop(k, None)
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("Cache-Control", "no-store")
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)  # traceback stays server-side
    return JSONResponse({"error": "internal_error", "message": "Something went wrong on the server."}, status_code=500)


app.include_router(api)
app.include_router(legacy)
_ensure_db()  # also initialise when imported by serverless runtimes that skip lifespan events


@app.get("/")
def root():
    return {"name": app.title, "version": settings.VERSION, "docs": "/docs", "health": "/api/health"}
