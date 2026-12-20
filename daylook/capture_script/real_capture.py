"""Real hybrid capture layer (build step 10) — macOS.

The *dumb* capture layer: it polls the frontmost application ~once a second and emits capture
events — a downscaled JPEG screenshot plus a JSON sidecar — into ``pending/``. No reasoning
lives here; that's the Capture/Analyst Agents' job. This writes the **exact same on-disk
shape** as ``mock_generator.py`` (``<event_id>.json`` + ``<event_id>.jpg``).

Design notes
------------
- **Hybrid: switches + heartbeats.** A ``switch`` event fires when the active window changes
  (and survives the debounce) — the semantic boundary. A ``heartbeat`` event fires every
  ``config.HEARTBEAT_SECONDS`` while the user stays stably in the same window — proof of
  presence that makes long focus sessions account for their full duration (switch-only
  capture credits a 2-hour session almost nothing) and gives the Analyst periodic keyframes
  of how stable work evolves. Heartbeats only start once a window is *committed* (i.e. it
  survived the debounce — the user is stably working, not flicking around).
- **Debounce.** A candidate window must persist ``DEBOUNCE_SECONDS`` before it emits, so
  rapid flicker (Cmd-Tab overshoot, transient panels) never becomes an event. The debounce
  decision is a pure state machine (:func:`advance`) so it's unit-testable without a screen.
- **Window title needs Screen Recording permission** on modern macOS; without it the title
  comes back empty and we still emit a useful app-level event. App name only needs the app to
  be frontmost (no special permission).

Consent
-------
Running this **captures your real screen**. The heavy deps (``mss``, ``pyobjc``) are imported
lazily inside :func:`run` — importing this module is always safe, but calling ``run()`` (or
``python -m daylook.capture_script.real_capture``) will start grabbing screenshots. That's
a deliberate, explicit action; nothing captures your screen just by importing.

Run it:
    python -m daylook.capture_script.real_capture            # capture until Ctrl-C
    python -m daylook.capture_script.real_capture --once     # emit one event and exit (smoke test)
    python -m daylook.capture_script.real_capture --dry-run  # print switches, write nothing
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import io
import json
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image

from daylook import config
from daylook.events import CaptureEvent

# --- Tunables -------------------------------------------------------------------------
POLL_SECONDS = 1.0          # how often we sample the frontmost window
DEBOUNCE_SECONDS = 3.0      # a window must persist this long before it counts as a real switch
HEARTBEAT_SECONDS = float(config.HEARTBEAT_SECONDS)  # stable-work heartbeat cadence (0 = off)

# A window is identified by (app_name, window_title). A change in either is a context switch.
WindowKey = tuple[str, str]

# On-screen windows owned by these are system UI (menu bar, dock, overlays), not apps the user
# works in. They can appear at layer 0, so we skip them when picking the frontmost app window.
_SKIP_OWNERS = {
    "Window Server", "Dock", "Control Center", "Notification Center", "Spotlight",
    "Wallpaper", "WindowManager", "Screenshot", "Universal Control", "coreautha",
    "UserNotificationCenter", "SecurityAgent", "loginwindow",
}

# Layer-zero windows include browser tooltips and small accessibility surfaces.
# Avoid attributing an entire activity to one of those transient overlays.
MIN_CONTENT_WINDOW_SIDE = 80


# --- Debounce state machine (pure, no OS calls — this is what the tests exercise) -----

def select_window(windows: list[dict], active_pid: int | None = None) -> dict | None:
    """Pick the focused app's visible window, not the other Split View pane."""
    for window in windows:
        if window.get("kCGWindowLayer", 1) != 0:
            continue
        if active_pid is not None and window.get("kCGWindowOwnerPID") != active_pid:
            continue
        bounds = window.get("kCGWindowBounds")
        if bounds and min(bounds.get("Width", 0), bounds.get("Height", 0)) < MIN_CONTENT_WINDOW_SIDE:
            continue
        owner = (window.get("kCGWindowOwnerName") or "").strip()
        if owner and owner not in _SKIP_OWNERS:
            return window
    return None


def clipped_window_region(bounds: dict, desktop: dict) -> dict | None:
    """Screen coordinates can be negative when a display is left/above the primary."""
    x = max(int(bounds["X"]), desktop["left"])
    y = max(int(bounds["Y"]), desktop["top"])
    right = min(int(bounds["X"] + bounds["Width"]), desktop["left"] + desktop["width"])
    bottom = min(int(bounds["Y"] + bounds["Height"]), desktop["top"] + desktop["height"])
    return {"left": x, "top": y, "width": right - x, "height": bottom - y} if right > x and bottom > y else None

@dataclass
class DebounceState:
    """Tracks the committed window and any not-yet-confirmed candidate.

    ``committed`` is the window we last emitted an event for. ``candidate``/``candidate_since``
    hold a newly-seen window that hasn't survived the debounce window yet.
    """

    committed: WindowKey | None = None
    candidate: WindowKey | None = None
    candidate_since: float = 0.0


