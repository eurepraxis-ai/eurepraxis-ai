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
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from starlette.requests import Request

from eurepraxis_api.dependencies import enforce_throttle, get_db, raise_account
from eurepraxis_api.schemas.research import (
    AskIn,
    AskOut,
    BriefIn,
    BriefOut,
    ChatList,
    ChatOut,
    ChatResearchIn,
    ChatTurnIn,
    InvestigationList,
    InvestigationLive,
    ResearchAccepted,
    ResearchHandle,
    StartResearch,
    SuggestOut,
)
from eurepraxis_api.services import accounts, brief, chats, control, live, workspaces

router = APIRouter(tags=["research"])


def _account(authorization: str | None) -> dict:
    try:
        return accounts.authorize(get_db(), authorization)
    except accounts.AccountError as exc:
        raise_account(exc)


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
        # The pool belongs to a workspace, not to the person spending it. An
        # unnamed workspace is their personal one, so a caller that predates
        # workspaces behaves exactly as it did.
        workspace = workspaces.resolve(db, account, getattr(request, "workspace_id", None))
        charged = workspaces.charge(
            db,
            workspace,
            run_id,
            accounts.run_cost(request.limit),
            account["_id"],
            seed=request.seed,
            limit=request.limit,
        )
    except accounts.AccountError as exc:
        raise_account(exc)
    try:
        child = spawn(request.seed, request.limit, run_id)
    except Exception as exc:  # noqa: BLE001 - the pool is restored if the child does not start
        workspaces.refund(db, workspace["_id"], run_id)
        raise HTTPException(
            status_code=503,
            detail="The investigation did not start. The tokens were returned.",
        ) from exc
    pid = getattr(child, "pid", None)
    if isinstance(pid, int) and pid > 1:
        db.usage.update_one({"_id": run_id}, {"$set": {"pid": pid}})
    return ResearchAccepted(research_id=run_id, status="accepted", tokens_charged=charged)


