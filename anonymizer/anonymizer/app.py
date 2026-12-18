"""FastAPI web app: pages + JSON API + live log stream."""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import config, deps, scanner
from .store import KINDS, get_store, validate_pattern
from .adapters import supported_extensions
from .engine.run import DONE, REVIEW, RUNS, Run, RunConfig

BASE = Path(__file__).parent


def _asset_version() -> str:
    """Changes whenever a CSS/JS file changes, so browsers never use an outdated copy."""
    import hashlib

    h = hashlib.sha1()
    for f in sorted((BASE / "static").iterdir()):
        h.update(f.read_bytes())
    return h.hexdigest()[:10]


ASSET_VERSION = _asset_version()

# The responsibility statement on Home must be accepted every time the app starts
# (kept in memory only, so a restart asks again).
ACCEPTANCE = {"accepted": False, "at": ""}
OPEN_PATHS = ("/home", "/setup", "/instructions", "/static/", "/api/accept")

app = FastAPI(title=config.APP_NAME, version=config.VERSION, docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")

# Only answer requests addressed to this machine (blocks DNS-rebinding tricks).
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def require_app_header(request: Request, call_next):
    """State-changing API calls must carry a custom header. Browsers do not let other
    websites send it to this server, so they cannot start runs or write files."""
    from fastapi.responses import JSONResponse

    if request.method == "POST" and request.headers.get("x-anonymizer") != "1":
        return JSONResponse({"detail": "Missing X-Anonymizer header"}, status_code=403)
    path = request.url.path
    if not ACCEPTANCE["accepted"] and path != "/" and not path.startswith(OPEN_PATHS):
        if path.startswith("/api/"):
            return JSONResponse({"detail": "Accept the statement on the Home page first."}, status_code=403)
        return RedirectResponse("/home", status_code=303)
    response = await call_next(request)
    # Pages and data are always fetched fresh; scripts/styles are versioned in their URL.
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def page(request: Request, name: str, **ctx):
    ctx.update(app_name=config.APP_NAME, version=config.VERSION, active=name, asset_version=ASSET_VERSION,
               accepted=ACCEPTANCE["accepted"])
    return templates.TemplateResponse(request, f"{name}.html", ctx)


def get_run(run_id: str) -> Run:
    run = RUNS.get(run_id)
    if run is None:
        raise HTTPException(404, "Run not found (runs are kept until the app is restarted)")
    return run


# ---------------------------------------------------------------- pages
@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/home" if not ACCEPTANCE["accepted"] else "/new")


@app.get("/home", response_class=HTMLResponse)
def home_page(request: Request):
    return page(request, "home", components=deps.components(), acceptance=ACCEPTANCE,
                formats=supported_extensions())


class AcceptIn(BaseModel):
    accepted: bool


@app.post("/api/accept")
def accept(body: AcceptIn):
    if not body.accepted:
        raise HTTPException(400, "Tick the box to accept the statement.")
    import time

    ACCEPTANCE.update(accepted=True, at=time.strftime("%H:%M"))
    return {"accepted": True}


@app.get("/new", response_class=HTMLResponse)
def new_run_page(request: Request):
    from .engine.analyzer import installed_models

    models = installed_models()
    return page(
        request, "new",
        entities=config.ENTITY_CATALOG, hidden=config.HIDDEN_DATA_OPTIONS,
        modes=config.REPLACEMENT_MODES, conflicts=config.CONFLICT_POLICIES,
        languages=[(c, config.LANGUAGE_NAMES[c], models.get(c)) for c in config.MODEL_CANDIDATES],
        threshold=config.DEFAULT_THRESHOLD, extensions=supported_extensions(),
        home=str(Path.home()), prefix=config.OUTPUT_PREFIX, saved=get_store().summary(),
    )


@app.get("/runs", response_class=HTMLResponse)
def runs_page(request: Request):
    runs = sorted(RUNS.values(), key=lambda r: r.created, reverse=True)
    return page(request, "runs", runs=runs)


@app.get("/runs/{run_id}", response_class=HTMLResponse)
def run_page(request: Request, run_id: str):
    return page(request, "run", run=get_run(run_id))


@app.get("/runs/{run_id}/review", response_class=HTMLResponse)
def review_page(request: Request, run_id: str):
    run = get_run(run_id)
    return page(request, "review", run=run, modes=config.REPLACEMENT_MODES,
                entities=config.ENTITY_CATALOG)


@app.get("/setup", response_class=HTMLResponse)
def setup_page(request: Request):
    return page(request, "setup", check=deps.check_all())


@app.get("/lists", response_class=HTMLResponse)
def lists_page(request: Request):
    return page(request, "lists", entities=config.ENTITY_CATALOG)


@app.get("/instructions", response_class=HTMLResponse)
def instructions_page(request: Request):
    return page(request, "instructions")


# ---------------------------------------------------------------- API
class RunIn(BaseModel):
    source: str
    target: str
    languages: List[str] = Field(default_factory=lambda: ["en", "nl"])
    entities: List[str]
    threshold: float = config.DEFAULT_THRESHOLD
    default_mode: str = "replaced"
    default_custom: str = ""
    conflict: str = "overwrite"
    hidden_data: Dict[str, bool] = Field(default_factory=dict)
    name_parts: bool = True
    start_state: str = "approve"
    use_saved: bool = True


@app.post("/api/runs")
def create_run(body: RunIn):
    errors = scanner.validate_folders(body.source, body.target)
    if not body.languages:
        errors.append("Select at least one language.")
    if not body.entities:
        errors.append("Select at least one entity type.")
    if body.default_mode not in config.REPLACEMENT_MODES:
        errors.append("Unknown replacement style.")
    if body.conflict not in config.CONFLICT_POLICIES:
        errors.append("Unknown existing-file policy.")
    if errors:
        raise HTTPException(400, " ".join(errors))
    cfg = RunConfig(
        source=body.source, target=body.target, languages=body.languages, entities=body.entities,
        threshold=max(0.0, min(1.0, body.threshold)), default_mode=body.default_mode,
        default_custom=body.default_custom, conflict=body.conflict, hidden_data=body.hidden_data,
        name_parts=body.name_parts,
        start_state=body.start_state if body.start_state in ("approve", "reject", "pending") else "approve",
        use_saved=body.use_saved,
    )
    run = Run(cfg)
    RUNS[run.id] = run
    threading.Thread(target=run.scan_and_analyze, daemon=True).start()
    return {"id": run.id}


@app.get("/api/runs/{run_id}")
def run_status(run_id: str):
    return get_run(run_id).status_view()


@app.get("/api/runs/{run_id}/groups")
def run_groups(run_id: str):
    run = get_run(run_id)
    if run.state not in (REVIEW, DONE):
        raise HTTPException(409, "Analysis not finished yet")
    return run.review_view()


class ManualIn(BaseModel):
    value: str
    entity_type: str = "PERSON"


@app.post("/api/runs/{run_id}/manual")
def add_manual(run_id: str, body: ManualIn):
    run = get_run(run_id)
    if run.state != REVIEW:
        raise HTTPException(409, "Entities can only be added during review")
    added = run.add_manual(body.value, body.entity_type.strip().upper() or "PERSON")
    return {"added": added}


class DecisionsIn(BaseModel):
    groups: List[Dict]
    excluded: List[str] = Field(default_factory=list)
    default_mode: Optional[str] = None
    default_custom: Optional[str] = None
    save_only: bool = False


@app.post("/api/runs/{run_id}/decisions")
def save_decisions(run_id: str, body: DecisionsIn):
    run = get_run(run_id)
    if run.state != REVIEW:
        raise HTTPException(409, "This run is not waiting for review")
    if body.default_mode in config.REPLACEMENT_MODES:
        run.config.default_mode = body.default_mode
    if body.default_custom is not None:
        run.config.default_custom = body.default_custom
    run.set_decisions(body.groups, body.excluded)
    if body.save_only:
        return {"saved": True, "pending": run.pending_count()}
    pending = run.pending_count()
    if pending:
        raise HTTPException(400, f"{pending} values still need a decision (approve or reject).")
    threading.Thread(target=run.apply, daemon=True).start()
    return {"started": True}


@app.get("/api/runs/{run_id}/report")
def download_report(run_id: str):
    run = get_run(run_id)
    if not run.report_dir:
        raise HTTPException(404, "No report yet")
    path = run.report_dir / f"run_{run.created}.csv"
    return FileResponse(path, filename=path.name, media_type="text/csv")


@app.get("/api/runs/{run_id}/events")
async def run_events(run_id: str, request: Request):
    """Server-Sent Events: log lines + state changes."""
    run = get_run(run_id)

    async def stream():
        index, last_status = 0, None
        while True:
            if await request.is_disconnected():
                break
            for entry in run.log.since(index):
                index = entry["i"] + 1
                yield f"data: {json.dumps({'type': 'log', **entry})}\n\n"
            status = run.status_view()
            if status != last_status:
                last_status = status
                yield f"data: {json.dumps({'type': 'state', **status})}\n\n"
            await asyncio.sleep(0.4)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@app.get("/api/dirs")
def list_dirs(path: Optional[str] = None):
    """Folder browser for the New run page (folders only)."""
    p = Path(path).expanduser() if path else Path.home()
    try:
        p = p.resolve()
        children = sorted(
            (c for c in p.iterdir() if c.is_dir() and not c.name.startswith(".")),
            key=lambda c: c.name.casefold(),
        )
    except (OSError, PermissionError) as exc:
        raise HTTPException(400, f"Cannot open folder: {exc}")
    return {
        "path": str(p),
        "parent": str(p.parent) if p.parent != p else None,
        "dirs": [{"name": c.name, "path": str(c)} for c in children],
    }


# ---------------------------------------------------------------- saved lists, rules, learning
class EntryIn(BaseModel):
    kind: str
    value: str
    type: str = "*"


class ImportIn(BaseModel):
    kind: str
    text: str = Field(max_length=5_000_000)
    default_type: str = "*"


class KindIn(BaseModel):
    kind: str


class RuleIn(BaseModel):
    name: str = ""
    pattern: str
    type: str = "CUSTOM"
    action: str = "replace"
    case_insensitive: bool = False


class RuleChange(BaseModel):
    id: str
    enabled: Optional[bool] = None
    delete: bool = False


class RuleTest(BaseModel):
    pattern: str
    case_insensitive: bool = False
    text: str = Field(default="", max_length=20_000)


class ThresholdIn(BaseModel):
    type: str
    value: Optional[float] = None


def _kind(kind: str) -> str:
    if kind not in KINDS:
        raise HTTPException(400, "kind must be 'allow' or 'deny'")
    return kind


@app.get("/api/lists")
def get_lists():
    store = get_store()
    store.reload()
    return store.as_json()


@app.post("/api/lists/add")
def add_entry(body: EntryIn):
    added = get_store().add(_kind(body.kind), body.value, body.type)
    return {"added": added}


@app.post("/api/lists/remove")
def remove_entry(body: EntryIn):
    return {"removed": get_store().remove(_kind(body.kind), body.value, body.type)}


@app.post("/api/lists/clear")
def clear_list(body: KindIn):
    get_store().clear(_kind(body.kind))
    return {"cleared": True}


@app.post("/api/lists/import")
def import_list(body: ImportIn):
    added, skipped = get_store().import_csv(_kind(body.kind), body.text, body.default_type)
    return {"added": added, "skipped": skipped}


@app.get("/api/lists/export")
def export_list(kind: str):
    name = {"deny": "always-replace", "allow": "never-replace"}[_kind(kind)]
    return Response(get_store().export_csv(kind), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@app.post("/api/rules")
def add_rule(body: RuleIn):
    try:
        rule = get_store().add_rule(body.name, body.pattern, body.type, body.action, body.case_insensitive)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"id": rule.id}


@app.post("/api/rules/change")
def change_rule(body: RuleChange):
    get_store().set_rule(body.id, enabled=body.enabled, delete=body.delete)
    return {"ok": True}


@app.post("/api/rules/test")
def test_rule(body: RuleTest):
    try:
        rx = validate_pattern(body.pattern, body.case_insensitive)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    matches = [{"start": m.start(), "end": m.end()} for m in rx.finditer(body.text) if m.end() > m.start()][:200]
    return {"matches": matches}


@app.post("/api/thresholds")
def set_threshold(body: ThresholdIn):
    get_store().set_threshold(body.type.strip().upper(), body.value)
    return {"ok": True}


@app.post("/api/stats/reset")
def reset_stats():
    get_store().reset_stats()
    return {"ok": True}