def advance(
    state: DebounceState,
    key: WindowKey,
    now: float,
    debounce_seconds: float = DEBOUNCE_SECONDS,
) -> tuple[DebounceState, bool]:
    """Feed one poll sample into the debounce machine.

    Returns the next state and whether an event should be emitted *now* for ``key``. An event
    fires only when a window different from ``committed`` has been continuously observed for at
    least ``debounce_seconds`` — so sub-debounce flicker never emits.
    """
    if key == state.committed:
        # Back on (or still on) the committed window — cancel any pending candidate.
        return DebounceState(committed=state.committed), False

    if key != state.candidate:
        # A new candidate window — start its timer, don't emit yet.
        return DebounceState(committed=state.committed, candidate=key, candidate_since=now), False

    # Same candidate as last poll — has it now persisted long enough?
    if now - state.candidate_since >= debounce_seconds:
        return DebounceState(committed=key), True

    # Still within the debounce window — keep waiting.
    return state, False


def heartbeat_due(
    state: DebounceState, last_emit_at: float, now: float, interval: float
) -> bool:
    """Whether a stable-work heartbeat should fire on this poll tick. Pure, like :func:`advance`.

    Fires only when all of: heartbeats are enabled (interval > 0), a window is *committed*
    (survived the debounce — the user is stably on something), no candidate switch is pending
    (mid-switch screens are transitional, let the debounce resolve first), and the interval
    has elapsed since the last emission of any kind (so a fresh switch resets the clock).
    """
    return (
        interval > 0
        and state.committed is not None
        and state.candidate is None
        and now - last_emit_at >= interval
    )


# --- Capture health: can we actually SEE the screen? ----------------------------------
#
# macOS ties the Screen Recording grant to the app's code signature. An ad-hoc-signed app
# gets a NEW signature on every rebuild, so after an update macOS silently revokes the
# grant — and instead of failing, screen grabs return only the desktop wallpaper. The
# journal then honestly reports "away from computer, desktop visible" for a day the user
# worked through, which is worse than an error. Two independent detectors close that gap:
#
#   1. Permission preflight (authoritative): ask macOS directly at capture start.
#   2. Identical-frame detection (belt & braces): a SWITCH event means the frontmost window
#      changed, so the captured pixels must change too. Several consecutive switches whose
#      screenshots are byte-identical to the previous frame is impossible for real capture —
#      the frame is frozen. Heartbeats deliberately don't count: a static screen while the
#      user reads the same page for minutes is normal.
#
# Both feed ``capture_health.json`` in the Daylook home; /capture/status surfaces it and the
# UI turns it into a "can't see your screen" warning instead of a silent bad journal.

class BlindnessDetector:
    """Pure frozen-frame detector (unit-testable without a screen). Feed it the hash of every
    written frame; ``blind`` trips after ``threshold`` consecutive switch frames that were
    byte-identical to the frame before them. Any changed frame resets it — so if the user
    re-grants permission mid-run, the warning clears on the next real switch."""

    def __init__(self, threshold: int = 3):
        self.threshold = threshold
        self.identical_switches = 0
        self.missed_poll_seconds = 0
        self.waiting_for_image = False
        self.current_app = ""
        self.current_title = ""
        self._prev_hash: str | None = None

    def observe(self, kind: str, image_hash: str) -> None:
        if self._prev_hash is not None and image_hash == self._prev_hash:
            if kind == "switch":
                self.identical_switches += 1
        elif image_hash != self._prev_hash:
            self.identical_switches = 0
        self._prev_hash = image_hash

    @property
    def blind(self) -> bool:
        return self.identical_switches >= self.threshold


def frame_signature(im: Image.Image) -> bytes:
    """A coarse fingerprint of what's ON the screen, for staleness detection.

    Deliberately NOT the byte hash used for blindness: staleness needs "did anything the
    user would notice change", not "are the files identical". The frame is shrunk to a
    small grayscale thumbnail and the top strip is cropped off (the menu bar — its clock
    repaints every minute and would keep an abandoned screen looking active forever).
    Comparison happens in :func:`frames_differ` with a tolerance, because exact equality
    is defeated by a single blinking text caret."""
    thumb = im.convert("L").resize((96, 60))
    return thumb.crop((0, 5, 96, 60)).tobytes()


def frames_differ(a: bytes | None, b: bytes, threshold: float = 2.0) -> bool:
    """Whether two frame signatures show a humanly-visible change.

    Mean absolute pixel difference over the thumbnail. Calibration: a blinking caret moves
    a couple of thumbnail pixels (MAD ≈ 0.1 — below threshold, correctly 'still stale');
    scrolling or typing a line shifts whole regions (MAD >> 2); even a small video playing
    in a corner clears the bar (correctly 'active' — watching IS activity)."""
    if a is None or len(a) != len(b):
        return True
    return sum(abs(x - y) for x, y in zip(a, b)) / len(b) >= threshold