@router.post("/research/brief", response_model=BriefOut)
async def research_brief(
    body: BriefIn,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> BriefOut:
    """Ask one briefing question. This does not search or spend hosted tokens."""
    account = _account(authorization)
    enforce_throttle(request, "brief", account.get("email"))
    try:
        return await brief.discuss(
            body.messages,
            body.limit,
            live.workspace_brief(get_db(), account["_id"]),
        )
    except brief.BriefUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/research/suggestions", response_model=SuggestOut)
async def research_suggestions(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> SuggestOut:
    """Suggest questions for an empty briefing. This does not search or spend hosted tokens."""
    account = _account(authorization)
    enforce_throttle(request, "suggest", account.get("email"))
    return await brief.suggest_topics()


@router.get("/research/chats", response_model=ChatList)
async def list_chats(
    authorization: Annotated[str | None, Header()] = None,
) -> ChatList:
    """Briefings this account can open again."""
    account = _account(authorization)
    return chats.list_chats(get_db(), account["_id"])


@router.post("/research/chats", response_model=ChatOut)
async def begin_chat(
    body: ChatTurnIn,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> ChatOut:
    """Save a new briefing. This does not search or spend hosted tokens."""
    account = _account(authorization)
    enforce_throttle(request, "brief", account.get("email"))
    try:
        return await chats.begin(get_db(), account["_id"], body.content, body.limit)
    except brief.BriefUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/research/chats/{chat_id}", response_model=ChatOut)
async def read_chat(
    chat_id: str,
    authorization: Annotated[str | None, Header()] = None,
) -> ChatOut:
    """One owned briefing. Another account's chat is not found."""
    account = _account(authorization)
    found = chats.read_chat(get_db(), account["_id"], chat_id)
    if found is None:
        raise HTTPException(status_code=404, detail=f"no chat {chat_id}")
    return found


@router.post("/research/chats/{chat_id}", response_model=ChatOut)
async def continue_saved_chat(
    chat_id: str,
    body: ChatTurnIn,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> ChatOut:
    """Continue a saved briefing. This does not search or spend hosted tokens."""
    account = _account(authorization)
    enforce_throttle(request, "brief", account.get("email"))
    try:
        found = await chats.continue_chat(
            get_db(), account["_id"], chat_id, body.content, body.limit
        )
    except chats.ChatFullError as exc:
        raise HTTPException(
            status_code=422,
            detail="This conversation is full. Start a new question.",
        ) from exc
    except brief.BriefUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if found is None:
        raise HTTPException(status_code=404, detail=f"no chat {chat_id}")
    return found


@router.post("/research/chats/{chat_id}/research", response_model=ChatOut)
async def attach_chat_research(
    chat_id: str,
    body: ChatResearchIn,
    authorization: Annotated[str | None, Header()] = None,
) -> ChatOut:
    """Record the investigation this briefing started, when the run is owned."""
    account = _account(authorization)
    db = get_db()
    if not chats.attach_run(db, account["_id"], chat_id, body.research_id):
        raise HTTPException(status_code=404, detail=f"no chat {chat_id}")
    found = chats.read_chat(db, account["_id"], chat_id)
    if found is None:
        raise HTTPException(status_code=404, detail=f"no chat {chat_id}")
    return found


@router.post("/research/{research_id}/ask", response_model=AskOut)
async def research_ask(
    research_id: str,
    body: AskIn,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> AskOut:
    """Answer a question about one stage. This does not search or spend hosted tokens."""
    account = _account(authorization)
    enforce_throttle(request, "ask", account.get("email"))
    snapshot = live.read_live(get_db(), account["_id"], research_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail=f"no run {research_id}")
    stage = next((item for item in snapshot.stages if item.name == body.stage), None)
    if stage is None:
        raise HTTPException(status_code=422, detail="Choose a stage on this investigation.")
    reports = [event.sentence for event in snapshot.events if event.stage == body.stage]
    try:
        return await brief.ask_about(
            snapshot.seed,
            stage,
            reports,
            body.messages,
            live.workspace_brief(get_db(), account["_id"]),
            live.progress_brief(snapshot),
        )
    except brief.BriefUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/research/{research_id}/pause", response_model=InvestigationLive)
async def research_pause(
    research_id: str,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> InvestigationLive:
    """Stop the run and save a tar.gz snapshot that resume can continue."""
    account = _account(authorization)
    enforce_throttle(request, "control", account.get("email"))
    try:
        return control.pause_run(get_db(), account["_id"], research_id)
    except control.ControlError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


@router.post("/research/{research_id}/cancel", response_model=InvestigationLive)
async def research_cancel(
    research_id: str,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> InvestigationLive:
    """Stop the run. A cancelled investigation cannot be resumed."""
    account = _account(authorization)
    enforce_throttle(request, "control", account.get("email"))
    try:
        return control.cancel_run(get_db(), account["_id"], research_id)
    except control.ControlError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


@router.post("/research/{research_id}/resume", response_model=InvestigationLive)
async def research_resume(
    research_id: str,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> InvestigationLive:
    """Continue a paused investigation. This does not charge hosted tokens again."""
    account = _account(authorization)
    enforce_throttle(request, "control", account.get("email"))
    try:
        return control.resume_run(get_db(), account["_id"], research_id)
    except control.ControlError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


@router.get("/research/{research_id}/snapshot")
async def research_snapshot(
    research_id: str,
    authorization: Annotated[str | None, Header()] = None,
) -> FileResponse:
    """Download the tar.gz saved when this investigation was paused."""
    account = _account(authorization)
    try:
        path = control.open_snapshot(get_db(), account["_id"], research_id)
    except control.ControlError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    return FileResponse(path, media_type="application/gzip", filename=f"{research_id}.tar.gz")


@router.get("/research", response_model=InvestigationList)
async def list_research(
    authorization: Annotated[str | None, Header()] = None,
) -> InvestigationList:
    """Investigations this workspace has paid to start, newest first."""
    account = _account(authorization)
    return live.list_investigations(get_db(), account["_id"])


@router.get("/research/{research_id}/live", response_model=InvestigationLive)
async def research_live(
    research_id: str,
    authorization: Annotated[str | None, Header()] = None,
) -> InvestigationLive:
    """Stages, events, and the time still expected for one owned investigation."""
    account = _account(authorization)
    found = live.read_live(get_db(), account["_id"], research_id)
    if found is None:
        raise HTTPException(status_code=404, detail=f"no run {research_id}")
    return found


@router.get("/research/{research_id}/events")
async def research_events(
    research_id: str,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    """Server-sent snapshots. Each one is the whole investigation, not a diff."""
    account = _account(authorization)
    db = get_db()
    if live.read_live(db, account["_id"], research_id) is None:
        raise HTTPException(status_code=404, detail=f"no run {research_id}")
    return StreamingResponse(
        live.event_stream(db, account["_id"], research_id, request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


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
