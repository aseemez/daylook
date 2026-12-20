"""Tests for the FastAPI wrapper (build step 9).

Hermetic: ``/health`` runs directly; ``/chat`` uses a fake Root injected via FastAPI's
dependency override, so no model calls. A live end-to-end API test is opt-in below.
"""

from __future__ import annotations

import os
import plistlib

import pytest
from fastapi.testclient import TestClient

from daylook.api.main import app, get_root


def test_index_serves_hourly_journal():
    client = TestClient(app)
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "Hourly timeline" in r.text
    assert "invite" not in r.text.lower()


def test_live_journal_ui_serves_edits_on_refresh(tmp_path, monkeypatch):
    from daylook.api import main

    contents = tmp_path / "Daylook.app" / "Contents"
    contents.mkdir(parents=True)
    ui = tmp_path / "source"
    ui.mkdir()
    (contents / "Info.plist").write_bytes(plistlib.dumps({"DaylookLiveJournalDirectory": str(ui)}))
    with monkeypatch.context() as packaged:
        packaged.setattr(main.sys, "frozen", True, raising=False)
        packaged.setattr(main.sys, "executable", str(contents / "MacOS" / "Daylook"))
        directory = main._live_ui_directory()
    assert directory == ui
    monkeypatch.setattr(main, "_LIVE_UI_DIR", directory)

    client = TestClient(app)
    html = ui / "index.html"
    js = ui / "app.js"
    css = ui / "app.css"
    for version in ("first", "second"):
        html.write_text(f"<h1>{version}</h1>")
        js.write_text(f"const version = '{version}';")
        css.write_text(f"/* {version} */")
        assert client.get("/").text == html.read_text()
        response = client.get("/static/app.js")
        assert response.text == js.read_text()
        assert response.headers["cache-control"] == "no-store"
        assert client.get("/static/app.css").text == css.read_text()

    (ui / "notes.txt").write_text("Private file")
    assert client.get("/static/notes.txt").status_code == 404
    js.unlink()
    js.symlink_to(ui / "notes.txt")
    assert client.get("/static/app.js").text == (main._STATIC_DIR / "app.js").read_text()


def test_settings_roundtrip_persists_flags(tmp_path, monkeypatch):
    # The ambient-capture toggles persist to settings.json and read back. Login-item side
    # effects are a no-op here (not a frozen app), which must not fail the request.
    monkeypatch.setenv("DAYLOOK_HOME", str(tmp_path))
    client = TestClient(app)
    assert client.get("/settings").json()["auto_start_capture"] is False
    r = client.post("/settings", json={"auto_start_capture": True, "launch_at_login": True})
    assert r.status_code == 200
    body = r.json()
    assert body["auto_start_capture"] is True and body["launch_at_login"] is True
    # Reloads from disk on a fresh read.
    assert client.get("/settings").json()["auto_start_capture"] is True
    # A partial patch leaves the untouched flag alone.
    client.post("/settings", json={"auto_start_capture": False})
    got = client.get("/settings").json()
    assert got["auto_start_capture"] is False and got["launch_at_login"] is True


def test_health(tmp_path, monkeypatch):
    monkeypatch.setenv("DAYLOOK_HOME", str(tmp_path))
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "model" in body
    assert body["pending_events"] in (0, None)


@pytest.mark.skipif(os.environ.get("RUN_APP_SMOKE") != "1", reason="opt-in: requires permission to bind a local port")
def test_launcher_smoke(tmp_path, monkeypatch):
    """The build gate: --smoke boots the real server and confirms /health, returns 0."""
    monkeypatch.setenv("DAYLOOK_HOME", str(tmp_path))  # never touch the real home
    from daylook import launcher
    assert launcher.main(["--smoke", "--no-browser"]) == 0


def test_journal_backlog_groups_pending_by_date(tmp_path, monkeypatch):
    """The boot-time 'you have unprocessed days' nudge needs pending counts per date."""
    monkeypatch.setenv("DAYLOOK_HOME", str(tmp_path))
    from datetime import datetime
    from daylook.capture_script.mock_generator import generate

    client = TestClient(app)
    assert client.get("/journal/backlog").json() == {"days": [], "total": 0}

    generate(start=datetime(2026, 7, 5, 9, 0, 0))
    generate(start=datetime(2026, 7, 6, 9, 0, 0))
    body = client.get("/journal/backlog").json()
    assert [d["date"] for d in body["days"]] == ["2026-07-05", "2026-07-06"]
    assert body["total"] == sum(d["events"] for d in body["days"]) > 0


def test_foreign_websites_cannot_control_capture():
    c = TestClient(app)
    assert c.post('/capture/start', json={}, headers={'origin': 'https://untrusted.example'}).status_code == 403
    assert c.get('/health', headers={'host': 'untrusted.example'}).status_code == 400
    assert c.get('/health').headers['content-security-policy'].startswith("default-src 'self'")


def test_settings_validation():
    c = TestClient(app)
    assert c.post('/settings', json={'screenshot_retention_days': 0}).status_code == 422
    assert c.post('/capture/start', json={'minutes': -1}).status_code == 422


def test_assets_and_retired_endpoints():
    c = TestClient(app)
    assert c.get('/static/app.js').status_code == 200
    assert c.get('/static/app.css').status_code == 200
    assert c.post('/setup', json={}).status_code == 404
    assert c.post('/chat', json={}).status_code == 404
