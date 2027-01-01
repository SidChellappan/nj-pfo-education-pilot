"""Persist validated report versions and refresh runs in a local SQLite database."""

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import logging
from pathlib import Path
import sqlite3

from .monitor_sources import ARCHIVES_BY_URL, discover_reports, download_report, extract_report, fiscal_year


LOGGER = logging.getLogger(__name__)
SCHEMA = """
CREATE TABLE IF NOT EXISTS report_versions (
    start_year INTEGER NOT NULL,
    version INTEGER NOT NULL,
    url TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    metadata TEXT NOT NULL,
    PRIMARY KEY (start_year, version)
);
CREATE TABLE IF NOT EXISTS refresh_runs (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('success', 'failed')),
    detail TEXT NOT NULL
);
"""


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=60)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
        yield db
    finally:
        db.close()


def current_versions(db):
    return list(db.execute("""
        SELECT report.* FROM report_versions AS report
        JOIN (
            SELECT start_year, max(version) AS version FROM report_versions GROUP BY start_year
        ) AS active USING(start_year, version)
        ORDER BY start_year
    """))


def latest_status(db):
    last_attempt = db.execute("SELECT * FROM refresh_runs ORDER BY id DESC LIMIT 1").fetchone()
    last_success = db.execute("""
        SELECT finished_at FROM refresh_runs WHERE status = 'success' ORDER BY id DESC LIMIT 1
    """).fetchone()
    return {
        "last_attempt": dict(last_attempt) if last_attempt else None,
        "last_success": last_success["finished_at"] if last_success else None,
    }


def finish_run(db, start, status, detail):
    db.execute("""
        INSERT INTO refresh_runs (started_at, finished_at, status, detail)
        VALUES (?, ?, ?, ?)
    """, (start, utc_now(), status, detail))


def refresh(database, discover=discover_reports, fetch=download_report, extract=extract_report):
    """Update the entire snapshot together. A failed attempt only adds a run log."""
    started_at = utc_now()
    with connect(database) as db:
        # One refresh writer at a time. WAL lets the demo read the previous verified snapshot.
        db.execute("BEGIN IMMEDIATE")
        db.execute("SAVEPOINT refresh_data")
        try:
            active = {row["start_year"]: row for row in current_versions(db)}
            discovered = discover()
            if not discovered:
                raise ValueError("Discovery returned no Princeton reports.")
            # Continue checking known reports when they age out of the current NJDOE index.
            reports = {year: row["url"] for year, row in active.items()} | discovered
            counts = {"added": 0, "revised": 0, "unchanged": 0}
            for year, url in sorted(reports.items()):
                previous = active.get(year)
                archive = ARCHIVES_BY_URL.get(url)
                if archive and previous and previous["url"] == url and previous["sha256"] == archive.checksum:
                    counts["unchanged"] += 1
                    continue
                content = fetch(url)
                checksum = sha256(content).hexdigest()
                if archive and checksum != archive.checksum:
                    raise ValueError(f"Archived NJDOE PDF checksum changed: {url}")
                if previous and previous["sha256"] == checksum and previous["url"] == url:
                    counts["unchanged"] += 1
                    continue
                report = extract(content, year)
                if previous:
                    last_report = json.loads(previous["metadata"])
                    published_rows = {(row["category"], row["stage"])
                                      for row in report["rows"] if row["amount"] is not None}
                    lost_rows = {(row["category"], row["stage"])
                                 for row in last_report["rows"] if row["amount"] is not None} - published_rows
                    if lost_rows:
                        raise ValueError(f"{fiscal_year(year)} revision lost {len(lost_rows)} published values; review the PDF.")
                version = previous["version"] + 1 if previous else 1
                db.execute("""
                    INSERT INTO report_versions
                        (start_year, version, url, sha256, retrieved_at, metadata)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (year, version, url, checksum, utc_now(), json.dumps(report)))
                counts["revised" if previous else "added"] += 1
            detail = f"{counts['added']} added, {counts['revised']} revised, {counts['unchanged']} unchanged."
        except Exception as exc:
            db.execute("ROLLBACK TO refresh_data")
            detail = f"{type(exc).__name__}: {exc}"
            finish_run(db, started_at, "failed", detail)
            db.commit()
            LOGGER.error("Refresh failed. Prior data kept. %s", detail)
            raise
        finish_run(db, started_at, "success", detail)
        db.commit()
        LOGGER.info("Refresh complete. %s", detail)
    return counts
