"""Screen Time cross-device import (Phase 3) — tested against a synthetic knowledgeC DB.

We never touch the user's real ``knowledgeC.db`` (it's TCC-protected and personal). Instead we
build a tiny SQLite with the same shape the reader queries (``ZOBJECT`` + ``ZSOURCE``, stream
``/app/usage``, Mac-absolute timestamps) and prove: the reader drops this Mac's own rows,
extracts the other devices', converts to day-grouped blocks, and that imported blocks coexist
with — and survive re-processing of — the Mac pipeline's blocks.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

import pytest

from daylook.capture_script import screentime_import as st
from daylook.storage.sqlite import Store

_MAC_EPOCH_OFFSET = 978307200
MAC_UUID = "MAC-LOCAL-UUID"
IPHONE_UUID = "IPHONE-UUID-1"


def _mac_abs(y, mo, d, h, mi) -> float:
    return datetime(y, mo, d, h, mi, 0).timestamp() - _MAC_EPOCH_OFFSET


def _build_knowledgec(path) -> None:
    conn = sqlite3.connect(path)
    conn.executescript(
        "CREATE TABLE ZSOURCE (Z_PK INTEGER PRIMARY KEY, ZDEVICEID TEXT);"
        "CREATE TABLE ZOBJECT (Z_PK INTEGER PRIMARY KEY, ZSTREAMNAME TEXT, ZVALUESTRING TEXT,"
        " ZSTARTDATE REAL, ZENDDATE REAL, ZSOURCE INTEGER);"
    )
    conn.execute("INSERT INTO ZSOURCE(Z_PK, ZDEVICEID) VALUES (1, ?)", (MAC_UUID,))
    conn.execute("INSERT INTO ZSOURCE(Z_PK, ZDEVICEID) VALUES (2, ?)", (IPHONE_UUID,))
    rows = [
        # iPhone: Instagram 25m, YouTube 40m, TikTok 30s (sub-minute → dropped in blocks).
        ("/app/usage", "com.burbn.instagram", _mac_abs(2026, 7, 25, 10, 0), _mac_abs(2026, 7, 25, 10, 25), 2),
        ("/app/usage", "com.google.ios.youtube", _mac_abs(2026, 7, 25, 11, 0), _mac_abs(2026, 7, 25, 11, 40), 2),
        ("/app/usage", "com.zhiliaoapp.musically", _mac_abs(2026, 7, 25, 12, 0), _mac_abs(2026, 7, 25, 12, 0) + 30, 2),
        # This Mac's own usage — must be EXCLUDED (already captured natively).
        ("/app/usage", "com.apple.dt.Xcode", _mac_abs(2026, 7, 25, 9, 0), _mac_abs(2026, 7, 25, 10, 0), 1),
    ]
    conn.executemany(
        "INSERT INTO ZOBJECT(ZSTREAMNAME, ZVALUESTRING, ZSTARTDATE, ZENDDATE, ZSOURCE) "
        "VALUES (?, ?, ?, ?, ?)", rows,
    )
    conn.commit()
    conn.close()


@pytest.fixture
def kc(tmp_path, monkeypatch):
    path = tmp_path / "knowledgeC.db"
    _build_knowledgec(path)
    monkeypatch.setattr(st, "local_device_uuid", lambda: MAC_UUID)
    return path


def test_reader_excludes_this_mac_and_reads_the_phone(kc):
    rows = st.read_app_usage(kc)
    assert {r.bundle_id for r in rows} == {
        "com.burbn.instagram", "com.google.ios.youtube", "com.zhiliaoapp.musically",
    }
    assert all(r.device_id == IPHONE_UUID for r in rows)  # Mac's Xcode row excluded
    inst = next(r for r in rows if r.bundle_id == "com.burbn.instagram")
    assert inst.duration_seconds == 25 * 60


def test_usage_becomes_day_grouped_badged_blocks(kc):
    by_day = st.usage_to_blocks_by_day(st.read_app_usage(kc))
    assert list(by_day) == ["2026-07-25"]
    blocks = by_day["2026-07-25"]
    labels = [b["label"] for b in blocks]
    assert any("Instagram" in l and l.startswith("📱") for l in labels)
    assert any("YouTube" in l for l in labels)
    assert all("TikTok" not in l for l in labels)          # 30s row dropped as noise
    assert all(b["source"] == "iphone" for b in blocks)
    assert all(b["category"] == "other" for b in blocks)   # we report, we don't judge


def test_import_coexists_with_and_survives_mac_reprocessing(kc, tmp_path, monkeypatch):
    monkeypatch.setenv("DAYLOOK_HOME", str(tmp_path))
    store = Store(tmp_path / "j.sqlite")

    class _Mem:  # minimal stand-in for MemoryAgent (import only touches .store)
        pass
    mem = _Mem(); mem.store = store

    res = st.import_screentime(mem, db_path=kc)
    assert res["available"] and res["imported"] >= 2
    got = store.get_blocks("2026-07-25")
    assert got and all(b["source"] == "iphone" for b in got)

    # The Mac pipeline saves its own day → imported phone blocks must NOT be wiped.
    store.save_day("2026-07-25", "mac writeup", [{
        "start": "2026-07-25T14:00:00", "end": "2026-07-25T15:00:00", "duration_seconds": 3600,
        "label": "Coding", "category": "coding", "app_name": "Cursor", "source_event_ids": ["e1"],
    }])
    after = store.get_blocks("2026-07-25")
    sources = {b["source"] for b in after}
    assert sources == {"mac", "iphone"}

    # Re-importing replaces (idempotent) — no duplicate phone blocks pile up.
    st.import_screentime(mem, db_path=kc)
    phone = [b for b in store.get_blocks("2026-07-25") if b["source"] == "iphone"]
    assert len(phone) == len([b for b in got])
    store.close()


def test_unavailable_db_is_a_quiet_no_op(tmp_path):
    # A missing/denied DB (the pre-Full-Disk-Access reality) must report unavailable, not raise.
    class _Mem:
        pass
    mem = _Mem(); mem.store = Store(tmp_path / "j.sqlite")
    res = st.import_screentime(mem, db_path=tmp_path / "nope.db")
    assert res["available"] is False and res["imported"] == 0
    mem.store.close()


def _make_segb2(records: list[tuple[float, bytes]]) -> bytes:
    """Build a valid synthetic Apple Biome SEGB v2 segment file."""
    import struct
    body = bytearray()
    trailers = []
    for ts, payload in records:
        while len(body) % 4 != 0:
            body.append(0)
        body += struct.pack("<II", 0, 10) + payload
        trailers.append(struct.pack("<IId", len(body), 1, ts))
    while len(body) % 4 != 0:
        body.append(0)
    header = struct.pack("<4sId16s", b"SEGB", len(records), records[0][0], b"\x00" * 16)
    return header + bytes(body) + b"".join(reversed(trailers))


def _pb_infocus(bundle_id: str, ts: float, starting: bool) -> bytes:
    import struct
    out = bytearray([0x10, 0x01, 0x18, 1 if starting else 0])
    out += bytes([0x21]) + struct.pack("<d", ts)
    b = bundle_id.encode("utf-8")
    out += bytes([0x32, len(b)]) + b
    return bytes(out)


def test_biome_segb2_parses_remote_iphone_and_ipad(tmp_path):
    t0 = _mac_abs(2026, 12, 15, 21, 0)
    t1 = _mac_abs(2026, 12, 15, 21, 20)
    t2 = _mac_abs(2026, 12, 15, 21, 5)
    t3 = _mac_abs(2026, 12, 15, 21, 15)

    iphone_dir = tmp_path / "streams/restricted/App.InFocus/remote/IPHONE-UUID"
    ipad_dir = tmp_path / "streams/restricted/App.InFocus/remote/IPAD-UUID"
    iphone_dir.mkdir(parents=True)
    ipad_dir.mkdir(parents=True)

    (iphone_dir / "001").write_bytes(_make_segb2([
        (t0, _pb_infocus("com.atebits.Tweetie2", t0, True)),
        (t1, _pb_infocus("com.atebits.Tweetie2", t1, False)),
    ]))
    (ipad_dir / "001").write_bytes(_make_segb2([
        (t2, _pb_infocus("com.goodnotesapp.x", t2, True)),
        (t3, _pb_infocus("com.goodnotesapp.x", t3, False)),
    ]))

    rows = st.read_biome_app_usage(tmp_path)
    assert len(rows) == 2
    by_day = st.usage_to_blocks_by_day(rows, min_seconds=15)
    assert set(by_day) == {"2026-12-15"}
    summary = {(b["source"], b["app_name"]): b["duration_seconds"] for b in by_day["2026-12-15"]}
    assert summary == {("iphone", "X"): 1200, ("ipad", "GoodNotes"): 600}


def test_biome_unclosed_sessions_short_vs_long_gap_and_sync_time(tmp_path):
    t0 = _mac_abs(2026, 12, 13, 12, 39)
    # Brief unclosed WeChat (11s) closed by Chess start; then Chess never stops until Passbook 4h26m later
    t_chess = t0 + 11
    t_passbook = t_chess + 4 * 3600 + 26 * 60
    t_passbook_end = t_passbook + 52
    # Equal-timestamp START then STOP must NOT invert order
    t_same = t_passbook_end + 10

    iphone_dir = tmp_path / "streams/restricted/App.InFocus/remote/IPHONE-UUID"
    iphone_dir.mkdir(parents=True)
    (iphone_dir / "001").write_bytes(_make_segb2([
        (t0, _pb_infocus("com.tencent.xin", t0, True)),
        (t_chess, _pb_infocus("com.chess.iphone", t_chess, True)),
        (t_passbook, _pb_infocus("com.apple.Passbook", t_passbook, True)),
        (t_passbook_end, _pb_infocus("com.apple.Passbook", t_passbook_end, False)),
        (t_same, _pb_infocus("com.apple.camera", t_same, True)),
        (t_same, _pb_infocus("com.apple.camera", t_same, False)),
    ]))

    # Create WAL-mode sync.db with DevicePeer.last_sync_date
    sync_dir = tmp_path / "sync"
    sync_dir.mkdir(parents=True)
    sync_db = sync_dir / "sync.db"
    conn = sqlite3.connect(sync_db)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE DevicePeer (device_identifier TEXT, platform INTEGER, last_sync_date REAL)")
    sync_epoch = datetime(2026, 12, 15, 11, 37, 13).timestamp()
    conn.execute("INSERT INTO DevicePeer VALUES (?, ?, ?)", ("IPHONE-UUID", 2, sync_epoch))
    conn.commit()
    conn.close()

    rows, gaps, sync_times = st.read_biome_app_usage_detailed(tmp_path)
    # Short unclosed WeChat (11s) recovered + Passbook (52s) paired; 4h26m Chess NOT fabricated!
    by_bundle = {r.bundle_id: r.duration_seconds for r in rows}
    assert by_bundle == {"com.tencent.xin": 11, "com.apple.Passbook": 52}
    # Long unclosed Chess reported as TelemetryGap
    assert len(gaps) == 1
    assert gaps[0].bundle_id == "com.chess.iphone"
    assert gaps[0].gap_seconds == 4 * 3600 + 26 * 60
    assert gaps[0].reason == "unclosed_session"
    # Sync timestamp read cleanly from WAL sync.db
    assert sync_times["IPHONE-UUID"] == "2026-12-15T11:37:13"
    # import_screentime preserves short real sessions (>= 1s)
    by_day = st.usage_to_blocks_by_day(rows, min_seconds=1)
    assert sum(b["duration_seconds"] for b in by_day["2026-12-13"]) == 63


def test_biome_allows_five_hour_paired_session_and_manual_source_tag(tmp_path):
    t0 = _mac_abs(2026, 12, 13, 12, 39)
    t1 = t0 + 5 * 3600  # 5-hour continuous Chess marathon with real STOP
    iphone_dir = tmp_path / "streams/restricted/App.InFocus/remote/IPHONE-UUID"
    iphone_dir.mkdir(parents=True)
    (iphone_dir / "001").write_bytes(_make_segb2([
        (t0, _pb_infocus("com.chess.iphone", t0, True)),
        (t1, _pb_infocus("com.chess.iphone", t1, False)),
    ]))
    rows, gaps, _ = st.read_biome_app_usage_detailed(tmp_path)
    assert len(rows) == 1 and rows[0].duration_seconds == 5 * 3600
    assert gaps == []

    store = Store(tmp_path / "j.sqlite")
    bid = store.add_block(
        "2026-12-13", "2026-12-13T12:39:17", "2026-12-13T17:05:01",
        "📱 Chess", "Chess", "other", 15944, manual=True, source="iphone",
    )
    blk = store.get_block(bid)
    assert blk["source"] == "iphone" and blk["manual"] == 1
    store.close()


def test_midnight_crossing_gap_splits_across_both_days(tmp_path, monkeypatch):
    t0 = _mac_abs(2026, 12, 15, 22, 27)
    t1 = _mac_abs(2026, 12, 16, 0, 28)
    iphone_dir = tmp_path / "streams/restricted/App.InFocus/remote/IPHONE-UUID"
    iphone_dir.mkdir(parents=True)
    (iphone_dir / "001").write_bytes(_make_segb2([
        (t0, _pb_infocus("com.chess.iphone", t0, True)),
        (t1, _pb_infocus("com.apple.SleepLockScreen", t1, True)),
        (t1 + 5, _pb_infocus("com.apple.Preferences", t1 + 5, True)),
        (t1 + 40, _pb_infocus("com.apple.Preferences", t1 + 40, False)),
    ]))

    monkeypatch.setattr(st, "biome_root", lambda: tmp_path)
    monkeypatch.setattr(st, "read_app_usage", lambda _p=None: [])
    store = Store(tmp_path / "j.sqlite")

    class _Mem:
        pass
    mem = _Mem()
    mem.store = store
    res = st.import_screentime(mem)
    assert "2026-12-15" in res["gaps_by_day"]
    assert "2026-12-16" in res["gaps_by_day"]
    g15 = res["gaps_by_day"]["2026-12-15"][0]
    g16 = res["gaps_by_day"]["2026-12-16"][0]
    assert g15["start"] == "2026-12-15T22:27:00" and g15["next_event"] == "2026-12-16T00:00:00"
    assert g16["start"] == "2026-12-16T00:00:00" and g16["next_event"] == "2026-12-16T00:28:00"
    assert g16["gap_seconds"] == 28 * 60
    store.close()
