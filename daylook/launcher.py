"""Mac menu-bar application and loopback-only journal server."""

from __future__ import annotations

import argparse
import fcntl
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

from daylook import config, settings

DEFAULT_PORT = 8642
HOST = "127.0.0.1"
_INSTANCE_LOCK_FILE = None


def _acquire_instance_lock() -> bool:
    """Hold an OS advisory lock so only one Daylook process runs per DAYLOOK_HOME."""
    global _INSTANCE_LOCK_FILE
    config.home().mkdir(parents=True, exist_ok=True)
    lock_path = config.home() / "daylook.lock"
    f = lock_path.open("a+")
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return False
    f.seek(0)
    f.truncate()
    f.write(str(os.getpid()))
    f.flush()
    _INSTANCE_LOCK_FILE = f
    return True


def _port_file():
    return config.home() / "server.port"


def _read_running_port(default_port: int) -> int:
    try:
        val = int(_port_file().read_text().strip())
        if 1 <= val <= 65535:
            return val
    except (OSError, ValueError):
        pass
    return default_port


def _write_running_port(port: int) -> None:
    try:
        config.home().mkdir(parents=True, exist_ok=True)
        _port_file().write_text(str(port))
    except OSError:
        pass


def _pick_port(preferred: int) -> int:
    """Return ``preferred`` if we can bind it, else an OS-assigned free port."""
    for candidate in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((HOST, candidate))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("could not find a free port to bind")


def _health_ok(port: int, timeout: float = 1.0) -> bool:
    import json
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://{HOST}:{port}/health", timeout=timeout) as r:
            return r.status == 200 and json.load(r).get("app") == "daylook"
    except Exception:
        return False


def _open_when_ready(port: int, tries: int = 100) -> None:
    """Poll /health, then open the browser once. Runs in a daemon thread."""
    for _ in range(tries):
        if _health_ok(port):
            webbrowser.open(f"http://{HOST}:{port}/")
            return
        time.sleep(0.1)


def _run_server(port: int, *, blocking: bool):
    """Build a uvicorn server for the FastAPI app. Blocking (foreground) or a started thread."""
    import uvicorn

    cfg = uvicorn.Config(
        "daylook.api.main:app", host=HOST, port=port, log_level="warning"
    )
    server = uvicorn.Server(cfg)
    if blocking:
        server.run()
        return None
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    return server, thread