class StaleTracker:
    """Pure staleness clock (unit-testable without a screen).

    Tracks when the screen last visibly changed: a window switch always counts as activity;
    a frame counts only if it differs (per :func:`frames_differ`) from the previous one.
    ``stale(now)`` says the screen has been frozen past the threshold — the signal to
    auto-pause so an unattended screen isn't credited as presence."""

    def __init__(self, threshold_seconds: float, now: float):
        self.threshold = threshold_seconds
        self.last_change_at = now
        self._sig: bytes | None = None

    def observe_switch(self, now: float) -> None:
        self.last_change_at = now

    def observe_frame(self, sig: bytes, now: float) -> bool:
        """Feed one frame signature; returns True if the screen visibly changed."""
        if frames_differ(self._sig, sig):
            self._sig = sig
            self.last_change_at = now
            return True
        return False

    def stale(self, now: float) -> bool:
        return self.threshold > 0 and (now - self.last_change_at) >= self.threshold


def screen_unavailable() -> bool:
    """True when there is no watchable screen at all: the session is locked or the display
    is asleep (lid closed, display timeout, ctrl-cmd-Q).

    This is the *instant* companion to the :class:`StaleTracker`: staleness needs 10 minutes
    of frozen frames to conclude "empty chair", but a lock/sleep is an unambiguous OS signal
    that the user is gone RIGHT NOW — waiting the 10 minutes would credit a locked screen
    (which keeps returning identical frames, or the lock wallpaper) as presence. That is
    exactly how an evening of screen-off breaks got journaled as one long focus session.
    False on any error — capture must degrade to the staleness detector, never crash."""
    try:
        from Quartz import (  # type: ignore
            CGSessionCopyCurrentDictionary, CGDisplayIsAsleep, CGMainDisplayID,
        )
        session = CGSessionCopyCurrentDictionary()
        if session is None:
            # No window-server session (fast user switching / logged out) — nothing to see.
            return True
        if session.get("CGSSessionScreenIsLocked", 0):
            return True
        return bool(CGDisplayIsAsleep(CGMainDisplayID()))
    except Exception:
        return False


def recent_input(now, last_poll):
    """Recognize reading and typing on a static page without inspecting input contents."""
    try:
        from Quartz import (CGEventSourceSecondsSinceLastEventType,
                            kCGEventSourceStateCombinedSessionState, kCGAnyInputEventType)
        idle = CGEventSourceSecondsSinceLastEventType(
            kCGEventSourceStateCombinedSessionState, kCGAnyInputEventType)
        return 0 <= idle < max(3.0, max(0.0, now - last_poll) + 0.5)
    except (ImportError, OSError):
        return False


def preflight_screen_permission() -> bool | None:
    """Ask macOS whether this process may record the screen. None = can't tell (no Quartz,
    or an OS too old for the preflight API) — treated as 'assume ok', never as an error."""
    try:
        from Quartz import CGPreflightScreenCaptureAccess  # type: ignore
        return bool(CGPreflightScreenCaptureAccess())
    except Exception:
        return None


def request_screen_permission() -> None:
    """Trigger the macOS Screen Recording prompt / System Settings entry (once per app
    identity — repeat calls are a no-op, so this is safe to call on every blind start)."""
    try:
        from Quartz import CGRequestScreenCaptureAccess  # type: ignore
        CGRequestScreenCaptureAccess()
    except Exception:
        pass


def write_health(
    permission_granted: bool | None,
    detector: BlindnessDetector | None,
    running: bool,
    state: str = "recording",
) -> None:
    """Persist the current capture-vision verdict for the app/UI to read. Best-effort —
    health reporting must never be able to crash the capture loop itself.

    ``state`` is the loop's mode: "recording", "paused" (user asked), "system_sleep" (the
    Mac slept — auto-resumes on wake), "auto_paused" (stale screen — see :class:`StaleTracker`),
    or "screen_off" (locked / display asleep — see :func:`screen_unavailable`). It rides in the
    same file because the UI needs mode and blindness together to label the pill truthfully."""
    try:
        blind = bool(
            permission_granted is False or (detector is not None and detector.blind)
        )
        config.capture_health_path().write_text(json.dumps({
            "permission_granted": permission_granted,
            "blind": blind,
            "identical_switches": detector.identical_switches if detector else 0,
            "running": running,
            "state": state,
            "missed_poll_seconds": detector.missed_poll_seconds if detector else 0,
            "waiting_for_image": bool(detector and detector.waiting_for_image),
            "current_app": (detector.current_app if detector and state == "recording" else ""),
            "current_title": (detector.current_title if detector and state == "recording" else ""),
            "updated": datetime.now().isoformat(timespec="seconds"),
        }))
    except OSError:
        pass


def read_health() -> dict | None:
    """The last written capture-health verdict, or None if capture never reported one."""
    try:
        return json.loads(config.capture_health_path().read_text())
    except (OSError, json.JSONDecodeError):
        return None


# --- OS access (lazily imported; only touched when actually capturing) ----------------

@contextmanager
def recording_activity():
    """Keep the menu-bar recorder scheduled while still allowing normal Mac sleep."""
    try:
        from Foundation import NSProcessInfo, NSActivityUserInitiatedAllowingIdleSystemSleep
    except ImportError:
        yield
        return
    process = NSProcessInfo.processInfo()
    token = process.beginActivityWithOptions_reason_(
        NSActivityUserInitiatedAllowingIdleSystemSleep, "Recording the active window")
    try:
        yield
    finally:
        process.endActivity_(token)


