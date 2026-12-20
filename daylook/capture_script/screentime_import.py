"""Import iPhone/iPad activity into the Mac journal via Screen Time (Phase 3).

Reads macOS's local CoreDuet database (``knowledgeC.db``) when Apple Screen Time's
"Share Across Devices" and macOS Full Disk Access are enabled. Every imported block is
tagged with its device source (``iphone``, ``ipad``, etc.) using ``ZSYNCPEER`` model
metadata when available, excludes this Mac's own hardware UUID so Mac time is never
double-counted, and splits midnight boundaries cleanly so no day can exceed 24 hours.
"""

from __future__ import annotations

import argparse
import sqlite3
import struct
import subprocess
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

# Seconds between the Unix epoch (1970) and the Mac/CoreData absolute epoch (2001).
_MAC_EPOCH_OFFSET = 978307200


def knowledgec_path() -> Path:
    return Path.home() / "Library" / "Application Support" / "Knowledge" / "knowledgeC.db"


def _mac_abs_to_dt(value: float) -> datetime:
    """Mac absolute time (float seconds since 2001) -> local naive datetime."""
    return datetime.fromtimestamp(value + _MAC_EPOCH_OFFSET)


def local_device_uuid() -> str | None:
    """This Mac's hardware UUID, so we can *exclude* its own rows (already captured natively)."""
    try:
        out = subprocess.run(
            ["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"],
            capture_output=True, text=True, timeout=5,
        ).stdout
        for line in out.splitlines():
            if "IOPlatformUUID" in line:
                return line.split('"')[-2]
    except Exception:
        pass
    return None


@dataclass(frozen=True)
class UsageRow:
    device_id: str | None
    bundle_id: str
    start: datetime
    end: datetime
    device_model: str | None = None

    @property
    def duration_seconds(self) -> int:
        return max(0, int((self.end - self.start).total_seconds()))


# Common iOS/iPadOS bundle IDs -> friendly names; anything else falls back cleanly.
_APP_NAMES = {
    "com.burbn.instagram": "Instagram",
    "com.zhiliaoapp.musically": "TikTok",
    "com.google.ios.youtube": "YouTube",
    "com.atebits.Tweetie2": "X",
    "com.reddit.Reddit": "Reddit",
    "com.hammerandchisel.discord": "Discord",
    "com.toyopagroup.picaboo": "Snapchat",
    "net.whatsapp.WhatsApp": "WhatsApp",
    "com.apple.mobilesafari": "Safari",
    "com.apple.MobileSMS": "Messages",
    "com.apple.mobilemail": "Mail",
    "com.apple.mobilenotes": "Notes",
    "com.apple.mobileslideshow": "Photos",
    "com.apple.mobilecal": "Calendar",
    "com.apple.mobilephone": "Phone",
    "com.apple.facetime": "FaceTime",
    "com.apple.Maps": "Maps",
    "com.apple.Music": "Apple Music",
    "com.apple.podcasts": "Podcasts",
    "com.apple.iBooks": "Books",
    "com.apple.freeform": "Freeform",
    "com.apple.reminders": "Reminders",
    "com.apple.weather": "Weather",
    "com.apple.camera": "Camera",
    "com.apple.AppStore": "App Store",
    "com.apple.Preferences": "Settings",
    "com.apple.DocumentsApp": "Files",
    "com.apple.Keynote": "Keynote",
    "com.apple.Pages": "Pages",
    "com.apple.Numbers": "Numbers",
    "com.apple.Passbook": "Apple Wallet",
    "com.apple.webapp": "Web App",
    "com.apple.Preview": "Preview",
    "com.apple.mobiletimer": "Clock",
    "com.apple.calculator": "Calculator",
    "com.apple.Health": "Health",
    "com.apple.Fitness": "Fitness",
    "com.apple.findmy": "Find My",
    "com.apple.Home": "Home",
    "com.apple.shortcuts": "Shortcuts",
    "com.apple.journal": "Journal",
    "com.apple.translate": "Translate",
    "com.apple.VoiceMemos": "Voice Memos",
    "com.spotify.client": "Spotify",
    "com.google.Gmail": "Gmail",
    "com.google.chrome.ios": "Chrome",
    "com.google.Docs": "Google Docs",
    "com.google.Sheets": "Google Sheets",
    "com.google.Slides": "Google Slides",
    "com.google.Drive": "Google Drive",
    "com.google.Maps": "Google Maps",
    "com.google.calendar": "Google Calendar",
    "com.google.Gemini": "Gemini",
    "com.google.gemini": "Gemini",
    "com.google.ios.youtubemusic": "YouTube Music",
    "com.chess.iphone": "Chess",
    "com.sensevoice.recorder": "Voice Record",
    "com.ezies.voicerecord": "Voice Record",
    "com.hangseng.rbmobileapp": "Hang Seng Bank",
    "com.alipay.wallethk": "AlipayHK",
    "com.mtr.mtrmobile": "MTR Mobile",
    "com.mox.app": "Mox Bank",
    "com.kfchk.ios.app2021": "KFC HK",
    "hk.edu.cityu.mobile": "CityU",
    "com.codality.NotationalFlow": "Simplenote",
    "com.apple.PassbookUIService": "Apple Pay",
    "com.octopuscards.octopus": "Octopus",
    "com.xunmeng.pinduoduo": "Pinduoduo",
    "com.google.GoogleMobile": "Google",
    "mobi.mobilejump.freevpn": "FreeVPN",
    "azdev.citymapper": "Citymapper",
    "com.yourcompany.PPClient": "PPClient",
    "com.microsoft.Office.Outlook": "Outlook",
    "com.microsoft.skype.teams": "Teams",
    "com.linkedin.LinkedIn": "LinkedIn",
    "com.facebook.Facebook": "Facebook",
    "com.facebook.Messenger": "Messenger",
    "com.openai.chat": "ChatGPT",
    "com.anthropic.claude": "Claude",
    "ai.perplexity.app": "Perplexity",
    "md.obsidian": "Obsidian",
    "notion.id": "Notion",
    "com.notion.id": "Notion",
    "com.netflix.Netflix": "Netflix",
    "com.disney.disneyplus": "Disney+",
    "tv.twitch": "Twitch",
    "ph.telegra.Telegraph": "Telegram",
    "org.whispersystems.signal": "Signal",
    "com.tencent.xin": "WeChat",
    "com.ubercab.UberClient": "Uber",
    "com.amazon.Amazon": "Amazon",
    "com.goodnotesapp.x": "GoodNotes",
    "com.timebase.goodnotes": "GoodNotes",
    "com.gingerlabs.Notability": "Notability",
    "com.instructure.icanvas": "Canvas",
    "net.ankimobile.AnkiMobile": "Anki",
    "com.github.stormcolor.GitHub": "GitHub",
    "com.tinyspeck.chatlyio": "Slack",
    "us.zoom.videomeetings": "Zoom",
    "com.apple.springboard": "Home Screen",
}