def _run_gui(port: int) -> int:
    """Frozen-app mode: a menubar background app (Phase 1).

    Runs the local server on a daemon thread and an AppKit event loop on the main thread. That
    loop is what makes Daylook an ambient app rather than a one-shot server:

      * a **menubar `NSStatusItem`** (status glyph + Pause/Resume, Open journal, Settings, Quit)
        is the always-there control surface — no Dock icon (LSUIElement / accessory policy),
        no browser tab popping up at login;
      * **reopen** (double-clicking the app while it's already running, or ``open -a``) opens
        the journal in the browser instead of doing nothing;
      * **system sleep/wake** notifications pause capture while the Mac sleeps and resume on
        wake (zero events, zero tokens during sleep — Phase 2);
      * **auto-start**: if the user enabled it, capture begins as soon as the server is healthy.

    Everything talks to the *same* in-process ``RootAgent`` the server uses (``get_root()`` is a
    module singleton), so the menubar and the web UI never diverge. Best-effort throughout: the
    caller wraps this in try/except and falls back to a plain blocking server if AppKit is
    unavailable, so a menubar failure can never leave the user with no app.
    """
    import webbrowser as wb

    from AppKit import (  # type: ignore
        NSApplication, NSApplicationActivationPolicyAccessory, NSMenu, NSMenuItem,
        NSStatusBar, NSVariableStatusItemLength, NSWorkspace,
        NSWorkspaceWillSleepNotification, NSWorkspaceDidWakeNotification,
    )
    from Foundation import NSObject, NSTimer  # type: ignore

    _run_server(port, blocking=False)
    url = f"http://{HOST}:{port}/"

    from daylook.api.main import get_root

    class _MenuBar(NSObject):  # noqa: N801 - ObjC naming
        # --- app delegate: reopen opens the journal ---
        def applicationShouldHandleReopen_hasVisibleWindows_(self, sender, flag):  # noqa: N802
            wb.open(url)
            return False

        # --- menu actions ---
        def openJournal_(self, sender):  # noqa: N802
            wb.open(url)

        def openSettings_(self, sender):  # noqa: N802
            wb.open(url + "?settings=1")

        def stopTracking_(self, sender):  # noqa: N802
            get_root().stop_capture_process()
            self.refresh_(None)

        def togglePause_(self, sender):  # noqa: N802
            try:
                root = get_root()
                st = root.capture_status()
                if not st.get("running"):
                    root.start_capture_process()
                elif st.get("paused"):
                    root.resume_capture_process()
                else:
                    root.pause_capture_process()
            except Exception:
                pass
            self.refresh_(None)

        def quitApp_(self, sender):  # noqa: N802
            NSApplication.sharedApplication().terminate_(sender)

        # --- system sleep/wake -> capture pause/resume (Phase 2) ---
        def onSleep_(self, note):  # noqa: N802
            try:
                get_root().system_sleep()
            except Exception:
                pass

        def onWake_(self, note):  # noqa: N802
            try:
                get_root().system_wake()
            except Exception:
                pass

        # --- periodic status refresh (glyph + pause label mirror /capture/status) ---
        def refresh_(self, timer):  # noqa: N802
            try:
                st = get_root().capture_status()
            except Exception:
                st = {}
            health = st.get("health") or {}
            running, paused = st.get("running"), st.get("paused")
            asleep = (st.get("system_sleep") or st.get("screen_off") or st.get("auto_paused")
                      or health.get("state") in {"excluded", "no_window"})
            if not running:
                glyph, pause_label, status_line = "○", "Start tracking", "Status: Not recording"
            elif paused:
                glyph, pause_label, status_line = "❚❚", "Resume tracking", "Status: Paused"
            elif asleep:
                glyph, pause_label = "◐", "Pause tracking"
                state_name = health.get("state") or "paused"
                status_line = f"Status: Auto-paused ({state_name.replace('_', ' ')})"
            else:
                glyph, pause_label = "●", "Pause tracking"
                cur = health.get("current_app") or ""
                status_line = f"Recording: {cur}" if cur else "Status: Recording"
            try:
                self.statusItem.button().setTitle_(f"{glyph} Daylook")
                self.pauseItem.setTitle_(pause_label)
                if hasattr(self, "statusMenuItem"):
                    self.statusMenuItem.setTitle_(status_line)
            except Exception:
                pass

    app = NSApplication.sharedApplication()
    try:
        app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)  # menubar-only, no Dock
    except Exception:
        pass
    delegate = _MenuBar.alloc().init()  # kept alive by this frame for the app's lifetime
    app.setDelegate_(delegate)

    # Build the menubar item + menu.
    status_item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
    status_item.button().setTitle_("● Daylook")

    def _mi(title, action, key=""):
        it = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
        it.setTarget_(delegate)
        return it

    menu = NSMenu.alloc().init()
    status_menu_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("Status: Starting…", None, "")
    status_menu_item.setEnabled_(False)
    menu.addItem_(status_menu_item)
    menu.addItem_(NSMenuItem.separatorItem())
    pause_item = _mi("Pause tracking", "togglePause:")
    menu.addItem_(pause_item)
    menu.addItem_(_mi("Stop tracking", "stopTracking:"))
    menu.addItem_(_mi("Open journal", "openJournal:"))
    menu.addItem_(_mi("Settings", "openSettings:"))
    menu.addItem_(NSMenuItem.separatorItem())
    menu.addItem_(_mi("Quit Daylook", "quitApp:", "q"))
    status_item.setMenu_(menu)
    delegate.statusItem = status_item  # pyobjc lets us stash Python attrs on the instance
    delegate.pauseItem = pause_item
    delegate.statusMenuItem = status_menu_item

    # Sleep/wake observers (workspace notification center, not the default one).
    wsnc = NSWorkspace.sharedWorkspace().notificationCenter()
    wsnc.addObserver_selector_name_object_(delegate, "onSleep:", NSWorkspaceWillSleepNotification, None)
    wsnc.addObserver_selector_name_object_(delegate, "onWake:", NSWorkspaceDidWakeNotification, None)

    # Auto-start capture once the server answers, if the user opted in. On a bg thread so the
    # main thread reaches app.run() (which drives the menubar) without waiting.
    def _autostart_when_ready():
        for _ in range(100):
            if _health_ok(port):
                break
            time.sleep(0.1)
        try:
            if settings.load().get("auto_start_capture"):
                get_root().start_capture_process()
        except Exception:
            pass
        try:
            delegate.performSelectorOnMainThread_withObject_waitUntilDone_("refresh:", None, False)
        except Exception:
            pass

    threading.Thread(target=_autostart_when_ready, daemon=True).start()

    # Live status glyph.
    NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        3.0, delegate, "refresh:", None, True)

    app.run()
    return 0


