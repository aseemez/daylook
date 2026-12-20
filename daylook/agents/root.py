"""Thread-safe controls for recording, pause, sleep, and capture health."""
from __future__ import annotations
import threading
import time
from functools import wraps
from pathlib import Path
from daylook import config


def _serialized(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        with self._control_lock:
            return method(self, *args, **kwargs)
    return call


class RootAgent:
    """Capture controller. The name is kept for compatibility with existing integrations."""
    def __init__(self, pending_dir: Path | None = None):
        self.pending_dir = pending_dir
        self._capture_thread = None
        self._capture_stop = None
        self._capture_pause = None
        self._system_pause = threading.Event()
        self._capture_started_at = None
        self._capture_error = None
        self._control_lock = threading.RLock()

    # --- Capture thread lifecycle ---

    def _capture_running(self) -> bool:
        return self._capture_thread is not None and self._capture_thread.is_alive()

    @_serialized
    def start_capture_process(self, minutes: int = 0, dry_run: bool = False) -> dict:
        """Start the real macOS capture loop on a background thread **in this process**.

        **Consent-gated:** unless ``dry_run``, this records the user's actual screen. Events are
        written to ``pending/`` exactly as the terminal command would. ``minutes<=0`` runs until
        :meth:`stop_capture_process` is called; a positive value auto-stops after that long.
        ``dry_run`` detects window switches but takes no screenshots — safe to run without
        capturing screen content (used by the tests). Idempotent: a second start while one is
        already running is a no-op.

        Why in-thread rather than a subprocess: macOS grants Screen Recording per *process
        identity*. The app already holds that grant; a spawned child looks like a brand-new
        capture client to macOS and gets re-prompted every launch. Recording from inside the
        granted app process is what makes the permission stick.
        """
        if self._capture_running():
            return {"status": "already_running"}

        from daylook.capture_script import real_capture

        config.ensure_dirs()
        self._capture_error = None
        stop = threading.Event()
        pause = threading.Event()
        duration = (minutes * 60) if (minutes and minutes > 0) else None

        def _loop() -> None:
            try:
                real_capture.run(
                    pending=self.pending_dir,
                    dry_run=dry_run,
                    duration_seconds=duration,
                    stop_event=stop,
                    pause_event=pause,
                    system_pause_event=self._system_pause,
                )
            except Exception as e:  # never let a capture error take down the app
                self._capture_error = str(e)[:300]
                from daylook.observability import observe
                with observe("root", "capture_error", str(e)[:120]):
                    pass

        self._capture_stop = stop
        self._capture_pause = pause
        self._capture_thread = threading.Thread(target=_loop, name="daylook-capture", daemon=True)
        self._capture_thread.start()
        self._capture_started_at = time.time()
        return {
            "status": "started",
            "minutes": minutes or None,
            "dry_run": dry_run,
            "note": "Screen capture is running in the background. Events land in pending/. "
                    "When done, call stop_capture, then process_today to build the journal.",
        }

    @_serialized
    def stop_capture_process(self) -> dict:
        """Stop the in-process capture thread. Idempotent: ``not_running`` if idle.

        Sets the cooperative stop Event and joins; the loop exits within one poll interval,
        after finishing any in-flight write, so no already-captured event is lost.
        """
        if not self._capture_running():
            self._capture_thread = None
            self._capture_stop = None
            self._capture_pause = None
            self._capture_started_at = None
            return {"status": "not_running"}

        if self._capture_stop is not None:
            self._capture_stop.set()
        self._capture_thread.join(timeout=10)
        if self._capture_thread.is_alive():
            # Preserve the thread so a slow platform call cannot spawn two recorders.
            return {"status": "stopping"}
        self._capture_thread = None
        self._capture_stop = None
        self._capture_pause = None
        self._capture_started_at = None
        return {"status": "stopped"}

    @_serialized
    def pause_capture_process(self) -> dict:
        """Hold recording without ending the session. Nothing is captured while paused; the
        thread (and the OS permission context) stays alive so resume is instant. Idempotent.

        Why not just stop? Stop is fine too — but pause keeps the elapsed-session framing in
        the UI ('Paused' vs a stopped pill that looks like tracking was never on), which is
        what saves a user from thinking they're recording when they aren't (and vice versa)."""
        if not self._capture_running() or self._capture_pause is None:
            return {"status": "not_running"}
        self._capture_pause.set()
        return {"status": "paused"}

    @_serialized
    def resume_capture_process(self) -> dict:
        """Resume a paused recording. The capture loop re-debounces whatever is frontmost, so
        the first post-resume event is a real switch — paused time is never back-credited."""
        if not self._capture_running() or self._capture_pause is None:
            return {"status": "not_running"}
        self._capture_pause.clear()
        return {"status": "recording"}

    def system_sleep(self) -> None:
        """Called by the launcher on ``NSWorkspaceWillSleepNotification``. Suspends capture for
        the duration of the sleep so a sleeping Mac records nothing (no events, no tokens). A
        no-op on the capture loop when idle; the flag simply persists until wake."""
        self._system_pause.set()

    def system_wake(self) -> None:
        """Called by the launcher on ``NSWorkspaceDidWakeNotification``. Clears the OS pause so
        capture resumes on its own — but never touches a deliberate user pause."""
        self._system_pause.clear()

    def capture_status(self) -> dict:
        """Whether a background capture is running, for how long (seconds), and whether it can
        actually SEE the screen (see ``real_capture.write_health`` — a revoked Screen Recording
        grant silently turns capture into wallpaper shots; the UI must be able to warn)."""
        running = self._capture_running()
        elapsed = (
            int(time.time() - self._capture_started_at)
            if running and self._capture_started_at is not None else 0
        )
        from daylook.capture_script.real_capture import read_health
        health = read_health()
        paused = bool(
            running and self._capture_pause is not None and self._capture_pause.is_set()
        )
        return {
            "running": running,
            "stopping": bool(running and self._capture_stop and self._capture_stop.is_set()),
            "error": self._capture_error,
            "elapsed_seconds": elapsed,
            "health": health,
            # convenience flag for the UI: only warn about a CURRENT capture — a stale health
            # file from a long-finished run shouldn't nag after the app was fixed/re-granted
            "blind": bool(running and health and health.get("blind")),
            "paused": paused,
            # auto-pause is decided inside the capture loop (stale screen / locked screen);
            # it reports via the health file. Manual pause outranks it in what the UI says.
            "auto_paused": bool(
                running and not paused and health and health.get("state") == "auto_paused"
            ),
            "screen_off": bool(
                running and not paused and health and health.get("state") == "screen_off"
            ),
            "system_sleep": bool(
                running and not paused and health and health.get("state") == "system_sleep"
            ),
        }
