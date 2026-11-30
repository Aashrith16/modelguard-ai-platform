"""SQLite persistence for independently identifiable monitoring runs."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, reference TEXT NOT NULL REFERENCES profiles(id),
    model_version TEXT NOT NULL, scenario TEXT NOT NULL, status TEXT NOT NULL,
    started TEXT NOT NULL, config TEXT NOT NULL, summary TEXT
);
CREATE TABLE IF NOT EXISTS batches (
    run TEXT NOT NULL REFERENCES runs(id), sequence INTEGER NOT NULL,
    payload TEXT NOT NULL, PRIMARY KEY (run, sequence)
);
CREATE TABLE IF NOT EXISTS predictions (
    run TEXT NOT NULL, record INTEGER NOT NULL, cohort INTEGER NOT NULL,
    source_row INTEGER NOT NULL,
    score REAL NOT NULL, class INTEGER NOT NULL, threshold REAL NOT NULL, features TEXT NOT NULL,
    PRIMARY KEY (run, record), FOREIGN KEY (run, cohort) REFERENCES batches(run, sequence)
);
CREATE TABLE IF NOT EXISTS labels (
    run TEXT NOT NULL, record INTEGER NOT NULL, arrival INTEGER NOT NULL, target INTEGER NOT NULL,
    PRIMARY KEY (run, record), FOREIGN KEY (run, record) REFERENCES predictions(run, record)
);
CREATE TABLE IF NOT EXISTS events (
    run TEXT NOT NULL REFERENCES runs(id), sequence INTEGER NOT NULL, kind TEXT NOT NULL,
    subject TEXT NOT NULL, created TEXT NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY (run, sequence, kind, subject)
);
CREATE TABLE IF NOT EXISTS performance (
    run TEXT NOT NULL REFERENCES runs(id), cohort INTEGER NOT NULL, arrival INTEGER NOT NULL,
    payload TEXT NOT NULL, PRIMARY KEY (run, cohort)
);
CREATE INDEX IF NOT EXISTS prediction_cohort ON predictions(run, cohort);
"""


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def now():
    return datetime.now(UTC).isoformat()


@contextmanager
def database(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        yield db
    finally:
        db.close()


def event(db, run, sequence, kind, payload, subject=""):
    db.execute(
        "INSERT OR IGNORE INTO events VALUES (?, ?, ?, ?, ?, ?)",
        (run, sequence, kind, subject, now(), encode(payload)),
    )


def release_label(db, run, record, arrival, target, delay):
    cursor = db.execute(
        """INSERT OR IGNORE INTO labels
        SELECT run, record, ?, ? FROM predictions
        WHERE run=? AND record=? AND cohort+?<=?""",
        (arrival, target, run, record, delay, arrival),
    )
    return cursor.rowcount == 1


def labeled(db, run, oldest, newest, arrival):
    return db.execute(
        """SELECT p.score, p.threshold, l.target FROM predictions p JOIN labels l
        USING (run, record) WHERE p.run=? AND p.cohort BETWEEN ? AND ? AND l.arrival<=?
        ORDER BY p.record""",
        (run, oldest, newest, arrival),
    ).fetchall()


def read_summary(db, run=None):
    query = "SELECT id, status, summary, config FROM runs ORDER BY started"
    if run:
        query = "SELECT id, status, summary, config FROM runs WHERE id=?"
    rows = db.execute(query, (run,) if run else ())
    summaries = []
    for row in rows:
        summary = json.loads(row["summary"] or "{}")
        if not summary:
            settings = json.loads(row["config"])
            batch_size = settings["config"]["simulation"]["batch_size"]
            count, received = db.execute(
                """SELECT count(*), coalesce(sum(json_extract(payload, '$.received')), 0)
                FROM batches WHERE run=?""",
                (row["id"],),
            ).fetchone()
            summary = {
                "batches": count,
                "received": received,
                "total_batches": (settings["lineage"]["rows"] + batch_size - 1) // batch_size,
            }
        summaries.append({"run_id": row["id"], "status": row["status"], **summary})
    return summaries