# System UI surfaces / daemons that aren't user apps (matched case-insensitively).
_SKIP_BUNDLES_LOWER = {
    "com.apple.springboard",
    "com.apple.spotlight",
    "com.apple.loginui",
    "com.apple.incallservice",
    "com.apple.control-center",
    "com.apple.clockangel",
    "com.apple.posterboard",
    "com.apple.sleeplockscreen",
    "com.apple.siri",
    "com.apple.carplayapp",
    "com.apple.screentimeunlock",
    "com.apple.sharingviewservice",
    "com.apple.coreauthui",
    "com.apple.credentialsharinguiviewservice",
    "com.apple.shortcuts.runtime",
}

_SKIP_BUNDLE_SUBSTRINGS = (
    "com.apple.springboard.",
    "clockangel",
    "control-center",
    "controlcenter",
    "posterboard",
    "lockscreen",
    "today-view",
    "cover-sheet",
    "viewservice",
    "proxservice",
)


def _should_skip_bundle(bundle_id: str) -> bool:
    low = (bundle_id or "").strip().lower()
    if not low or low in _SKIP_BUNDLES_LOWER:
        return True
    return any(sub in low for sub in _SKIP_BUNDLE_SUBSTRINGS)

_GENERIC_BUNDLE_PARTS = {
    "com", "net", "org", "io", "app", "co", "ai", "hk", "cn", "uk", "de",
    "iphone", "ipad", "ios", "mobile", "client", "prod", "release", "lite",
    "universal", "consumer", "main", "free", "app2021", "webapp",
}


def friendly_app_name(bundle_id: str) -> str:
    if bundle_id in _APP_NAMES:
        return _APP_NAMES[bundle_id]
    if not bundle_id:
        return "App"
    parts = [p for p in bundle_id.split(".") if p]
    # Walk backwards to skip generic suffixes like ".iphone", ".ios", ".mobile", ".client"
    for part in reversed(parts):
        if part.lower() not in _GENERIC_BUNDLE_PARTS:
            return part.replace("-", " ").replace("_", " ").title()
    tail = parts[-1]
    return tail.replace("-", " ").replace("_", " ").title() or "App"


class ScreenTimeUnavailable(Exception):
    """knowledgeC.db can't be read — almost always missing Full Disk Access."""


def _read_peer_models(conn: sqlite3.Connection) -> dict[str, str]:
    """Best-effort map of ZDEVICEID -> hardware model (e.g. 'iPhone16,2', 'iPad14,3')."""
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(ZSYNCPEER)")}
        if "ZDEVICEID" not in cols or "ZMODEL" not in cols:
            return {}
        out: dict[str, str] = {}
        for row in conn.execute(
            "SELECT ZDEVICEID, ZMODEL FROM ZSYNCPEER WHERE ZDEVICEID IS NOT NULL AND ZMODEL IS NOT NULL"
        ):
            out[str(row[0])] = str(row[1])
        return out
    except sqlite3.OperationalError:
        return {}


def _open_sqlite_readonly(path: Path) -> tuple[sqlite3.Connection, object | None]:
    """Open a SQLite DB read-only while preserving uncheckpointed WAL transactions.

    Copying the DB plus ``-wal``/``-shm`` sidecars to a temporary directory avoids locking
    or mutating live Apple daemon databases while seeing the latest WAL commits (unlike
    ``?immutable=1``, which ignores ``-wal`` completely). Falls back to ``?immutable=1``.
    """
    import shutil
    import tempfile
    try:
        tmp = tempfile.TemporaryDirectory(prefix="daylook-st-")
        dst = Path(tmp.name) / path.name
        shutil.copy2(path, dst)
        for suffix in ("-wal", "-shm"):
            side = Path(str(path) + suffix)
            if side.is_file():
                try:
                    shutil.copy2(side, Path(str(dst) + suffix))
                except OSError:
                    pass
        return sqlite3.connect(f"file:{dst}?mode=ro", uri=True), tmp
    except (OSError, sqlite3.OperationalError):
        return sqlite3.connect(f"file:{path}?immutable=1", uri=True), None


