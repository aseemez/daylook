"""Local HTTP interface for the journal, capture controls, and settings."""

from __future__ import annotations

import os
import plistlib
import sys
import threading
from datetime import datetime
from datetime import timedelta
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from daylook import config, settings
from daylook.agents.capture import CaptureAgent
from daylook.agents.memory import MemoryAgent
from daylook.agents.root import RootAgent

# Resolved relative to this module so it works both from a normal install and
# from a frozen (PyInstaller) bundle, where package data sits next to the .pyc.
_STATIC_DIR = Path(__file__).parent / "static"
_JOURNAL_FILES = {
    "index.html": "text/html",
    "app.js": "text/javascript",
    "app.css": "text/css",
    "favicon.png": "image/png",
}


def _live_ui_directory() -> Path | None:
    if not getattr(sys, "frozen", False):
        return None
    info = Path(sys.executable).parent.parent / "Info.plist"
    try:
        with info.open("rb") as file:
            metadata = plistlib.load(file)
    except (OSError, ValueError, plistlib.InvalidFileException):
        return None
    directory = metadata.get("DaylookLiveJournalDirectory") if isinstance(metadata, dict) else None
    return Path(directory) if isinstance(directory, str) and Path(directory).is_absolute() else None


_LIVE_UI_DIR = _live_ui_directory()


def _journal_file(name: str) -> FileResponse:
    media_type = _JOURNAL_FILES.get(name)
    if media_type is None:
        raise HTTPException(status_code=404)
    if _LIVE_UI_DIR is not None:
        source = _LIVE_UI_DIR / name
        if not source.is_symlink() and source.is_file():
            return FileResponse(source, media_type=media_type)
    return FileResponse(_STATIC_DIR / name, media_type=media_type)


@asynccontextmanager
async def lifespan(app):
    _start_auto_journal()
    yield
    _stop_auto_journal()


