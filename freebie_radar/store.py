"""SQLite persistence on the Sprite's disk.

The Sprite filesystem survives sleeps and restarts, so the radar's memory
(deals seen, scan history, last briefing) lives in a local SQLite file.
Dedupe is by source + canonical URL, so re-scanning never duplicates a
deal; it only refreshes `last_seen` and any changed fields.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime, timezone

from .models import Deal, score_deal

SCHEMA = """
CREATE TABLE IF NOT EXISTS deals (
    dedupe_key  TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    url         TEXT NOT NULL,
    source      TEXT NOT NULL,
    category    TEXT NOT NULL,
    description TEXT DEFAULT '',
    worth       TEXT DEFAULT '',
    worth_value REAL DEFAULT 0,
    ends_at     TEXT DEFAULT '',
    verified    INTEGER DEFAULT 0,
    score       REAL DEFAULT 0,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scans (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    found       INTEGER DEFAULT 0,
    new_deals   INTEGER DEFAULT 0,
    report_json TEXT DEFAULT '[]',
    summary     TEXT DEFAULT '',
    summary_via TEXT DEFAULT ''
);
"""


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: str | None = None):
        self.path = path or os.environ.get("RADAR_DB", "freebie-radar.db")
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def upsert_deals(self, deals: list[Deal]) -> int:
        """Insert/refresh deals; returns how many were genuinely new."""
        now = utcnow_iso()
        new_count = 0
        with self._lock:
            for deal in deals:
                deal.score = score_deal(deal)
                existing = self._conn.execute(
                    "SELECT first_seen FROM deals WHERE dedupe_key = ?",
                    (deal.dedupe_key,)).fetchone()
                if existing is None:
                    new_count += 1
                    first_seen = now
                else:
                    first_seen = existing["first_seen"]
                self._conn.execute(
                    """INSERT INTO deals (dedupe_key, title, url, source,
                           category, description, worth, worth_value, ends_at,
                           verified, score, first_seen, last_seen)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(dedupe_key) DO UPDATE SET
                           title=excluded.title, url=excluded.url,
                           category=excluded.category,
                           description=excluded.description,
                           worth=excluded.worth,
                           worth_value=excluded.worth_value,
                           ends_at=excluded.ends_at,
                           verified=excluded.verified,
                           score=excluded.score,
                           last_seen=excluded.last_seen""",
                    (deal.dedupe_key, deal.title, deal.url, deal.source,
                     deal.category, deal.description, deal.worth,
                     deal.worth_value, deal.ends_at, int(deal.verified),
                     deal.score, first_seen, now))
            self._conn.commit()
        return new_count

    def list_deals(self, limit: int = 60, include_expired: bool = False) -> list[Deal]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM deals ORDER BY score DESC, last_seen DESC LIMIT ?",
                (limit * 2,)).fetchall()
        deals = []
        for row in rows:
            deal = Deal(
                title=row["title"], url=row["url"], source=row["source"],
                category=row["category"], description=row["description"],
                worth=row["worth"], worth_value=row["worth_value"],
                ends_at=row["ends_at"], verified=bool(row["verified"]),
                first_seen=row["first_seen"], last_seen=row["last_seen"],
                score=row["score"])
            # Re-score at read time so urgency/expired status stays truthful.
            deal.score = score_deal(deal)
            if not include_expired and deal.score < -500:
                continue
            deals.append(deal)
        deals.sort(key=lambda d: d.score, reverse=True)
        return deals[:limit]

    def record_scan(self, started_at: str, found: int, new_deals: int,
                    report_json: str, summary: str, summary_via: str) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT INTO scans (started_at, finished_at, found,
                       new_deals, report_json, summary, summary_via)
                   VALUES (?,?,?,?,?,?,?)""",
                (started_at, utcnow_iso(), found, new_deals,
                 report_json, summary, summary_via))
            self._conn.commit()

    def last_scan(self) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM scans ORDER BY id DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    def counts(self) -> dict:
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) c FROM deals").fetchone()["c"]
            scans = self._conn.execute("SELECT COUNT(*) c FROM scans").fetchone()["c"]
        return {"deals": total, "scans": scans}
