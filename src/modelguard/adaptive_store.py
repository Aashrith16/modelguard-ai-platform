"""Lifecycle storage in the existing monitoring database."""

import sqlite3
from contextlib import contextmanager

from modelguard.monitor_store import encode, now

SCHEMA = """
CREATE TABLE IF NOT EXISTS retraining_decisions (
    run TEXT NOT NULL REFERENCES runs(id), sequence INTEGER NOT NULL, mode TEXT NOT NULL,
    decision TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL,
    PRIMARY KEY(run, sequence, mode)
);
CREATE TABLE IF NOT EXISTS retraining_jobs (
    id TEXT PRIMARY KEY, run TEXT NOT NULL REFERENCES runs(id), sequence INTEGER NOT NULL,
    status TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL,
    UNIQUE(run, sequence)
);
CREATE TABLE IF NOT EXISTS adaptive_state (
    registry TEXT PRIMARY KEY, version TEXT NOT NULL,
    reference TEXT NOT NULL REFERENCES profiles(id)
);
CREATE TABLE IF NOT EXISTS lifecycle_operations (
    id TEXT PRIMARY KEY, registry TEXT NOT NULL, action TEXT NOT NULL,
    previous TEXT NOT NULL, target TEXT NOT NULL,
    reference TEXT NOT NULL REFERENCES profiles(id),
    status TEXT NOT NULL, reason TEXT NOT NULL, created TEXT NOT NULL, error TEXT,
    run TEXT REFERENCES runs(id), sequence INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS pending_lifecycle ON lifecycle_operations(registry)
    WHERE status='PENDING';
CREATE TABLE IF NOT EXISTS approved_versions (
    registry TEXT NOT NULL, version TEXT NOT NULL, reference TEXT NOT NULL REFERENCES profiles(id),
    PRIMARY KEY(registry, version)
);
"""


def initialize(db):
    db.executescript(SCHEMA)


@contextmanager
def operation_lock(path):
    """A separate SQLite writer lock covers calls into the registry and journal."""
    lock = sqlite3.connect(path, timeout=0)
    try:
        lock.execute("BEGIN IMMEDIATE")
        yield
    finally:
        lock.close()


def save_decision(db, run, sequence, mode, decision, evidence):
    with db:
        db.execute(
            "INSERT OR IGNORE INTO retraining_decisions VALUES (?, ?, ?, ?, ?, ?)",
            (run, sequence, mode, decision, encode(evidence), now()),
        )


def set_job(db, job, status, payload):
    with db:
        db.execute(
            "UPDATE retraining_jobs SET status=?, payload=? WHERE id=?",
            (status, encode(payload), job),
        )