class WindowFrames:
    """One optional image in flight. Measuring foreground time never waits for it."""

    def __init__(self, grab):
        self.grab = grab
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="daylook-frame")
        self.future = None
        self.target = None
        self.requested_at = 0.
        self.ready = None

    def reset(self):
        self.target = self.ready = None

    def poll(self, target, now):
        if self.future is not None and self.future.done():
            try:
                frame = self.future.result()
            except Exception:
                frame = None  # The foreground observation is still valid.
            if target == self.target and now - self.requested_at <= 2 * HEARTBEAT_SECONDS:
                self.ready = frame
            self.future = None
        if target != self.target:
            self.reset()
        if self.future is None and (target != self.target or now - self.requested_at >= HEARTBEAT_SECONDS):
            self.target, self.requested_at = target, now
            self.future = self.worker.submit(self.grab, target)

    def take(self):
        frame, self.ready = self.ready, None
        return frame

    def close(self):
        self.reset()
        self.worker.shutdown(wait=False, cancel_futures=True)


@dataclass
class _Backend:
    """Bundle of the platform capture callables, resolved once via :func:`_load_backend`."""

    frontmost: object            # () -> WindowKey | None
    grab_primary: object         # () -> PIL.Image.Image | None
    close: object = field(default=lambda: None)
    prepare: object = field(default=lambda: None)
    reset: object = field(default=lambda: None)


def _load_backend(need_screenshots: bool = True) -> _Backend:
    """Import and wire the macOS backends (``pyobjc`` + ``mss``). Raises a clear error if missing.

    Kept out of module import so the test suite (and any text-only pipeline import) never needs
    ``mss``/``pyobjc`` installed. ``need_screenshots=False`` (used by ``--dry-run``) skips the
    ``mss`` import entirely, so switch detection can run on ``pyobjc`` alone.
    """
    try:
        from AppKit import NSWorkspace  # type: ignore
    except ImportError as e:  # pragma: no cover - environment-dependent
        raise RuntimeError(
            "Real capture needs pyobjc (AppKit). Install with: pip install pyobjc\n"
            "This is the consent-gated dependency — see CLAUDE.md / PROGRESS.md."
        ) from e

    try:
        from Quartz import (  # type: ignore
            CGWindowListCopyWindowInfo,
            kCGWindowListOptionOnScreenOnly,
            kCGNullWindowID,
        )
    except ImportError:  # pragma: no cover - Quartz missing is unusual if AppKit present
        CGWindowListCopyWindowInfo = None  # type: ignore

    def focused_window():
        # Source of truth is the window-server z-order (CGWindowList), queried fresh on every
        # call. NSWorkspace.frontmostApplication() is deliberately NOT used as the primary signal:
        # in a long-running headless script (no NSApplication run loop) it returns a STALE value —
        # it kept reporting the launching terminal even as the user switched apps, so no switches
        # were ever detected. The first on-screen layer-0 window belongs to the app actually in
        # front, and that reflects Cmd-Tab / click-to-focus immediately.
        if CGWindowListCopyWindowInfo is not None:
            windows = CGWindowListCopyWindowInfo(
                kCGWindowListOptionOnScreenOnly, kCGNullWindowID
            ) or []
            # The packaged app owns an NSApplication run loop, so NSWorkspace's
            # frontmost PID is kept current. Restrict z-order to that app: the
            # first visible window alone is not reliable in Split View/Stage Manager.
            # CLI capture has no AppKit main loop; retain the Quartz-only fallback.
            import sys
            active = None
            pid = None
            if getattr(sys, "frozen", False):
                active = NSWorkspace.sharedWorkspace().frontmostApplication()
                pid = active.processIdentifier() if active else None
            w = select_window(windows, pid)
            if w is not None:
                owner = w["kCGWindowOwnerName"].strip()
                bounds = w.get("kCGWindowBounds")
                rect = tuple(int(bounds[k]) for k in ("X", "Y", "Width", "Height")) if bounds else None
                return (owner, w.get("kCGWindowName", "") or ""), w.get("kCGWindowNumber"), rect
            if active is not None:
                name = str(active.localizedName() or "")
                if name and name not in _SKIP_OWNERS and name != "Finder" and active.activationPolicy() == 0:
                    return (name, ""), None, None
            return None
        return None

    target = None

    def frontmost():
        nonlocal target
        target = focused_window()
        if target:
            return target[0]
        if not need_screenshots:
            active = NSWorkspace.sharedWorkspace().frontmostApplication()
            if active:
                return active.localizedName() or "Unknown", ""
        return None

    if not need_screenshots:
        # dry-run: detect switches without ever grabbing the screen.
        def _no_grab() -> Image.Image:  # pragma: no cover - guarded by dry_run
            raise RuntimeError("screenshots disabled (dry run)")

        return _Backend(frontmost=frontmost, grab_primary=_no_grab)

    try:
        import mss  # type: ignore
    except ImportError as e:  # pragma: no cover - environment-dependent
        raise RuntimeError(
            "Real capture needs mss for screenshots. Install with: pip install mss"
        ) from e

    def grab(target):
        if not target:
            return None
        _, _, rect = target
        if not rect or screen_unavailable():
            return None
        bounds = dict(zip(("X", "Y", "Width", "Height"), rect))
        with mss.mss() as sct:
            region = clipped_window_region(bounds, sct.monitors[0])
            if not region:
                return None
            shot = sct.grab(region)
        if screen_unavailable():
            return None
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    frames = WindowFrames(grab)
    return _Backend(frontmost, frames.take, frames.close,
                    lambda: frames.poll(target, time.monotonic()), frames.reset)


