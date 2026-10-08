"""Transport-level defences: who may call the API, and what a browser is told.

Origins are listed rather than wildcarded. The API issues bearer tokens the web
companion stores, so `allow_origins=["*"]` with credentials is both refused by
browsers and wrong in principle: it would let any site a signed-in user visits
spend their token pool.
"""

from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

#: Where the web companion runs in development.
DEFAULT_ORIGINS = ("http://localhost:3000", "http://127.0.0.1:3000")

#: Sent on every response.
#:
#: HSTS is deliberately absent: it is meaningful only over HTTPS and, sent from
#: a local HTTP API, would pin a developer's browser to a scheme their machine
#: does not serve.
HEADERS = {
    # The API returns JSON. A browser must not sniff it into something else.
    "X-Content-Type-Options": "nosniff",
    # Nothing here is meant to be framed.
    "X-Frame-Options": "DENY",
    # A reset link in a URL must not travel to a third party in a referer.
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
}


def origins() -> list[str]:
    """Allowed browser origins, from `EUREPRAXIS_CORS_ORIGINS`."""
    raw = os.getenv("EUREPRAXIS_CORS_ORIGINS", "")
    listed = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return listed or list(DEFAULT_ORIGINS)


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        for name, value in HEADERS.items():
            response.headers.setdefault(name, value)
        return response


def install(app: FastAPI) -> None:
    """Attach CORS and security headers."""
    app.add_middleware(SecurityHeaders)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins(),
        allow_credentials=True,
        # The companion sends JSON with a bearer token and nothing exotic.
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After", "X-RateLimit-Remaining"],
        max_age=600,
    )