def _close_sqlite_readonly(conn: sqlite3.Connection, tmp: object | None) -> None:
    try:
        conn.close()
    finally:
        if tmp is not None:
            tmp.cleanup()


def read_app_usage(
    db_path: Path | None = None,
    exclude_device_ids: set[str] | None = None,
) -> list[UsageRow]:
    """Read ``/app/usage`` rows for devices OTHER than this Mac.

    Raises :class:`ScreenTimeUnavailable` if the DB can't be opened (missing Full Disk Access).
    Rows with a NULL device or matching this Mac's UUID are dropped so Mac usage is never
    double-counted.
    """
    path = db_path or knowledgec_path()
    exclude = set(exclude_device_ids or ())
    local = local_device_uuid()
    if local:
        exclude.add(local)
    try:
        conn, tmp = _open_sqlite_readonly(path)
    except sqlite3.OperationalError as e:
        raise ScreenTimeUnavailable(str(e)) from e
    try:
        conn.row_factory = sqlite3.Row
        peer_models = _read_peer_models(conn)
        try:
            rows = conn.execute(
                "SELECT o.ZVALUESTRING AS bundle_id, o.ZSTARTDATE AS start, "
                "       o.ZENDDATE AS end, s.ZDEVICEID AS device_id "
                "FROM ZOBJECT o LEFT JOIN ZSOURCE s ON o.ZSOURCE = s.Z_PK "
                "WHERE o.ZSTREAMNAME = '/app/usage' AND o.ZVALUESTRING IS NOT NULL "
                "  AND o.ZSTARTDATE IS NOT NULL AND o.ZENDDATE IS NOT NULL "
                "ORDER BY o.ZSTARTDATE"
            ).fetchall()
        except sqlite3.OperationalError as e:
            raise ScreenTimeUnavailable(f"unexpected knowledgeC schema: {e}") from e
    finally:
        _close_sqlite_readonly(conn, tmp)

    out: list[UsageRow] = []
    for r in rows:
        dev = r["device_id"]
        if dev is None or dev in exclude:
            continue  # this Mac (or unattributed) — already captured natively
        bundle = str(r["bundle_id"])
        if _should_skip_bundle(bundle):
            continue
        model = peer_models.get(str(dev))
        if model and model.lower().startswith("mac"):
            # Another Mac or this Mac under a synced device ID — skip to avoid Mac double-count
            continue
        try:
            start_dt = _mac_abs_to_dt(r["start"])
            end_dt = _mac_abs_to_dt(r["end"])
            if end_dt <= start_dt:
                continue
            out.append(UsageRow(
                device_id=str(dev),
                bundle_id=bundle,
                start=start_dt,
                end=end_dt,
                device_model=model,
            ))
        except Exception:
            continue
    return out


def _device_kind(model: str | None) -> str:
    if model:
        low = model.lower()
        if low.startswith("ipad"):
            return "ipad"
        if low.startswith("iphone"):
            return "iphone"
    return "iphone"


def _device_label(device_id: str, model: str | None, seen: dict[str, str]) -> str:
    """Stable source tag per device: 'iphone', 'ipad', 'iphone-2', 'ipad-2', etc."""
    if device_id in seen:
        return seen[device_id]
    kind = _device_kind(model)
    used = set(seen.values())
    if kind not in used:
        seen[device_id] = kind
    else:
        n = 2
        while f"{kind}-{n}" in used:
            n += 1
        seen[device_id] = f"{kind}-{n}"
    return seen[device_id]