# --- Event writing --------------------------------------------------------------------

def _downscale(im: Image.Image) -> Image.Image:
    """Long edge <= ``IMAGE_MAX_EDGE``. Same discipline as :mod:`daylook.imaging`."""
    long_edge = max(im.size)
    if long_edge > config.IMAGE_MAX_EDGE:
        scale = config.IMAGE_MAX_EDGE / long_edge
        size = (max(1, round(im.width * scale)), max(1, round(im.height * scale)))
        im = im.resize(size, Image.LANCZOS)
    return im


def make_event(
    app_name: str, window_title: str, when: datetime, kind: str = "switch"
) -> CaptureEvent:
    """Build a :class:`CaptureEvent` with a timestamp-derived, sortable, unique id.

    ``evt_<YYYYMMDDTHHMMSS>`` — the loop emits at most one event per >=1s poll tick, so
    same-second ids can't collide within a run, and the format sorts identically to its
    timestamp.
    """
    return CaptureEvent(
        event_id=f"evt_{when:%Y%m%dT%H%M%S}",
        timestamp=when.isoformat(timespec="seconds"),
        app_name=app_name,
        window_title=window_title,
        kind=kind,
    )


def write_event(event: CaptureEvent, image: Image.Image, pending: Path) -> str:
    """Persist the sidecar + downscaled JPEG — the same pair shape the mock generator writes.

    Returns the JPEG's md5 so the caller can feed the :class:`BlindnessDetector` without
    re-reading the file it just wrote."""
    buf = io.BytesIO()
    _downscale(image).save(buf, "JPEG", quality=config.IMAGE_JPEG_QUALITY)
    data = buf.getvalue()
    temp = event.image_path(pending).with_suffix(".jpg.tmp")
    temp.write_bytes(data)
    temp.replace(event.image_path(pending))
    event.write_sidecar(pending)  # publish metadata last: readers now see a complete pair
    return hashlib.md5(data).hexdigest()


class FocusClock:
    """Close spans from successive foreground polls; a gap ends at the last good poll."""

    def __init__(self, save, interval, max_poll_gap):
        self.save = save
        self.interval = min(config.HEARTBEAT_SECONDS, max(1, int(interval)))
        self.max_poll_gap = max_poll_gap
        self.missed_seconds = 0
        self.key = self.start = self.last = self.image = None
        self.kind = "switch"

    def _flush(self, end):
        while self.start < end:
            midnight = self.start.replace(hour=0, minute=0, second=0) + timedelta(days=1)
            stop = min(end, midnight, self.start + timedelta(seconds=self.interval))
            event = make_event(*self.key, self.start, kind=self.kind)
            self.save(replace(event, observed_end=stop.isoformat()), self.image)
            self.start, self.kind, self.image = stop, "heartbeat", None

    def stop(self):
        if self.key is not None:
            self._flush(self.last)
        self.key = self.image = None

    def observe(self, key, when, image=None):
        when = when.replace(microsecond=0)
        if self.key is not None:
            elapsed = (when - self.last).total_seconds()
            if not 0 <= elapsed <= self.max_poll_gap:
                self.missed_seconds += max(0, int(elapsed))
                self.stop()
        if key != self.key:
            if self.key is not None:
                self._flush(when)
            self.key, self.start, self.kind, self.image = key, when, "switch", None
        self.last = when
        if image is not None:
            self.image = image
        if (when - self.start).total_seconds() >= self.interval:
            self._flush(when)


# --- Capture loop ---------------------------------------------------------------------