app = FastAPI(title="Daylook", version="0.2.0", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def local_origin_only(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and origin != f"{request.url.scheme}://{request.headers.get('host')}":
        return JSONResponse({"detail": "Only the local Daylook window can make this request."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    response.headers["Cache-Control"] = "no-store"
    return response

_root: RootAgent | None = None
_root_lock = threading.Lock()


def get_root() -> RootAgent:
    """Lazily build a single Root Agent so ADK session state persists across requests."""
    global _root
    with _root_lock:
        if _root is None:
            _root = RootAgent()
    return _root


def get_memory() -> MemoryAgent:
    """Lazy Memory handle for the journal endpoints (reads + manual calendar edits).

    Deliberately separate from the Root Agent: the journal pane just needs to read stored days
    and apply hand edits (no model, no chat session), so it should not spin up the whole
    orchestration graph. Same clean Memory interface, so this stays true if Memory is ever split
    into its own service.
    """
    memory = MemoryAgent()
    try:
        yield memory
    finally:
        memory.close()


# Background processing. One pass every 30s; 0 disables it for isolated tests.
AUTO_JOURNAL_SECONDS = int(os.environ.get("DAYLOOK_AUTO_JOURNAL_SECONDS", "30"))
SCREENTIME_SYNC_SECONDS = int(os.environ.get("DAYLOOK_SCREENTIME_SYNC_SECONDS", "300"))
_auto_journal_stop = threading.Event()
_auto_journal_thread: threading.Thread | None = None
_processing = {"running": False, "last_updated": None, "error": None}
_screentime = {"available": None, "imported": 0, "days": [], "devices": [], "gaps_by_day": {}, "last_synced": None, "error": None}
_last_screentime_at = 0.0
_update_lock = threading.Lock()
_screentime_lock = threading.Lock()


def _sync_screentime_once(force: bool = False) -> dict:
    """Import synced iPhone/iPad Screen Time rows if Full Disk Access is granted. Never raises."""
    global _last_screentime_at
    import time as _time
    now = _time.monotonic()
    if not force and _last_screentime_at and (now - _last_screentime_at) < SCREENTIME_SYNC_SECONDS:
        return dict(_screentime)
    if not _screentime_lock.acquire(blocking=force):
        return dict(_screentime)
    try:
        from daylook.capture_script.screentime_import import import_screentime
        memory = MemoryAgent()
        try:
            result = import_screentime(memory)
        finally:
            memory.close()
        _last_screentime_at = _time.monotonic()
        _screentime.update(
            available=result.get("available"),
            imported=result.get("imported", 0),
            days=result.get("days", []),
            devices=result.get("devices", []),
            gaps_by_day=result.get("gaps_by_day", {}),
            last_synced=datetime.now().isoformat(timespec="seconds"),
            error=result.get("error"),
        )
        return dict(_screentime)
    except Exception as e:
        _screentime["error"] = str(e)[:200]
        return dict(_screentime)
    finally:
        _screentime_lock.release()


def _auto_journal_once() -> None:
    """Process pending observations locally; retain events if persistence fails.

    Builds its own MemoryAgent/Pipeline (own SQLite connection) — this runs on a thread, and
    sharing the request handlers' connection would race them. Never raises: a failed pass
    (offline, model timeout) leaves events pending and simply tries again next tick.
    """
    from daylook.observability import observe
    from daylook.pipeline import Pipeline

    if not _update_lock.acquire(blocking=False):
        return
    try:
        if CaptureAgent().pending_count() == 0:
            return
        _processing.update(running=True, error=None)
        memory = MemoryAgent()
        try:
            with observe("pipeline", "auto_journal") as rec:
                result = Pipeline(memory).process_day()
                rec["output"] = f"journaled {result.get('date') or 'nothing'}"
                _processing["last_updated"] = datetime.now().isoformat()
        finally:
            memory.close()
    except Exception as e:
        _processing["error"] = str(e)[:200]
        with observe("pipeline", "auto_journal_error", str(e)[:120]):
            pass
    finally:
        _processing["running"] = False
        _update_lock.release()
        _prune_processed()


def _prune_processed() -> None:
    """Age out raw event files (screenshots!) from processed/ past the retention window.

    Long-session hygiene: a >10h/day user writes ~250 MB of screenshots a day, and keeping
    them forever is both a disk leak and a privacy liability. The journal itself (SQLite,
    including source_event_ids) is never touched — only the raw JPEG/JSON pairs age out.
    Best-effort by design: a locked file just waits for the next pass.
    """
    days = settings.load().get("screenshot_retention_days", 7)
    if days <= 0:
        return
    import time
    cutoff = time.time() - days * 86400
    try:
        for f in config.processed_dir().iterdir():
            try:
                if f.is_file() and f.stat().st_mtime < cutoff:
                    f.unlink()
            except OSError:
                continue
    except OSError:
        pass


def _auto_journal_loop() -> None:
    if _auto_journal_stop.wait(10):  # quick boot catch-up, unless shutting down
        return
    _auto_journal_once()
    _sync_screentime_once(force=True)
    while not _auto_journal_stop.wait(AUTO_JOURNAL_SECONDS):
        _auto_journal_once()
        _sync_screentime_once(force=False)


def _start_auto_journal() -> None:
    global _auto_journal_thread
    if int(os.environ.get("DAYLOOK_AUTO_JOURNAL_SECONDS", AUTO_JOURNAL_SECONDS)) <= 0 or (
        _auto_journal_thread is not None and _auto_journal_thread.is_alive()
    ):
        return
    _auto_journal_stop.clear()
    _auto_journal_thread = threading.Thread(
        target=_auto_journal_loop, name="daylook-auto-journal", daemon=True
    )
    _auto_journal_thread.start()


def _stop_auto_journal() -> None:
    _auto_journal_stop.set()
    if _root is not None:
        _root.stop_capture_process()


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return _journal_file("index.html")


@app.get("/static/{name}", include_in_schema=False)
def journal_asset(name: str) -> FileResponse:
    return _journal_file(name)


class SettingsPatch(BaseModel):
    """Ambient-capture preferences (Phase 1). Any omitted field is left unchanged."""
    auto_start_capture: bool | None = None
    launch_at_login: bool | None = None
    local_model_enabled: bool | None = None
    excluded_apps: list[str] | None = Field(default=None, max_length=100)
    screenshot_retention_days: int | None = Field(default=None, ge=1, le=30)
    idle_pause_minutes: int | None = Field(default=None, ge=0, le=120)


@app.get("/settings")
def get_settings() -> dict:
    """The ambient-capture toggles for the Settings UI / menubar."""
    d = settings.load()
    return {
        "auto_start_capture": bool(d.get("auto_start_capture")),
        "launch_at_login": bool(d.get("launch_at_login")),
        "local_model_enabled": bool(d.get("local_model_enabled")),
        "excluded_apps": d.get("excluded_apps", []),
        "screenshot_retention_days": d.get("screenshot_retention_days", 7),
        "idle_pause_minutes": int(d.get("idle_pause_minutes", 0)),
    }


@app.post("/settings")
def post_settings(req: SettingsPatch) -> dict:
    """Persist the ambient toggles and apply side effects.

    ``launch_at_login`` is pushed to the OS immediately (login-item register/unregister);
    ``auto_start_capture`` is only read at the next launch, so it just persists here.
    """
    patch: dict = {}
    if req.auto_start_capture is not None:
        patch["auto_start_capture"] = bool(req.auto_start_capture)
    if req.launch_at_login is not None:
        patch["launch_at_login"] = bool(req.launch_at_login)
    for key in ("local_model_enabled", "excluded_apps", "screenshot_retention_days", "idle_pause_minutes"):
        value = getattr(req, key)
        if value is not None:
            patch[key] = value
    data = settings.save(patch)
    login_applied = None
    if req.launch_at_login is not None:
        from daylook import loginitem
        login_applied = loginitem.set_login_item(bool(req.launch_at_login))
    return {
        "auto_start_capture": bool(data.get("auto_start_capture")),
        "launch_at_login": bool(data.get("launch_at_login")),
        "login_item_applied": login_applied,
        "local_model_enabled": bool(data.get("local_model_enabled")),
        "excluded_apps": data.get("excluded_apps", []),
        "screenshot_retention_days": data.get("screenshot_retention_days", 7),
        "idle_pause_minutes": int(data.get("idle_pause_minutes", 0)),
    }


@app.get("/journal/backlog")
def journal_backlog() -> dict:
    """Pending capture events grouped by calendar date — the 'you have unprocessed days'
    signal. A backlog builds up whenever capture ran but processing didn't (the app was
    quit, updated, or the user just never asked); it used to sit invisible until a chat
    happened to trigger the pipeline. The UI calls this once at boot and nudges the user
    when days other than today are waiting."""
    try:
        events = CaptureAgent().read_pending()
    except Exception:
        events = []
    by_date: dict[str, int] = {}
    for e in events:
        d = e.dt.date().isoformat()
        by_date[d] = by_date.get(d, 0) + 1
    return {
        "days": [{"date": d, "events": n} for d, n in sorted(by_date.items())],
        "total": len(events),
    }


@app.get("/journal/dates")
def journal_dates(memory: MemoryAgent = Depends(get_memory)) -> dict:
    """Every date with a journal or hand-added blocks, newest first — the sidebar's day list."""
    return {"dates": sorted(memory.content_dates(), reverse=True)}


@app.get("/journal/{date}")
def journal_day(date: str, memory: MemoryAgent = Depends(get_memory)) -> dict:
    """One day's stored journal for the journal pane: writeup + blocks + distributions.

    Returns 200 with ``writeup: null`` (rather than 404) when the day isn't stored yet, so the
    UI can render an empty-state without treating it as an error.
    """
    day = memory.get_journal(date)
    store = memory.store
    return {
        "date": date,
        "writeup": day.get("writeup") if day else None,
        "created_at": day.get("created_at") if day else None,
        "blocks": store.get_blocks(date),
        "time_by_category": store.time_by_category(date),
        "time_by_app": store.time_by_app(date),
    }


def _valid_date(date: str) -> None:
    try:
        if datetime.strptime(date, "%Y-%m-%d").strftime("%Y-%m-%d") != date:
            raise ValueError()
    except ValueError:
        raise HTTPException(status_code=400, detail="Use a date in YYYY-MM-DD format.")


@app.get("/journal/{date}/hours")
def journal_hours(date: str, device: str = "all", memory: MemoryAgent = Depends(get_memory)) -> dict:
    from daylook.timeline import hourly_timeline
    _valid_date(date)
    day = memory.get_journal(date)
    blocks = memory.get_blocks(date)
    manual_blocks = [b for b in blocks if b.get("manual")]
    raw_gaps = (_screentime.get("gaps_by_day") or {}).get(date, [])
    gaps = []
    for g in raw_gaps:
        if device != "all" and g.get("source") != device:
            continue
        # Hide gaps already recovered by a manual block on that device
        g_start = g.get("start") or ""
        g_end = g.get("next_event") or ""
        covered = any(
            (b.get("source") or "mac") == g.get("source")
            and (b.get("start") or "") < g_end
            and (b.get("end") or "") > g_start
            for b in manual_blocks
        )
        if not covered:
            gaps.append(g)
    return {
        **hourly_timeline(date, blocks, device=device),
        "updated_at": day.get("created_at") if day else None,
        "sync_info": {
            "devices": _screentime.get("devices") or [],
            "gaps": gaps,
            "last_synced": _screentime.get("last_synced"),
        },
    }


@app.get("/screentime/status")
def screentime_status() -> dict:
    return dict(_screentime)


@app.post("/screentime/sync")
def screentime_sync() -> dict:
    return _sync_screentime_once(force=True)


@app.get("/screentime/probe")
def screentime_probe() -> dict:
    from daylook.capture_script.screentime_import import diagnose_screentime
    return diagnose_screentime()


@app.get("/journal/{date}/export")
def export_day(date: str, memory: MemoryAgent = Depends(get_memory)):
    import csv
    import io
    _valid_date(date)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Start", "End", "Task", "Category", "App", "Seconds", "Detail"])
    def cell(value):
        text = str(value or "")
        return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text
    for b in memory.get_blocks(date):
        writer.writerow([cell(b.get(k)) for k in ("start", "end", "label", "category", "app_name", "duration_seconds", "detail")])
    return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="daylook-{date}.csv"'})


@app.post("/process")
def process_now():
    if _processing["running"]:
        return {"busy": True}
    _auto_journal_once()
    _sync_screentime_once(force=True)
    if _processing["error"]:
        raise HTTPException(status_code=500, detail=_processing["error"])
    return dict(_processing)


@app.get("/model/status")
def model_status():
    from daylook.local_model import status
    return status()


@app.post("/model/download")
def model_download():
    from daylook.local_model import download
    try:
        return download()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:200])


class BlockIn(BaseModel):
    """One journal entry, with local clock times on its selected date."""
    start: str = Field(max_length=8)
    end: str = Field(max_length=8)
    label: str = Field(max_length=180)
    detail: str | None = None
    category: str | None = None
    app_name: str | None = None
    source: str | None = Field(default=None, max_length=32)


class BlockPatch(BaseModel):
    start: str | None = None
    end: str | None = None
    label: str | None = None
    detail: str | None = None
    category: str | None = None
    app_name: str | None = None


def _resolve_times(date: str, start: str, end: str) -> tuple[str, str, int]:
    """Accept clock times with optional seconds and 24:00 as the end of the day."""
    try:
        day_start = datetime.strptime(date, "%Y-%m-%d")

        def clock(value: str) -> datetime:
            fmt = "%H:%M:%S" if value.count(":") == 2 else "%H:%M"
            time = datetime.strptime(value, fmt).time()
            return datetime.combine(day_start.date(), time)

        s = clock(start)
        e = day_start + timedelta(days=1) if end in ("24:00", "24:00:00") else clock(end)
    except ValueError:
        raise HTTPException(status_code=400, detail="Use 24-hour times such as 09:15 or 09:15:12.")
    dur = int((e - s).total_seconds())
    if dur <= 0:
        raise HTTPException(status_code=400, detail="End time must be after start time.")
    return s.isoformat(timespec="seconds"), e.isoformat(timespec="seconds"), dur


@app.post("/journal/{date}/blocks")
def add_block(date: str, req: BlockIn, memory: MemoryAgent = Depends(get_memory)) -> dict:
    """Add a manual activity to a day's calendar (e.g. an offline meeting)."""
    start, end, dur = _resolve_times(date, req.start, req.end)
    block = memory.add_block(
        date=date, start=start, end=end, label=req.label.strip() or "Activity",
        app_name=(req.app_name or "").strip(), category=(req.category or "other"),
        duration_seconds=dur, detail=(req.detail or "").strip(),
        source=(req.source or "mac").strip() or "mac",
    )
    return {"block": block}


@app.patch("/journal/{date}/blocks/{block_id}")
def edit_block(
    date: str, block_id: int, req: BlockPatch, memory: MemoryAgent = Depends(get_memory)
) -> dict:
    """Edit one block (label/category/times). Works on both manual and captured blocks."""
    existing = memory.store.get_block(block_id)
    if not existing or existing["date"] != date:
        raise HTTPException(status_code=404, detail="No such block on this day.")
    fields: dict = {}
    if req.label is not None:
        fields["label"] = req.label.strip() or existing["label"]
    if req.detail is not None:
        fields["detail"] = req.detail.strip()
    if req.category is not None:
        fields["category"] = req.category
    if req.app_name is not None:
        fields["app_name"] = req.app_name.strip()
    if req.start is not None or req.end is not None:
        start = req.start if req.start is not None else existing["start"][11:19]
        old_end = "24:00" if existing["end"][:10] != date else existing["end"][11:19]
        end = req.end if req.end is not None else old_end
        fields["start"], fields["end"], fields["duration_seconds"] = _resolve_times(date, start, end)
    block = memory.update_block(block_id, **fields)
    return {"block": block}


class Reclassify(BaseModel):
    ids: list[int]
    category: str


@app.post("/journal/{date}/reclassify")
def reclassify(date: str, req: Reclassify, memory: MemoryAgent = Depends(get_memory)) -> dict:
    """Correct the AI's productivity guess for a whole band: set several blocks' category at once
    (the lane, and thus the colour and focus-scoring, follows from category). Lets the user say
    'that was actually work / that was social' in one tap."""
    updated = 0
    for bid in req.ids:
        b = memory.store.get_block(bid)
        if b and b["date"] == date:
            memory.store.update_block(bid, category=req.category)
            updated += 1
    return {"updated": updated}


@app.delete("/journal/{date}/blocks/{block_id}")
def remove_block(date: str, block_id: int, memory: MemoryAgent = Depends(get_memory)) -> dict:
    existing = memory.store.get_block(block_id)
    if not existing or existing["date"] != date:
        raise HTTPException(status_code=404, detail="No such block on this day.")
    memory.delete_block(block_id)
    return {"deleted": block_id}


class CaptureStart(BaseModel):
    minutes: int = Field(default=0, ge=0, le=1440)


@app.get("/capture/status")
def capture_status(root: RootAgent = Depends(get_root)) -> dict:
    """Is screen capture running, and for how long — drives the always-visible recording pill."""
    return root.capture_status()


@app.post("/capture/start")
def capture_start(req: CaptureStart, root: RootAgent = Depends(get_root)) -> dict:
    """Begin REAL screen capture. This is an explicit, user-initiated consent action (the user
    clicked Start), the same gate as the chat 'start tracking' command."""
    return root.start_capture_process(minutes=req.minutes)


@app.post("/capture/stop")
def capture_stop(root: RootAgent = Depends(get_root)) -> dict:
    """Stop screen capture. Always available so the user can halt recording in one click."""
    return root.stop_capture_process()


@app.post("/capture/pause")
def capture_pause(root: RootAgent = Depends(get_root)) -> dict:
    """Hold recording without ending the session — nothing is captured until resume."""
    return root.pause_capture_process()


@app.post("/capture/resume")
def capture_resume(root: RootAgent = Depends(get_root)) -> dict:
    """Resume a paused recording."""
    return root.resume_capture_process()


@app.get("/health")
def health() -> dict:
    try:
        pending = CaptureAgent().pending_count()
    except Exception:
        pending = None
    from daylook.local_analysis import ocr_status
    return {
        "status": "ok",
        "app": "daylook",
        "mode": "local",
        "model_configured": True,
        "model": "local",
        "pending_events": pending,
        "processing": dict(_processing),
        "ocr": ocr_status(),
    }