def _split_midnight(start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """Split a usage interval at local midnight so every block belongs strictly to one day."""
    chunks: list[tuple[datetime, datetime]] = []
    cur = start.replace(microsecond=0)
    limit = end.replace(microsecond=0)
    while cur < limit:
        nxt = cur.replace(hour=0, minute=0, second=0) + timedelta(days=1)
        stop = min(limit, nxt)
        if stop > cur:
            chunks.append((cur, stop))
        cur = stop
    return chunks


def usage_to_blocks_by_day(rows: list[UsageRow], min_seconds: int = 60) -> dict[str, list[dict]]:
    """Group usage rows into per-day, per-device blocks without cross-app folding or gap stretching.

    Only truly contiguous observations (gap <= 2s) of the exact same app on the same device
    merge together; short real app visits keep their own identity and exact timestamps.
    """
    seen: dict[str, str] = {}
    raw: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        if r.duration_seconds < min_seconds:
            continue
        source = _device_label(r.device_id or "unknown", r.device_model, seen)
        name = friendly_app_name(r.bundle_id)
        for seg_start, seg_end in _split_midnight(r.start, r.end):
            dur = int((seg_end - seg_start).total_seconds())
            if dur <= 0:
                continue
            day = seg_start.date().isoformat()
            raw.setdefault((day, source), []).append({
                "start": seg_start.isoformat(timespec="seconds"),
                "end": seg_end.isoformat(timespec="seconds"),
                "duration_seconds": dur,
                "label": name,
                "category": "other",
                "app_name": name,
                "detail": f"Synced from {source} ({r.bundle_id}).",
                "source_event_ids": [],
            })

    by_day: dict[str, list[dict]] = {}
    for (day, source), blocks in raw.items():
        blocks.sort(key=lambda b: b["start"])
        icon = "📲" if source.startswith("ipad") else "📱"
        merged: list[dict] = []
        for b in blocks:
            b["source"] = source
            if not b["label"].startswith(("📱", "📲")):
                b["label"] = f"{icon} {b['label']}"
            if merged and merged[-1]["app_name"] == b["app_name"]:
                prev_end = datetime.fromisoformat(merged[-1]["end"])
                cur_start = datetime.fromisoformat(b["start"])
                if 0 <= (cur_start - prev_end).total_seconds() <= 2:
                    merged[-1]["end"] = max(merged[-1]["end"], b["end"])
                    merged[-1]["duration_seconds"] += b["duration_seconds"]
                    continue
            merged.append(b)
        by_day.setdefault(day, []).extend(merged)
    for day in by_day:
        by_day[day].sort(key=lambda b: b["start"])
    return by_day


def find_rmadmin_stores() -> list[Path]:
    """Locate ScreenTimeAgent RMAdminStore SQLite files on modern macOS."""
    candidates: list[Path] = []
    home = Path.home()
    roots = [
        home / "Library/Application Support/com.apple.remotemanagementd",
        home / "Library/Application Support/com.apple.ScreenTimeAgent",
        home / "Library/Group Containers/group.com.apple.ScreenTime",
        home / "Library/Containers/com.apple.ScreenTimeAgent/Data/Library/Application Support",
    ]
    try:
        ud = Path(subprocess.check_output(["getconf", "DARWIN_USER_DIR"], text=True, timeout=3).strip())
        roots.extend([
            ud / "com.apple.ScreenTimeAgent",
            ud / "com.apple.ScreenTimeAgent/Store",
            ud / "com.apple.remotemanagementd",
        ])
    except Exception:
        pass
    seen: set[Path] = set()
    for root in roots:
        try:
            if not root.exists():
                continue
            for p in root.rglob("RMAdminStore*.sqlite"):
                if p.is_file() and p not in seen:
                    seen.add(p)
                    candidates.append(p)
        except OSError:
            continue
    return sorted(candidates)


def read_rmadmin_usage(db_paths: list[Path] | None = None) -> list[UsageRow]:
    """Read cross-device Screen Time hourly usage from RMAdminStore-Cloud/Local SQLite stores."""
    paths = db_paths if db_paths is not None else find_rmadmin_stores()
    local = local_device_uuid()
    out: list[UsageRow] = []
    for path in paths:
        try:
            conn, tmp = _open_sqlite_readonly(path)
        except sqlite3.OperationalError:
            continue
        try:
            conn.row_factory = sqlite3.Row
            dev_cols = {r[1] for r in conn.execute("PRAGMA table_info(ZCOREDEVICE)")}
            if not dev_cols:
                continue
            platform_col = "d.ZPLATFORM" if "ZPLATFORM" in dev_cols else "NULL"
            name_col = "d.ZNAME" if "ZNAME" in dev_cols else "NULL"
            id_col = "d.ZIDENTIFIER" if "ZIDENTIFIER" in dev_cols else "CAST(d.Z_PK AS TEXT)"
            local_col = "d.ZLOCALUSERDEVICESTATE" if "ZLOCALUSERDEVICESTATE" in dev_cols else "NULL"
            rows = conn.execute(
                f"SELECT t.ZBUNDLEIDENTIFIER AS bundle_id, t.ZDOMAIN AS domain, "
                f"       t.ZTOTALTIMEINSECONDS AS secs, "
                f"       b.ZSTARTDATE AS start, b.ZDURATIONINMINUTES AS dur_min, "
                f"       {id_col} AS device_id, {name_col} AS device_name, "
                f"       {platform_col} AS platform, {local_col} AS is_local "
                f"FROM ZUSAGETIMEDITEM t "
                f"JOIN ZUSAGECATEGORY c ON c.Z_PK = t.ZCATEGORY "
                f"JOIN ZUSAGEBLOCK b ON b.Z_PK = c.ZBLOCK "
                f"JOIN ZUSAGE z ON z.Z_PK = b.ZUSAGE "
                f"JOIN ZCOREDEVICE d ON d.Z_PK = z.ZDEVICE "
                f"WHERE t.ZTOTALTIMEINSECONDS > 0 AND b.ZSTARTDATE IS NOT NULL"
            ).fetchall()
            for r in rows:
                dev_id = str(r["device_id"] or "")
                dev_name = str(r["device_name"] or "")
                platform = r["platform"]
                # Platform enum in CoreDuet/ScreenTime: 1=macOS, 2=iOS, 3=iPadOS (also check name)
                if dev_id and local and dev_id == local:
                    continue
                if platform == 1 or "mac" in dev_name.lower():
                    continue
                model_hint = "iPad" if (platform == 3 or "ipad" in dev_name.lower()) else "iPhone"
                item_id = r["bundle_id"] or r["domain"]
                if not item_id:
                    continue
                secs = max(0, int(r["secs"] or 0))
                if secs <= 0:
                    continue
                start_dt = _mac_abs_to_dt(r["start"])
                end_dt = start_dt + timedelta(seconds=min(secs, 3600))
                out.append(UsageRow(
                    device_id=dev_id or dev_name or model_hint,
                    bundle_id=str(item_id),
                    start=start_dt,
                    end=end_dt,
                    device_model=dev_name or model_hint,
                ))
        except sqlite3.OperationalError:
            continue
        finally:
            _close_sqlite_readonly(conn, tmp)
    return out


def biome_root() -> Path:
    return Path.home() / "Library" / "Biome"


def parse_segb2_records(raw: bytes) -> list[tuple[float, bytes]]:
    """Parse an Apple Biome SEGB v2 segment file into ``(creation_mac_ts, protobuf_payload)`` pairs."""
    if len(raw) < 32 or raw[:4] != b"SEGB":
        return []
    count = struct.unpack_from("<I", raw, 4)[0]
    trailer_start = len(raw) - count * 16
    if count == 0 or trailer_start < 32:
        return []
    records: list[tuple[float, bytes]] = []
    prev_end = 0
    for i in range(count):
        tpos = len(raw) - (i + 1) * 16
        end_off, state, ts = struct.unpack_from("<IId", raw, tpos)
        start_off = 0 if i == 0 else ((prev_end + 3) & ~3)
        prev_end = end_off
        if state != 1:
            continue  # deleted or empty record
        abs_start = 32 + start_off
        abs_end = 32 + end_off
        if abs_end <= abs_start + 8 or abs_end > trailer_start:
            continue
        records.append((ts, raw[abs_start + 8 : abs_end]))
    return records


def _decode_protobuf_fields(data: bytes) -> dict[int, list]:
    """Minimal schema-less protobuf wire decoder (varint, fixed64, length-delimited, fixed32)."""
    fields: dict[int, list] = {}
    i, n = 0, len(data)
    while i < n:
        # Read tag varint
        tag = shift = 0
        while i < n:
            b = data[i]
            i += 1
            tag |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
            if shift > 63:
                return fields
        field_num = tag >> 3
        wire_type = tag & 0x07
        if field_num == 0:
            break
        if wire_type == 0:  # varint
            val = shift = 0
            while i < n:
                b = data[i]
                i += 1
                val |= (b & 0x7F) << shift
                if not (b & 0x80):
                    break
                shift += 7
                if shift > 63:
                    return fields
            fields.setdefault(field_num, []).append(val)
        elif wire_type == 1:  # 64-bit
            if i + 8 > n:
                break
            fields.setdefault(field_num, []).append(data[i : i + 8])
            i += 8
        elif wire_type == 2:  # length-delimited
            length = shift = 0
            while i < n:
                b = data[i]
                i += 1
                length |= (b & 0x7F) << shift
                if not (b & 0x80):
                    break
                shift += 7
                if shift > 63:
                    return fields
            if i + length > n:
                break
            fields.setdefault(field_num, []).append(data[i : i + length])
            i += length
        elif wire_type == 5:  # 32-bit
            if i + 4 > n:
                break
            fields.setdefault(field_num, []).append(data[i : i + 4])
            i += 4
        else:
            break
    return fields


@dataclass(frozen=True)
class TelemetryGap:
    device_id: str
    device_model: str | None
    bundle_id: str
    start: datetime
    next_event: datetime
    gap_seconds: int
    reason: str = "unclosed_session"

    def to_dict(self, source: str) -> dict:
        return {
            "source": source,
            "date": self.start.date().isoformat(),
            "bundle_id": self.bundle_id,
            "app_name": friendly_app_name(self.bundle_id),
            "start": self.start.isoformat(timespec="seconds"),
            "next_event": self.next_event.isoformat(timespec="seconds"),
            "gap_seconds": self.gap_seconds,
            "reason": self.reason,
        }


def _read_biome_device_peers(root: Path) -> tuple[dict[str, str], dict[str, str]]:
    """Read Biome remote device UUID -> platform label and last Apple sync timestamp from sync.db."""
    models: dict[str, str] = {}
    sync_times: dict[str, str] = {}
    platform_map = {1: "iPad", 2: "iPhone", 3: "Mac", 4: "Watch"}
    for db in sorted((root / "sync").glob("*.db")) if (root / "sync").is_dir() else []:
        try:
            conn, tmp = _open_sqlite_readonly(db)
        except sqlite3.OperationalError:
            continue
        try:
            for (tname,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{tname}")')]
                col_low = {c.lower(): c for c in cols}
                id_col = next((col_low[k] for k in ("device_identifier", "device_id", "identifier", "uuid") if k in col_low), None)
                plat_col = col_low.get("platform")
                mod_col = col_low.get("model")
                sync_col = col_low.get("last_sync_date")
                if id_col and plat_col:
                    for dev_id, plat in conn.execute(f'SELECT "{id_col}", "{plat_col}" FROM "{tname}"'):
                        if dev_id and plat in platform_map:
                            models[str(dev_id)] = platform_map[plat]
                elif id_col and mod_col:
                    for dev_id, mod in conn.execute(f'SELECT "{id_col}", "{mod_col}" FROM "{tname}"'):
                        if dev_id and mod and str(dev_id) not in models:
                            models[str(dev_id)] = str(mod)
                if id_col and sync_col:
                    for dev_id, ts_val in conn.execute(f'SELECT "{id_col}", "{sync_col}" FROM "{tname}"'):
                        if dev_id and isinstance(ts_val, (int, float)) and ts_val > 1e8:
                            try:
                                dt = datetime.fromtimestamp(ts_val) if ts_val > 1.2e9 else _mac_abs_to_dt(ts_val)
                                iso = dt.isoformat(timespec="seconds")
                                key = str(dev_id)
                                if key not in sync_times or iso > sync_times[key]:
                                    sync_times[key] = iso
                            except (OSError, OverflowError, ValueError):
                                continue
        except sqlite3.OperationalError:
            continue
        finally:
            _close_sqlite_readonly(conn, tmp)
    return models, sync_times


def _read_biome_device_models(root: Path) -> dict[str, str]:
    """Map Biome remote device UUID -> platform label ('iPad', 'iPhone', 'Mac') via sync.db:DevicePeer."""
    return _read_biome_device_peers(root)[0]


_OVERLAY_BUNDLES_LOWER = {
    "com.apple.passbookuiservice",
}

_LOCKSCREEN_BUNDLES_LOWER = {
    "com.apple.sleeplockscreen",
    "com.apple.clockangel",
}


def read_biome_app_usage_detailed(
    root: Path | None = None,
) -> tuple[list[UsageRow], list[TelemetryGap], dict[str, str]]:
    """Read remote iPhone/iPad ``App.InFocus`` SEGB v2 streams plus telemetry gaps and sync times.

    Preserves exact SEGB record order on equal timestamps, closes short unclosed sessions
    (<= 5 min) at the next foreground app/lockscreen transition, and surfaces longer unclosed
    telemetry blackouts explicitly as ``TelemetryGap`` records without fabricating hours.
    """
    base = root or biome_root()
    remote_dir = base / "streams" / "restricted" / "App.InFocus" / "remote"
    if not remote_dir.is_dir():
        return [], [], {}
    try:
        dev_dirs = sorted(p for p in remote_dir.iterdir() if p.is_dir())
    except OSError as e:
        raise ScreenTimeUnavailable(str(e)) from e

    device_models, device_sync_times = _read_biome_device_peers(base)
    out: list[UsageRow] = []
    gaps: list[TelemetryGap] = []
    max_session_seconds = 8 * 3600
    max_inferred_close_seconds = 300  # close brief missed-STOP transitions, never fabricate long gaps

    for dev_dir in dev_dirs:
        dev_id = dev_dir.name
        model = device_models.get(dev_id)
        if model and model.lower().startswith("mac"):
            continue
        events: list[tuple[datetime, int, str, bool]] = []
        bundle_set: set[str] = set()
        rec_idx = 0
        try:
            files = sorted(f for f in dev_dir.iterdir() if f.is_file() and not f.name.startswith("."))
        except OSError:
            continue
        for f in files:
            try:
                raw = f.read_bytes()
            except OSError:
                continue
            for ts, payload in parse_segb2_records(raw):
                fields = _decode_protobuf_fields(payload)
                # Field 6 = bundle_id (UTF-8 string), Field 3 = starting (varint 1=start, 0=stop)
                raw_bundles = fields.get(6)
                if not raw_bundles or not isinstance(raw_bundles[0], bytes):
                    continue
                try:
                    bundle_id = raw_bundles[0].decode("utf-8", errors="ignore").strip()
                except Exception:
                    continue
                if not bundle_id or "." not in bundle_id:
                    continue
                bundle_set.add(bundle_id)
                starting = bool(fields.get(3, [0])[0])
                ev_ts = ts
                raw_ts = fields.get(4)
                if raw_ts and isinstance(raw_ts[0], bytes) and len(raw_ts[0]) == 8:
                    cand = struct.unpack("<d", raw_ts[0])[0]
                    if 5e8 < cand < 2e9:  # valid Mac Absolute Time (~2016..2064)
                        ev_ts = cand
                try:
                    dt = _mac_abs_to_dt(ev_ts)
                except (OSError, OverflowError, ValueError):
                    continue
                events.append((dt, rec_idx, bundle_id, starting))
                rec_idx += 1

        # Infer iPhone vs iPad if Biome sync.db didn't provide an explicit model name
        if not model:
            if "com.apple.mobilephone" in bundle_set or "net.whatsapp.WhatsApp" in bundle_set:
                model = "iPhone"
            elif any(b in bundle_set for b in ("com.goodnotesapp.x", "com.timebase.goodnotes", "com.gingerlabs.Notability", "com.apple.freeform")):
                model = "iPad"

        is_ipad = bool(model and model.lower().startswith("ipad"))
        # Preserve original SEGB record order when two events share the exact same timestamp
        events.sort(key=lambda e: (e[0], e[1]))
        open_starts: dict[str, datetime] = {}

        def _close_dangling(other_bundle: str, other_start: datetime, at_dt: datetime) -> None:
            gap = (at_dt - other_start).total_seconds()
            if 0 < gap <= max_inferred_close_seconds:
                out.append(UsageRow(
                    device_id=dev_id,
                    bundle_id=other_bundle,
                    start=other_start,
                    end=at_dt,
                    device_model=model,
                ))
            elif gap > max_inferred_close_seconds:
                gaps.append(TelemetryGap(
                    device_id=dev_id,
                    device_model=model,
                    bundle_id=other_bundle,
                    start=other_start,
                    next_event=at_dt,
                    gap_seconds=int(gap),
                    reason="unclosed_session",
                ))

        for dt, _idx, bundle_id, starting in events:
            low = bundle_id.strip().lower()
            if _should_skip_bundle(bundle_id):
                # Lock screen / alarm starting on single-screen iPhone proves any open app stopped
                if starting and not is_ipad and low in _LOCKSCREEN_BUNDLES_LOWER and open_starts:
                    for ob, ostart in list(open_starts.items()):
                        if ob.strip().lower() not in _OVERLAY_BUNDLES_LOWER:
                            open_starts.pop(ob, None)
                            _close_dangling(ob, ostart, dt)
                continue

            if starting:
                # On single-screen iPhone, a new full-screen app starting implies any previous
                # non-overlay app that missed its STOP event has ended.
                if not is_ipad and low not in _OVERLAY_BUNDLES_LOWER:
                    for ob, ostart in list(open_starts.items()):
                        if ob != bundle_id and ob.strip().lower() not in _OVERLAY_BUNDLES_LOWER:
                            open_starts.pop(ob, None)
                            _close_dangling(ob, ostart, dt)
                if bundle_id in open_starts:
                    prev_start = open_starts.pop(bundle_id)
                    _close_dangling(bundle_id, prev_start, dt)
                open_starts[bundle_id] = dt
            else:
                start_dt = open_starts.pop(bundle_id, None)
                if start_dt is not None:
                    dur = (dt - start_dt).total_seconds()
                    if 0 < dur <= max_session_seconds:
                        out.append(UsageRow(
                            device_id=dev_id,
                            bundle_id=bundle_id,
                            start=start_dt,
                            end=dt,
                            device_model=model,
                        ))
                    elif dur > max_session_seconds:
                        gaps.append(TelemetryGap(
                            device_id=dev_id,
                            device_model=model,
                            bundle_id=bundle_id,
                            start=start_dt,
                            next_event=dt,
                            gap_seconds=int(dur),
                            reason="exceeded_8h_cap",
                        ))
    return out, gaps, device_sync_times


def read_biome_app_usage(root: Path | None = None) -> list[UsageRow]:
    """Read remote iPhone/iPad ``App.InFocus`` SEGB v2 streams from macOS Biome.

    Each remote device lives under ``~/Library/Biome/streams/restricted/App.InFocus/remote/<UUID>/``,
    giving exact per-device app focus start/end intervals without touching this Mac's ``local/`` stream.
    """
    return read_biome_app_usage_detailed(root)[0]


def diagnose_screentime() -> dict:
    """Read-only diagnostics (counts & schema only, no private content) using app's FDA."""
    info: dict = {"local_uuid": local_device_uuid(), "knowledgeC": {}, "rmadmin": [], "biome": {}}
    kc = knowledgec_path()
    try:
        conn, tmp = _open_sqlite_readonly(kc)
        try:
            streams = conn.execute(
                "SELECT ZSTREAMNAME, COUNT(*) FROM ZOBJECT GROUP BY ZSTREAMNAME ORDER BY COUNT(*) DESC LIMIT 15"
            ).fetchall()
            devs = conn.execute(
                "SELECT s.ZDEVICEID, COUNT(*) FROM ZOBJECT o LEFT JOIN ZSOURCE s ON o.ZSOURCE = s.Z_PK "
                "WHERE o.ZSTREAMNAME = '/app/usage' GROUP BY s.ZDEVICEID"
            ).fetchall()
            peers = []
            try:
                peers = [list(r) for r in conn.execute("SELECT ZDEVICEID, ZMODEL FROM ZSYNCPEER LIMIT 20").fetchall()]
            except sqlite3.OperationalError:
                pass
            info["knowledgeC"] = {
                "readable": True,
                "top_streams": [[r[0], r[1]] for r in streams],
                "app_usage_by_device": [[r[0], r[1]] for r in devs],
                "sync_peers": peers,
            }
        finally:
            _close_sqlite_readonly(conn, tmp)
    except Exception as e:
        info["knowledgeC"] = {"readable": False, "error": str(e)}

    for p in find_rmadmin_stores():
        entry = {"path": str(p), "size": p.stat().st_size}
        try:
            conn, tmp = _open_sqlite_readonly(p)
            try:
                entry["readable"] = True
                entry["tables"] = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
                try:
                    entry["devices"] = [
                        list(r) for r in conn.execute("SELECT Z_PK, ZPLATFORM, ZNAME FROM ZCOREDEVICE LIMIT 10").fetchall()
                    ]
                except sqlite3.OperationalError:
                    pass
            finally:
                _close_sqlite_readonly(conn, tmp)
        except Exception as e:
            entry["readable"] = False
            entry["error"] = str(e)
        info["rmadmin"].append(entry)

    try:
        biome_rows, biome_gaps, sync_times = read_biome_app_usage_detailed()
        by_dev: dict[str, dict] = {}
        for r in biome_rows:
            d = by_dev.setdefault(r.device_id or "?", {
                "model": r.device_model, "rows": 0, "total_min": 0, "dates": set(),
                "last_apple_sync": sync_times.get(r.device_id or ""),
            })
            d["rows"] += 1
            d["total_min"] += r.duration_seconds // 60
            d["dates"].add(r.start.date().isoformat())
        for d in by_dev.values():
            d["dates"] = sorted(d["dates"])[-10:]
        bundle_totals: dict[str, int] = {}
        latest_per_dev: dict[str, str] = {}
        for r in biome_rows:
            bundle_totals[r.bundle_id] = bundle_totals.get(r.bundle_id, 0) + r.duration_seconds
            end_iso = r.end.isoformat(timespec="seconds")
            k = f"{r.device_model or r.device_id}"
            if k not in latest_per_dev or end_iso > latest_per_dev[k]:
                latest_per_dev[k] = end_iso
        top_bundles = sorted(bundle_totals.items(), key=lambda x: -x[1])[:30]
        seen_gap: dict[str, str] = {}
        recent_gaps = [
            g.to_dict(_device_label(g.device_id, g.device_model, seen_gap))
            for g in biome_gaps[-20:]
        ]
        info["biome"] = {
            "readable": True,
            "latest_event_per_device": latest_per_dev,
            "last_apple_sync_per_device": sync_times,
            "recent_telemetry_gaps": recent_gaps,
            "top_raw_bundles": [[b, round(s / 60, 1), friendly_app_name(b)] for b, s in top_bundles],
            "parsed_remote_devices": by_dev,
        }
    except Exception as e:
        info["biome"] = {"readable": False, "error": str(e)}

    return info


def import_screentime(memory, db_path: Path | None = None, min_seconds: int = 1) -> dict:
    """Read cross-device Screen Time usage and merge it into the journal, per day.

    Checks ``knowledgeC.db`` first, then macOS 14+/26+ Biome remote ``App.InFocus`` streams,
    then ``RMAdminStore`` stores. Never raises.
    """
    rows: list[UsageRow] = []
    gaps: list[TelemetryGap] = []
    sync_times: dict[str, str] = {}
    available = False
    last_err = None
    try:
        rows = read_app_usage(db_path)
        available = True
    except ScreenTimeUnavailable as e:
        last_err = str(e)

    if db_path is None and not rows:
        try:
            biome_rows, biome_gaps, biome_sync = read_biome_app_usage_detailed()
            if biome_rows:
                rows = biome_rows
                gaps = biome_gaps
                sync_times = biome_sync
                available = True
        except ScreenTimeUnavailable as e:
            last_err = last_err or str(e)

    if db_path is None and not rows:
        rm_rows = read_rmadmin_usage()
        if rm_rows:
            rows = rm_rows
            available = True

    if not available:
        return {
            "available": False, "imported": 0, "days": [], "devices": [],
            "gaps_by_day": {}, "error": last_err,
        }

    seen: dict[str, str] = {}
    dev_meta: dict[str, dict] = {}
    for r in rows:
        tag = _device_label(r.device_id or "unknown", r.device_model, seen)
        info = dev_meta.setdefault(tag, {
            "source": tag,
            "model": r.device_model or "",
            "rows": 0,
            "total_seconds": 0,
            "latest_event": None,
            "last_apple_sync": sync_times.get(r.device_id or ""),
        })
        info["rows"] += 1
        info["total_seconds"] += r.duration_seconds
        end_iso = r.end.isoformat(timespec="seconds")
        if not info["latest_event"] or end_iso > info["latest_event"]:
            info["latest_event"] = end_iso

    gaps_by_day: dict[str, list[dict]] = {}
    for g in gaps:
        tag = _device_label(g.device_id or "unknown", g.device_model, seen)
        for seg_start, seg_end in _split_midnight(g.start, g.next_event):
            seg_secs = int((seg_end - seg_start).total_seconds())
            if seg_secs < 60:
                continue
            day = seg_start.date().isoformat()
            gaps_by_day.setdefault(day, []).append({
                "source": tag,
                "date": day,
                "bundle_id": g.bundle_id,
                "app_name": friendly_app_name(g.bundle_id),
                "start": seg_start.isoformat(timespec="seconds"),
                "next_event": seg_end.isoformat(timespec="seconds"),
                "gap_seconds": seg_secs,
                "reason": g.reason,
            })

    by_day = usage_to_blocks_by_day(rows, min_seconds=min_seconds)
    imported = 0
    for day, blocks in by_day.items():
        imported += memory.store.replace_imported_blocks(day, blocks)
    return {
        "available": True,
        "imported": imported,
        "days": sorted(by_day),
        "devices": sorted(dev_meta.values(), key=lambda d: d["source"]),
        "gaps_by_day": gaps_by_day,
        "error": None,
    }


def probe(db_path: Path | None = None) -> int:
    """Human-readable feasibility check: print cross-device usage found."""
    path = db_path or knowledgec_path()
    print(f"knowledgeC: {path}")
    print(f"this Mac's hardware UUID: {local_device_uuid()}")
    try:
        rows = read_app_usage(path)
    except ScreenTimeUnavailable as e:
        print(f"\nNOT READABLE — {e}")
        print("Grant Daylook Full Disk Access in System Settings → "
              "Privacy & Security → Full Disk Access, and enable Screen Time → Share Across "
              "Devices, then re-run.")
        return 1
    if not rows:
        print("\nReadable, but no non-Mac usage rows found yet. Confirm Share Across Devices "
              "is on across your Mac, iPhone, and iPad and give iCloud a few minutes to sync.")
        return 2
    seen: dict[str, str] = {}
    by_dev: dict[str, int] = {}
    models: dict[str, str] = {}
    for r in rows:
        tag = _device_label(r.device_id or "unknown", r.device_model, seen)
        by_dev[tag] = by_dev.get(tag, 0) + r.duration_seconds
        if r.device_model:
            models[tag] = r.device_model
    print(f"\nFound {len(rows)} non-Mac usage rows across {len(by_dev)} device(s):")
    for tag, secs in sorted(by_dev.items()):
        print(f"  {tag:10s} ({models.get(tag, 'unknown model')})  {secs // 60} min total")
    print("\nSample (most recent 10):")
    for r in sorted(rows, key=lambda r: r.start)[-10:]:
        tag = seen.get(r.device_id or "unknown", "iphone")
        print(f"  {r.start:%Y-%m-%d %H:%M}  [{tag}] {friendly_app_name(r.bundle_id):<16} "
              f"{r.duration_seconds // 60}m")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Import iPhone/iPad Screen Time usage (Phase 3).")
    ap.add_argument("--probe", action="store_true",
                    help="feasibility check: print cross-device usage found (needs Full Disk Access)")
    args = ap.parse_args()
    if args.probe:
        return probe()
    from daylook.agents.memory import MemoryAgent
    mem = MemoryAgent()
    try:
        result = import_screentime(mem)
    finally:
        mem.close()
    print(result)
    return 0 if result["available"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
