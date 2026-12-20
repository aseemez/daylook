"""SQLite data layer — Daylook's long-term memory.

A thin, dependency-free store over the schema in CLAUDE.md (``days`` + ``blocks``). It knows
nothing about agents or models — just rows in and rows out — so the Memory Agent that wraps it
can later be lifted into its own service without dragging pipeline state along.

``source_event_ids`` is persisted as a JSON array; it's how ``eval.py`` proves every block
traces back to real captured events.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from daylook import config

_SCHEMA = """
CREATE TABLE IF NOT EXISTS days (
    date       TEXT PRIMARY KEY,
    writeup    TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS blocks (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    date             TEXT NOT NULL,
    start            TIMESTAMP NOT NULL,
    end              TIMESTAMP NOT NULL,
    label            TEXT NOT NULL,
    -- 1-2 concrete sentences of what actually happened in the block (Analyst-written from
    -- the screenshots; '' when there's nothing beyond the label). The journal's substance.
    detail           TEXT NOT NULL DEFAULT '',
    app_name         TEXT NOT NULL,
    category         TEXT,
    duration_seconds INTEGER,
    source_event_ids TEXT NOT NULL,
    -- 1 = the user added/edited this block by hand in the calendar; 0 = derived by the pipeline.
    -- Manual blocks survive re-processing of the same day (save_day only clears derived ones).
    manual           INTEGER NOT NULL DEFAULT 0,
    -- Where the block came from: 'mac' = this Mac's native capture (the pipeline), or a device
    -- name ('iphone'/'ipad') for blocks imported from Screen Time cross-device usage. Only
    -- 'mac' pipeline blocks are cleared on re-processing; imported/manual blocks persist.
    source           TEXT NOT NULL DEFAULT 'mac'
);
CREATE INDEX IF NOT EXISTS idx_blocks_date ON blocks(date);
"""

# Columns added after the first release; applied on connect so existing dev/real DBs upgrade
# in place (SQLite has no "ADD COLUMN IF NOT EXISTS", so we probe pragma table_info first).
_MIGRATIONS = [
    ("blocks", "manual", "ALTER TABLE blocks ADD COLUMN manual INTEGER NOT NULL DEFAULT 0"),
    ("blocks", "detail", "ALTER TABLE blocks ADD COLUMN detail TEXT NOT NULL DEFAULT ''"),
    ("blocks", "source", "ALTER TABLE blocks ADD COLUMN source TEXT NOT NULL DEFAULT 'mac'"),
]


class Store:
    """Row-level access to the journal database. One instance owns one connection."""

    def __init__(self, path: Path | str | None = None):
        self.path = str(path) if path is not None else str(config.sqlite_path())
        if self.path != ":memory:":
            config.ensure_dirs()
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=5000")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(_SCHEMA)
        self.conn.execute("CREATE TABLE IF NOT EXISTS suppressed_events (event_id TEXT PRIMARY KEY)")
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        """Bring an older DB up to the current schema without dropping data."""
        for table, column, ddl in _MIGRATIONS:
            cols = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            if column not in cols:
                self.conn.execute(ddl)

    def close(self) -> None:
        self.conn.close()

    # --- writes ---

    def save_day(self, date: str, writeup: str, blocks: list[dict]) -> None:
        """Upsert a day's writeup and replace its blocks. Idempotent per date."""
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.conn:  # transaction
            self.conn.execute(
                "INSERT INTO days(date, writeup, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(date) DO UPDATE SET writeup=excluded.writeup, "
                "created_at=excluded.created_at",
                (date, writeup, now),
            )
            existing = self.get_blocks(date)
            suppressed = {r[0] for r in self.conn.execute("SELECT event_id FROM suppressed_events")}
            protected = suppressed | {eid for b in existing if b["manual"] for eid in b["source_event_ids"]}
            def identity(block):
                ids = block.get("source_event_ids", [])
                return (block["start"], block["app_name"], ids[0] if ids else "")
            prior = {identity(b): b["id"] for b in existing if not b["manual"] and b["source"] == "mac"}
            retained = set()
            for b in blocks:
                if protected.intersection(b.get("source_event_ids", [])):
                    continue
                values = (b["start"], b["end"], b["label"], b.get("detail") or "",
                          b["app_name"], b.get("category"), b.get("duration_seconds"),
                          json.dumps(b.get("source_event_ids", [])))
                block_id = prior.get(identity(b))
                if block_id is not None:
                    self.conn.execute("UPDATE blocks SET start=?, end=?, label=?, detail=?, app_name=?, "
                                      "category=?, duration_seconds=?, source_event_ids=? WHERE id=?",
                                      (*values, block_id))
                    retained.add(block_id)
                else:
                    self.conn.execute("INSERT INTO blocks(date,start,end,label,detail,app_name,category,"
                                      "duration_seconds,source_event_ids,manual,source) "
                                      "VALUES (?,?,?,?,?,?,?,?,?,0,'mac')", (date, *values))
            obsolete = set(prior.values()) - retained
            self.conn.executemany("DELETE FROM blocks WHERE id=?", [(bid,) for bid in obsolete])

    # --- reads ---

    def get_day(self, date: str) -> dict | None:
        row = self.conn.execute(
            "SELECT date, writeup, created_at FROM days WHERE date = ?", (date,)
        ).fetchone()
        return dict(row) if row else None

    def get_blocks(self, date: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, date, start, end, label, detail, app_name, category, duration_seconds, "
            "source_event_ids, manual, source FROM blocks WHERE date = ? ORDER BY start", (date,)
        ).fetchall()
        return [self._block_row(r) for r in rows]

    def get_block(self, block_id: int) -> dict | None:
        row = self.conn.execute(
            "SELECT id, date, start, end, label, detail, app_name, category, duration_seconds, "
            "source_event_ids, manual, source FROM blocks WHERE id = ?", (block_id,)
        ).fetchone()
        return self._block_row(row) if row else None

    def list_dates(self) -> list[str]:
        rows = self.conn.execute("SELECT date FROM days ORDER BY date").fetchall()
        return [r["date"] for r in rows]

    def dates_with_content(self) -> list[str]:
        """Every date that has *either* a saved writeup or any block (incl. manual-only days),
        so a day the user built purely by hand still shows up in the journal list."""
        rows = self.conn.execute(
            "SELECT date FROM days UNION SELECT DISTINCT date FROM blocks"
        ).fetchall()
        return sorted({r["date"] for r in rows})

    def time_by_category(self, date: str) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT category, SUM(duration_seconds) AS secs FROM blocks "
            "WHERE date = ? GROUP BY category", (date,)
        ).fetchall()
        return {r["category"]: int(r["secs"] or 0) for r in rows}

    def time_by_app(self, date: str) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT app_name, SUM(duration_seconds) AS secs FROM blocks "
            "WHERE date = ? GROUP BY app_name ORDER BY secs DESC", (date,)
        ).fetchall()
        return {r["app_name"]: int(r["secs"] or 0) for r in rows}

    def find_blocks_by_app(self, app_name: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, date, start, end, label, detail, app_name, category, duration_seconds, "
            "source_event_ids, manual, source FROM blocks WHERE app_name = ? ORDER BY date, start",
            (app_name,),
        ).fetchall()
        return [self._block_row(r) for r in rows]

    # --- manual block editing (user-authored calendar entries) ---

    def add_block(
        self,
        date: str,
        start: str,
        end: str,
        label: str,
        app_name: str,
        category: str | None,
        duration_seconds: int,
        manual: bool = True,
        detail: str = "",
        source: str = "mac",
    ) -> int:
        """Insert a single block and return its new id. Used for user-added calendar entries;
        such blocks carry ``source_event_ids=[]`` (they trace to the user, not to capture)."""
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO blocks(date, start, end, label, detail, app_name, category, "
                "duration_seconds, source_event_ids, manual, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (date, start, end, label, detail or "", app_name, category, duration_seconds,
                 json.dumps([]), 1 if manual else 0, source or "mac"),
            )
            return int(cur.lastrowid)

    _EDITABLE = {"start", "end", "label", "detail", "app_name", "category", "duration_seconds"}

    def update_block(self, block_id: int, **fields) -> bool:
        """Update selected columns of one block. Returns False if the id doesn't exist."""
        cols = {k: v for k, v in fields.items() if k in self._EDITABLE and v is not None}
        if not cols:
            return self.get_block(block_id) is not None
        assignments = ", ".join(f"{k} = ?" for k in cols)
        with self.conn:
            cur = self.conn.execute(
                f"UPDATE blocks SET {assignments}, manual = 1 WHERE id = ?",
                (*cols.values(), block_id),
            )
            return cur.rowcount > 0

    def delete_block(self, block_id: int) -> bool:
        """Remove one block by id. Returns False if it didn't exist."""
        with self.conn:
            block = self.get_block(block_id)
            if block:
                self.conn.executemany("INSERT OR IGNORE INTO suppressed_events(event_id) VALUES (?)",
                                      [(eid,) for eid in block["source_event_ids"]])
            cur = self.conn.execute("DELETE FROM blocks WHERE id = ?", (block_id,))
            return cur.rowcount > 0

    def replace_imported_blocks(self, date: str, blocks: list[dict]) -> int:
        """Idempotently replace a day's cross-device (non-'mac') imported blocks.

        Screen Time import runs hourly, so it must overwrite its previous output for the day
        rather than pile up duplicates. Clears every non-manual block on ``date`` whose source
        isn't this Mac's native capture, then inserts ``blocks`` (each carries its own
        ``source`` like 'iphone'/'ipad'). Mac pipeline blocks and manual edits are untouched.
        Returns the number inserted.
        """
        with self.conn:
            self.conn.execute(
                "DELETE FROM blocks WHERE date = ? AND manual = 0 AND source <> 'mac'", (date,))
            self.conn.executemany(
                "INSERT INTO blocks(date, start, end, label, detail, app_name, category, "
                "duration_seconds, source_event_ids, manual, source) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)",
                [
                    (
                        date, b["start"], b["end"], b["label"], b.get("detail") or "",
                        b.get("app_name") or "", b.get("category") or "other",
                        b.get("duration_seconds"), json.dumps([]), b.get("source") or "iphone",
                    )
                    for b in blocks
                ],
            )
            return len(blocks)

    @staticmethod
    def _block_row(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["source_event_ids"] = json.loads(d["source_event_ids"])
        if "manual" in d:
            d["manual"] = bool(d["manual"])
        return d
