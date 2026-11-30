"""Isolated prospective scoring and a supplemental promotion gate."""

import json
from time import perf_counter
from uuid import uuid4

import numpy as np
import pandas as pd

from modelguard.modeling import metrics, probabilities
from modelguard.monitor_store import encode, event, now

SCHEMA = """
CREATE TABLE IF NOT EXISTS shadow_sessions (
    id TEXT PRIMARY KEY, run TEXT NOT NULL REFERENCES runs(id), candidate TEXT NOT NULL,
    champion TEXT NOT NULL, after_source INTEGER NOT NULL, start INTEGER NOT NULL,
    status TEXT NOT NULL, mode TEXT NOT NULL, config TEXT NOT NULL,
    result TEXT, created TEXT NOT NULL,
    UNIQUE(run,candidate)
);
CREATE TABLE IF NOT EXISTS shadow_predictions (
    session TEXT NOT NULL REFERENCES shadow_sessions(id), run TEXT NOT NULL,
    record INTEGER NOT NULL,
    source INTEGER NOT NULL, cohort INTEGER NOT NULL,
    champion_score REAL NOT NULL, champion_class INTEGER NOT NULL, champion_threshold REAL NOT NULL,
    shadow_score REAL NOT NULL, shadow_class INTEGER NOT NULL, shadow_threshold REAL NOT NULL,
    champion_ms REAL NOT NULL, shadow_ms REAL NOT NULL,
    PRIMARY KEY(session,record), UNIQUE(session,source),
    FOREIGN KEY(run,record) REFERENCES predictions(run,record)
);
"""


def initialize_shadow(db):
    db.executescript(SCHEMA)


def lineage_boundary(client, name, candidate):
    entity = client.get_model_version(name, str(candidate))
    metadata = json.loads(entity.tags["modelguard.metadata"])
    windows = metadata.get("lineage", {})
    required = ("train", "calibration", "evaluation")
    if any(key not in windows or "source_range" not in windows[key] for key in required):
        raise ValueError("Candidate lacks complete prospective source boundaries")
    return max(windows[key]["source_range"][1] for key in required)


def start_shadow(db, run, candidate, champion, boundary, batch, settings, *, mode):
    if mode not in {"required", "diagnostic"}:
        raise ValueError("Unknown shadow deployment mode")
    session = uuid4().hex
    with db:
        db.execute(
            "INSERT INTO shadow_sessions VALUES (?,?,?,?,?,?,?,?,?,NULL,?)",
            (
                session,
                run,
                str(candidate),
                str(champion),
                boundary,
                batch,
                "SHADOW_ACTIVE",
                mode,
                encode(settings),
                now(),
            ),
        )
        event(db, run, batch, "SHADOW_ACTIVE", {"session": session}, str(candidate))
    return session


def get_shadow(db, session):
    row = db.execute("SELECT * FROM shadow_sessions WHERE id=?", (session,)).fetchone()
    if row is None:
        raise ValueError("Unknown shadow session")
    return {
        **dict(row),
        "config": json.loads(row["config"]),
        "result": json.loads(row["result"]) if row["result"] else None,
    }


def update_shadow(db, session, status, batch, result):
    context = get_shadow(db, session)
    with db:
        db.execute(
            "UPDATE shadow_sessions SET status=?,result=? WHERE id=?",
            (status, encode(result), session),
        )
        event(db, context["run"], batch, status, {"session": session, **result}, session)


def cancel_shadow(db, session, batch, reason):
    if not reason.strip() or get_shadow(db, session)["status"] != "SHADOW_ACTIVE":
        raise ValueError("Cancellation requires an active shadow session and reason")
    update_shadow(db, session, "SHADOW_CANCELLED", batch, {"reason": reason})


