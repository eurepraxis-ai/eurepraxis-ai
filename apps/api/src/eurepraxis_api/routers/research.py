"""Research routes.

An investigation is started here and run elsewhere. The request returns as soon
as the child process is spawned. Status, the report and the projections are
read from MongoDB, which is where that process records them.
"""

from __future__ import annotations

import html
from typing import Annotated

from eurepraxis_report.projections import paper_graph, problem_graph, timeline
from eurepraxis_report.runs import fetch_report, fetch_run, new_run_id, spawn
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import HTMLResponse

from eurepraxis_api.dependencies import get_db, raise_account
from eurepraxis_api.schemas.research import ResearchAccepted, ResearchHandle, StartResearch
from eurepraxis_api.services import accounts

router = APIRouter(tags=["research"])


@router.post("/research", status_code=202)
async def start_research(
    request: StartResearch,
    authorization: Annotated[str | None, Header()] = None,
) -> ResearchAccepted:
    """Accept an investigation and return immediately with its run id.

    202, not 200: the work is still running after this response is sent.
    The caller pays hosted tokens for the paper limit before the child starts.
    If the child does not start, those tokens are returned.
    """
    db = get_db()
    try:
        account = accounts.authorize(db, authorization)
    except accounts.AccountError as exc:
        raise_account(exc)
    run_id = new_run_id()
    try:
        charged = accounts.charge_run(db, account, run_id, request.limit)
    except accounts.AccountError as exc:
        raise_account(exc)
    try:
        spawn(request.seed, request.limit, run_id)
    except Exception as exc:  # noqa: BLE001 - the pool is restored if the child does not start
        accounts.refund_run(db, account["_id"], run_id)
        raise HTTPException(
            status_code=503,
            detail="The investigation did not start. The tokens were returned.",
        ) from exc
    return ResearchAccepted(research_id=run_id, status="accepted", tokens_charged=charged)


@router.get("/research/{research_id}")
async def research_status(research_id: str) -> ResearchHandle:
    run = fetch_run(get_db(), research_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"no run {research_id}")
    return ResearchHandle(
        research_id=research_id,
        status=run.get("status", "unknown"),
        stages=list(run.get("stages") or []),
    )


@router.get("/research/{research_id}/report", response_class=HTMLResponse)
async def research_report(research_id: str) -> HTMLResponse:
    """The stored report, as a page. The bytes are the projection, not a new draft."""
    markdown = fetch_report(get_db(), research_id)
    if markdown is None:
        raise HTTPException(status_code=404, detail=f"no report for {research_id}")
    body = html.escape(markdown)
    page = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(research_id)}</title>"
        "<style>body{font:16px/1.5 ui-sans-serif,sans-serif;max-width:68rem;"
        "margin:2rem auto;padding:0 1rem} pre{white-space:pre-wrap}</style>"
        f"</head><body><pre>{body}</pre></body></html>"
    )
    return HTMLResponse(page)


@router.get("/research/{research_id}/graph")
async def research_graph(research_id: str) -> dict:
    db = get_db()
    if fetch_run(db, research_id) is None:
        raise HTTPException(status_code=404, detail=f"no run {research_id}")
    return {
        "papers": paper_graph(db),
        "problems": problem_graph(db),
        "timeline": timeline(db, research_id),
    }