@recording_activity()
def run(
    pending: Path | None = None,
    poll_seconds: float = POLL_SECONDS,
    debounce_seconds: float = DEBOUNCE_SECONDS,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
    once: bool = False,
    dry_run: bool = False,
    max_events: int | None = None,
    duration_seconds: float | None = None,
    stop_event: "object | None" = None,
    pause_event: "object | None" = None,
    system_pause_event: "object | None" = None,
    stale_pause_seconds: float | None = None,
    screen_off_fn: "object | None" = None,
) -> int:
    """Poll the frontmost window; emit switch events on debounced context changes and
    heartbeat events every ``heartbeat_seconds`` of stable same-window work (0 disables).

    Runs until Ctrl-C, or until any of the optional stop conditions is reached: ``once`` (one
    event), ``max_events`` (a count), ``duration_seconds`` (a wall-clock limit), or
    ``stop_event`` being set. Returns the number of events written. ``dry_run`` prints
    switches/heartbeats without writing anything (and needs no ``mss``).

    ``stop_event`` (a ``threading.Event``) is what lets the app run capture **in its own
    process on a background thread** instead of spawning a child: the app already holds the
    macOS Screen Recording grant, so recording from inside it means macOS doesn't see a second,
    separate capture client and stop re-prompting every launch. The loop waits on the event
    between polls so a stop request is honoured within one poll interval.

    ``pause_event`` (another ``threading.Event``) suspends emission while set — nothing is
    captured or written, but the loop (and the session) stays alive, so pause/resume doesn't
    tear down and re-request anything. On resume the debounce state and heartbeat clock are
    reset, so the first post-resume event is a fresh, debounced switch — never a phantom
    heartbeat for time that was paused.

    ``system_pause_event`` is the same mechanism but driven by the OS, not the user: the app
    sets it on ``NSWorkspaceWillSleepNotification`` and clears it on ``DidWake`` (see
    ``launcher._run_gui``), so a sleeping Mac emits nothing (zero events, zero tokens) and
    resumes itself on wake. Kept distinct from ``pause_event`` only so the UI can say *why*
    it paused ("system_sleep" vs a user "paused") — a manual pause must never be auto-cleared
    by a wake.

    ``screen_off_fn`` (default :func:`screen_unavailable`; tests inject a fake) is polled
    every tick — a locked screen or sleeping display pauses capture *immediately*, no
    10-minute staleness wait, and resumes the moment the screen is back. Checked at most
    once a second and cheap (one window-server dictionary read).

    ``stale_pause_seconds`` (default ``config.STALE_PAUSE_SECONDS``, 0 disables) auto-pauses
    when the screen hasn't visibly changed for that long — the user walked away with the
    screen on, and continuing to heartbeat would credit an empty chair with presence. The
    loop keeps cheaply probing (window switch, or a changed :func:`frame_signature` checked
    at heartbeat cadence) and resumes itself within seconds of real activity. A manual
    ``pause_event`` always outranks auto-resume. Disabled in ``dry_run`` (no screenshots to
    compare).
    """
    def _stopping() -> bool:
        return stop_event is not None and stop_event.is_set()

    def _wait() -> None:
        # Interruptible wait: a threading.Event lets an in-process stop land within one
        # poll; plain time.sleep otherwise (CLI / subprocess use, stopped via Ctrl-C).
        if stop_event is not None:
            stop_event.wait(poll_seconds)
        else:
            time.sleep(poll_seconds)
    config.ensure_dirs()
    pending = Path(pending) if pending is not None else config.pending_dir()
    pending.mkdir(parents=True, exist_ok=True)

    backend = _load_backend(need_screenshots=not dry_run)
    state = DebounceState()
    written = 0
    start = time.monotonic()
    last_emit_at = start  # heartbeat clock; reset on every emission of either kind

    # Capture-vision health: preflight the Screen Recording grant, then watch for frozen
    # frames while running. If the grant is missing (classic cause: an app update changed the
    # code signature and macOS silently revoked it), say so loudly and nudge System Settings —
    # capturing wallpaper for a day while reporting "away" is the one failure this layer must
    # never be silent about.
    detector = BlindnessDetector()
    permission: bool | None = None
    was_blind = False
    if not dry_run:
        permission = preflight_screen_permission()
        if permission is False:
            # Publish the state before requesting access. The OS prompt can block.
            backend.close()
            write_health(permission, detector, running=False, state="permission_required")
            request_screen_permission()
            raise RuntimeError(
                "Enable Daylook in System Settings → Privacy & Security → "
                "Screen & System Audio Recording, then reopen Daylook if asked."
            )
        write_health(permission, detector, running=True)

    def save_interval(event, image):
        nonlocal written
        if image is None:
            event.write_sidecar(pending)
        else:
            detector.observe(event.kind, write_event(event, image, pending))
        written += 1
        write_health(permission, detector, running=True)

    clock = FocusClock(save_interval, heartbeat_seconds, max(5, 5 * poll_seconds))
    measure = not dry_run and heartbeat_seconds > 0

    from daylook import settings as _settings
    _cached_settings: dict = {}
    _cached_settings_mtime: float | None = -1.0

    def _current_settings() -> dict:
        nonlocal _cached_settings, _cached_settings_mtime
        sp = _settings.settings_path()
        try:
            mtime = sp.stat().st_mtime
        except OSError:
            mtime = None
        if mtime != _cached_settings_mtime:
            _cached_settings = _settings.load()
            _cached_settings_mtime = mtime
        return _cached_settings

    # Pause machinery. Manual pause = the pause_event; auto-pause = the StaleTracker.
    if stale_pause_seconds is not None:
        stale_seconds = float(stale_pause_seconds)
    else:
        stale_seconds = float(_current_settings().get("idle_pause_minutes", 0)) * 60.0
    auto_pause_on = stale_seconds > 0 and not dry_run
    tracker = StaleTracker(stale_seconds, start)
    probe_interval = heartbeat_seconds if heartbeat_seconds > 0 else 12.0
    auto_paused = False
    last_pause_reason = "recording"  # tracks manual "paused" vs "system_sleep" vs recording
    last_image_at = start
    last_input_check = start
    last_probe_at = start

    # Screen-off watch: lock / display sleep pauses instantly (see screen_unavailable).
    screen_off = (screen_off_fn if screen_off_fn is not None
                  else (screen_unavailable if not dry_run else (lambda: False)))
    was_screen_off = False

    stop_note = "Ctrl-C to stop" if duration_seconds is None else (
        f"auto-stops in {duration_seconds/60:.0f} min (or Ctrl-C)")
    hb_note = f", heartbeat={heartbeat_seconds:.0f}s" if heartbeat_seconds > 0 else ""
    print(f"[real_capture] watching frontmost window (poll={poll_seconds}s, "
          f"debounce={debounce_seconds}s{hb_note}){'  [DRY RUN]' if dry_run else ''}. {stop_note}.")
    try:
        while True:
            if _stopping():
                print(f"\n[real_capture] stop requested. Wrote {written} event(s) to {pending}.")
                break
            if duration_seconds is not None and time.monotonic() - start >= duration_seconds:
                print(f"\n[real_capture] reached {duration_seconds/60:.0f}-min limit. "
                      f"Wrote {written} event(s) to {pending}.")
                break

            # Pause gates: a user hold (pause_event) or an OS sleep (system_pause_event).
            # Both suspend all capture; they differ only in what the UI is told and in who
            # clears them (the user vs a wake notification). Manual outranks system in the
            # reported reason. Nothing is observed or written while either is set.
            manual_paused = pause_event is not None and pause_event.is_set()
            system_paused = system_pause_event is not None and system_pause_event.is_set()
            reason = ("paused" if manual_paused
                      else "system_sleep" if system_paused else "recording")
            if reason != last_pause_reason:
                if reason == "recording":
                    # Fresh eyes on resume: re-debounce whatever is frontmost (it emits as a
                    # new switch) and reset the heartbeat + staleness clocks so paused (or
                    # slept) time can never be credited as presence.
                    state = DebounceState()
                    last_emit_at = time.monotonic()
                    tracker.last_change_at = last_emit_at
                    auto_paused = False
                    print("[real_capture] resumed.")
                else:
                    print(f"[real_capture] paused ({reason}).")
                if not dry_run:
                    write_health(permission, detector, running=True, state=reason)
                last_pause_reason = reason
            if manual_paused or system_paused:
                clock.stop()
                backend.reset()
                _wait()
                continue

            # Screen off / locked: pause NOW. Unlike staleness (which needs 10 frozen
            # minutes to be sure), a lock or sleeping display is definitive — emitting
            # heartbeats against it would journal an empty room as a work session.
            now_off = bool(screen_off())
            if now_off != was_screen_off:
                was_screen_off = now_off
                if now_off:
                    print("[real_capture] screen locked/asleep — capture paused.")
                    if not dry_run:
                        write_health(permission, detector, running=True, state="screen_off")
                else:
                    # Same fresh-eyes reset as a manual resume: re-debounce whatever is
                    # frontmost and restart the clocks so locked time is never credited.
                    state = DebounceState()
                    last_emit_at = time.monotonic()
                    tracker.last_change_at = last_emit_at
                    auto_paused = False
                    print("[real_capture] screen is back — capture resumed.")
                    if not dry_run:
                        write_health(permission, detector, running=True)
            if now_off:
                clock.stop()
                backend.reset()
                _wait()
                continue

            key = backend.frontmost()
            now = time.monotonic()

            if key is None:
                clock.stop()
                backend.reset()
                state = DebounceState()
                last_emit_at = now
                tracker.last_change_at = now
                auto_paused = False
                if not dry_run:
                    write_health(permission, detector, running=True, state="no_window")
                _wait()
                continue

            cfg = _current_settings()
            if stale_pause_seconds is None:
                desired_stale = float(cfg.get("idle_pause_minutes", 0)) * 60.0
                if desired_stale != stale_seconds:
                    stale_seconds = desired_stale
                    auto_pause_on = stale_seconds > 0 and not dry_run
                    tracker.threshold = stale_seconds
                    if not auto_pause_on and auto_paused:
                        auto_paused = False
                        tracker.last_change_at = now
                        write_health(permission, detector, running=True)
            excluded = cfg.get("excluded_apps", [])
            if key[0].casefold() in {name.casefold() for name in excluded}:
                clock.stop()
                backend.reset()
                state = DebounceState()
                last_emit_at = now
                tracker.last_change_at = now
                auto_paused = False
                detector.current_app = ""
                detector.current_title = ""
                if not dry_run:
                    write_health(permission, detector, running=True, state="excluded")
                _wait()
                continue

            backend.prepare()
            input_active = auto_pause_on and recent_input(now, last_input_check)
            last_input_check = now
            if input_active:
                tracker.last_change_at = now

            # Auto-pause: screen frozen past the threshold -> empty chair, stop heartbeating.
            if auto_pause_on and not auto_paused and tracker.stale(now):
                clock.stop()
                auto_paused = True
                print(f"[real_capture] screen unchanged for {stale_seconds/60:.0f} min — "
                      "auto-paused (resumes on activity).")
                write_health(permission, detector, running=True, state="auto_paused")
            if auto_paused:
                # Probe for life: a window switch resumes instantly; otherwise compare a
                # cheap frame signature at heartbeat cadence.
                revived = input_active or key != state.committed
                if not revived and now - last_probe_at >= probe_interval:
                    last_probe_at = now
                    frame = backend.grab_primary()
                    revived = frame is not None and tracker.observe_frame(frame_signature(frame), now)
                if revived:
                    auto_paused = False
                    state = DebounceState()
                    last_emit_at = now
                    tracker.last_change_at = now
                    print("[real_capture] activity detected — capture resumed.")
                    write_health(permission, detector, running=True)
                else:
                    _wait()
                    continue

            if measure:
                image = backend.grab_primary()
                if _stopping() or any(gate is not None and gate.is_set()
                                      for gate in (pause_event, system_pause_event)):
                    clock.stop()
                    continue
                if clock.key is None:
                    last_image_at = now
                if key != clock.key:
                    tracker.observe_switch(now)
                    detector.current_app = key[0]
                    detector.current_title = (key[1] or "")[:120]
                    write_health(permission, detector, running=True)
                else:
                    detector.current_app = key[0]
                    detector.current_title = (key[1] or "")[:120]
                if image is not None:
                    tracker.observe_frame(frame_signature(image), now)
                state.committed = key
                if image is not None:
                    last_image_at = now
                detector.waiting_for_image = now - last_image_at > 2 * config.HEARTBEAT_SECONDS
                detector.missed_poll_seconds = clock.missed_seconds
                clock.observe(key, datetime.now(), image)
                if (once and written) or (max_events is not None and written >= max_events):
                    break
                _wait()
                continue

            state, emit = advance(state, key, now, debounce_seconds)
            kind = "switch"
            if not emit and heartbeat_due(state, last_emit_at, now, heartbeat_seconds):
                emit, kind, key = True, "heartbeat", state.committed
            if emit:
                app_name, window_title = key
                when = datetime.now()
                last_emit_at = now
                if dry_run:
                    print(f"[{kind}] {when:%H:%M:%S}  {app_name} — {window_title!r}")
                else:
                    img = backend.grab_primary()
                    if (_stopping()
                            or (pause_event is not None and pause_event.is_set())
                            or (system_pause_event is not None and system_pause_event.is_set())):
                        continue
                    event = make_event(app_name, window_title, when, kind=kind)
                    if img is None:
                        event.write_sidecar(pending)
                    else:
                        detector.observe(kind, write_event(event, img, pending))
                        tracker.observe_frame(frame_signature(img), now)
                    written += 1
                    # Feed the staleness clock: a switch is activity by definition; a
                    # heartbeat only counts if its content actually changed.
                    if kind == "switch":
                        tracker.observe_switch(now)
                    write_health(permission, detector, running=True)
                    if detector.blind and not was_blind:
                        print("[real_capture] WARNING: the last "
                              f"{detector.identical_switches} window switches produced "
                              "byte-identical screenshots — capture appears BLIND (frozen "
                              "frame / revoked Screen Recording permission). Re-grant it in "
                              "System Settings > Privacy & Security > Screen Recording.")
                    was_blind = detector.blind
                if once or (max_events is not None and written >= max_events):
                    break
            _wait()
    except KeyboardInterrupt:
        print(f"\n[real_capture] stopped. Wrote {written} event(s) to {pending}.")
    finally:
        clock.stop()
        if not dry_run:
            write_health(permission, detector, running=False)
        backend.close()
    return written


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Real event-driven screen capture for Daylook (macOS). "
                    "This captures your actual screen — see the consent note in the module docstring."
    )
    parser.add_argument("--once", action="store_true",
                        help="emit a single event and exit (smoke test)")
    parser.add_argument("--minutes", type=float, default=None,
                        help="optional: auto-stop after N minutes. Omit to run until you press "
                             "Ctrl-C (you decide when to stop).")
    parser.add_argument("--dry-run", action="store_true",
                        help="print detected switches but write nothing (no mss screenshot)")
    parser.add_argument("--poll", type=float, default=POLL_SECONDS, help="poll interval seconds")
    parser.add_argument("--debounce", type=float, default=DEBOUNCE_SECONDS,
                        help="seconds a window must persist to count as a switch")
    parser.add_argument("--heartbeat", type=float, default=HEARTBEAT_SECONDS,
                        help="seconds between stable-work heartbeat captures (0 to disable)")
    parser.add_argument("--out", type=str, default=None,
                        help="output dir (default: ~/.daylook/pending)")
    args = parser.parse_args()

    run(
        pending=Path(args.out) if args.out else None,
        poll_seconds=args.poll,
        debounce_seconds=args.debounce,
        heartbeat_seconds=args.heartbeat,
        once=args.once,
        dry_run=args.dry_run,
        duration_seconds=(args.minutes * 60) if args.minutes else None,
    )


if __name__ == "__main__":
    main()