def shadow_batch(db, session, model, batch):
    context = get_shadow(db, session)
    if context["status"] != "SHADOW_ACTIVE" or not (
        context["start"] <= batch < context["start"] + context["config"]["max_windows"]
    ):
        return
    try:
        if str(model.version) != context["candidate"]:
            raise ValueError("Shadow model version differs from the deployment")
        original = db.execute(
            "SELECT payload FROM batches WHERE run=? AND sequence=?", (context["run"], batch)
        ).fetchone()
        if original is None:
            return
        payload = json.loads(original["payload"])
        if payload["model_version"] != context["champion"]:
            cancel_shadow(db, session, batch, "Champion changed while the shadow was active")
            return
        if payload["quality"] == "failure":
            return
        rows = db.execute(
            """SELECT p.* FROM predictions p WHERE run=? AND cohort=? AND source_row>?
            AND NOT EXISTS(SELECT 1 FROM labels l WHERE l.run=p.run AND l.record=p.record)
            ORDER BY record""",
            (context["run"], batch, context["after_source"]),
        ).fetchall()
        if not rows:
            return
        x = pd.DataFrame([json.loads(row["features"]) for row in rows])
        start = perf_counter()
        scores = probabilities(model.model, x)
        elapsed = (perf_counter() - start) * 1000
        with db:
            db.executemany(
                "INSERT OR IGNORE INTO shadow_predictions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [
                    (
                        session,
                        context["run"],
                        row["record"],
                        row["source_row"],
                        batch,
                        row["score"],
                        row["class"],
                        row["threshold"],
                        float(score),
                        int(score >= model.threshold),
                        model.threshold,
                        payload["latency_ms"],
                        elapsed,
                    )
                    for row, score in zip(rows, scores, strict=True)
                ],
            )
    except Exception as exc:
        update_shadow(
            db, session, "SHADOW_FAILED", batch, {"reason": f"{type(exc).__name__}: {exc}"}
        )


def evaluate_shadow(db, session, sequence, *, finish=False):
    context = get_shadow(db, session)
    if context["status"] != "SHADOW_ACTIVE":
        return context
    p = context["config"]
    delay = db.execute(
        "SELECT json_extract(config,'$.config.simulation.delay') FROM runs WHERE id=?",
        (context["run"],),
    ).fetchone()[0]
    predictions = db.execute(
        """SELECT s.*,l.target,l.arrival FROM shadow_predictions s
        LEFT JOIN labels l ON l.run=s.run AND l.record=s.record
        AND l.arrival BETWEEN s.cohort+? AND ?
        WHERE session=? AND cohort<=? ORDER BY cohort,record""",
        (delay, sequence, session, sequence),
    ).fetchall()
    rows = [row for row in predictions if row["target"] is not None]
    y = np.array([row["target"] for row in rows], dtype=int)
    matured = [row for row in predictions if row["cohort"] + delay <= sequence]
    coverage = len(rows) / len(matured) if matured else 0
    all_coverage = len(rows) / len(predictions) if predictions else 0
    windows = len({row["cohort"] for row in rows})
    agreements = [row["champion_class"] == row["shadow_class"] for row in predictions]
    latency = {row["cohort"]: (row["champion_ms"], row["shadow_ms"]) for row in predictions}
    overhead = float(np.median([v[1] for v in latency.values()])) if latency else None
    result = {
        "as_of": sequence,
        "predictions": len(predictions),
        "labels": len(rows),
        "coverage": coverage,
        "overall_coverage": all_coverage,
        "windows": windows,
        "agreement": float(np.mean(agreements)) if agreements else None,
        "disagreement": 1 - float(np.mean(agreements)) if agreements else None,
        "shadow_overhead_ms": overhead,
        "champion_median_batch_ms": float(np.median([v[0] for v in latency.values()]))
        if latency
        else None,
    }
    enough = (
        len(y) >= p["min_labels"]
        and coverage >= p["min_coverage"]
        and windows >= p["min_windows"]
        and min(int(y.sum()), len(y) - int(y.sum())) >= p["min_class"]
    )
    if enough:
        for side in ("champion", "shadow"):
            scores = np.array([row[f"{side}_score"] for row in rows])
            result[side] = metrics(y, scores, rows[0][f"{side}_threshold"])
        h, c = result["champion"], result["shadow"]
        gates = {
            "ap_gain": c["average_precision"] - h["average_precision"] >= p["min_ap_gain"],
            "balanced_gain": c["balanced_accuracy"] - h["balanced_accuracy"]
            >= p["min_balanced_gain"],
            "f1_loss": c["f1"] - h["f1"] >= -p["max_f1_loss"],
            "overhead": overhead <= p["max_overhead_ms"],
        }
        result["gates"] = gates
        status = "SHADOW_PASSED" if all(gates.values()) else "SHADOW_FAILED"
        update_shadow(db, session, status, sequence, result)
    elif finish or sequence - context["start"] + 1 >= p["max_windows"] + delay:
        result["reason"] = "Insufficient prospective labels, coverage, windows or class support"
        update_shadow(db, session, "SHADOW_DEFERRED", sequence, result)
    else:
        with db:
            db.execute("UPDATE shadow_sessions SET result=? WHERE id=?", (encode(result), session))
    return get_shadow(db, session)