def _smoke(port: int) -> int:
    """Boot the server, confirm /health, tear down. Returns a process exit code."""
    server, thread = _run_server(port, blocking=False)
    try:
        for _ in range(100):
            if getattr(server, "started", False) and _health_ok(port):
                print(f"smoke: OK — server healthy on {HOST}:{port}")
                return 0
            time.sleep(0.1)
        print("smoke: FAILED — server did not become healthy", file=sys.stderr)
        return 1
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def _self_test() -> int:
    """Exercise the packaged local pipeline without a server, screen, or network."""
    import tempfile
    from pathlib import Path
    previous_home = os.environ.get("DAYLOOK_HOME")
    try:
        with tempfile.TemporaryDirectory(prefix="daylook-self-test-") as temporary:
            os.environ["DAYLOOK_HOME"] = temporary
            from daylook import config
            from daylook.events import CaptureEvent
            from daylook.agents.memory import MemoryAgent
            from daylook.pipeline import Pipeline
            from daylook.timeline import hourly_timeline
            from daylook.api.main import _STATIC_DIR
            from daylook.local_analysis import OCR_BINARY
            config.ensure_dirs()
            for second in (0, 12):
                CaptureEvent(f"test_{second}", f"2026-12-03T09:00:{second:02}",
                             "Cursor", "self-test.py").write_sidecar(config.pending_dir())
            memory = MemoryAgent()
            try:
                Pipeline(memory).process_day()
                timeline = hourly_timeline("2026-12-03", memory.get_blocks("2026-12-03"))
                assert timeline["tracked_seconds"] == 24
                assert not list(config.pending_dir().glob("*.json"))
                assert all((_STATIC_DIR / name).is_file() for name in ("index.html", "app.css", "app.js"))
                assert OCR_BINARY.is_file(), "native OCR helper is missing"
            finally:
                memory.close()
        print("self-test: OK — local pipeline, SQLite, hourly accounting, assets, OCR helper presence")
        print("Not tested: live server, screen capture, OCR recognition, model inference")
        return 0
    except Exception as exc:
        print(f"self-test: FAILED — {exc}")
        return 1
    finally:
        if previous_home is None:
            os.environ.pop("DAYLOOK_HOME", None)
        else:
            os.environ["DAYLOOK_HOME"] = previous_home


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="daylook", description="Run the Daylook app.")
    parser.add_argument("--port", type=int, default=os.environ.get("DAYLOOK_PORT", str(DEFAULT_PORT)),
                        help="preferred local port (defaults to DAYLOOK_PORT or 8642)")
    parser.add_argument("--smoke", action="store_true", help="boot, check health, exit (no browser)")
    parser.add_argument("--self-test", action="store_true", help="check the offline pipeline in a temporary profile")
    parser.add_argument("--no-browser", action="store_true", help="don't auto-open the browser")
    args = parser.parse_args(argv)
    if args.self_test:
        return _self_test()

    # A frozen app can't spawn the npx MCP server — force the plain read path always, even
    # before any token is configured (so first-run /health doesn't try to launch npx).
    os.environ["DAYLOOK_USE_MCP"] = "0"

    # Already running? Hold an exclusive OS lock so a second launch never spawns a duplicate
    # process (even if two launches race or the first is on a fallback port).
    if not args.smoke:
        if not _acquire_instance_lock():
            active_port = _read_running_port(args.port)
            if not args.no_browser:
                webbrowser.open(f"http://{HOST}:{active_port}/")
            return 0
        if _health_ok(args.port):
            if not args.no_browser:
                webbrowser.open(f"http://{HOST}:{args.port}/")
            return 0

    port = _pick_port(args.port)

    if args.smoke:
        return _smoke(port)

    _write_running_port(port)

    if not args.no_browser:
        threading.Thread(target=_open_when_ready, args=(port,), daemon=True).start()

    # Packaged app: run the AppKit loop so re-clicking the icon reopens the browser.
    # Dev (`python -m daylook.launcher`) keeps the plain blocking server — Ctrl-C works there,
    # and NSApplication.run in a terminal doesn't.
    if getattr(sys, "frozen", False):
        try:
            return _run_gui(port)
        except Exception:
            pass  # AppKit unavailable/broken — a working server still beats no app at all

    print(f"Daylook running at http://{HOST}:{port}/  (Ctrl-C to stop)")
    _run_server(port, blocking=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
