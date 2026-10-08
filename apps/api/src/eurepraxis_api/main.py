"""FastAPI application.

Routers live in `routers`, request models in `schemas`, and account work in
`services`. This module builds the app, attaches CORS and security headers, and
includes those routers. Run it with `uvicorn eurepraxis_api.main:app`.
"""

from __future__ import annotations

from fastapi import FastAPI

from eurepraxis_api.routers import api_router
from eurepraxis_api.security import install

app = FastAPI(
    title="Eurepraxis",
    version="0.1.0",
    summary="Research operating system: evidence, gaps, hypotheses, experiments",
)
install(app)
app.include_router(api_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
