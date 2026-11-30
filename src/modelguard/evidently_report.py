"""Optional offline Evidently report for a persisted monitoring batch."""

import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd

from modelguard.data import NUMERICAL
from modelguard.features import CONSERVATIVE, monitoring_data
from modelguard.monitor_store import database


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--batch", type=int, required=True)
    parser.add_argument("--db", type=Path, default=Path("artifacts/day03/monitoring.db"))
    parser.add_argument("--output", type=Path, default=Path("reports/generated/day03"))
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument(
        "--packages", type=Path, default=Path("artifacts/day03/evidently-env/Lib/site-packages")
    )
    args = parser.parse_args()
    os.environ.setdefault("EVIDENTLY_DISABLE_TELEMETRY", "1")
    sys.path.append(str(args.packages.resolve()))
    from evidently import DataDefinition, Dataset, Report
    from evidently.presets import DataDriftPreset

    with database(args.db) as db:
        rows = db.execute(
            "SELECT features, score FROM predictions WHERE run=? AND cohort=? ORDER BY record",
            (args.run_id, args.batch),
        ).fetchall()
        baseline = db.execute(
            "SELECT payload FROM profiles JOIN runs ON profiles.id=runs.reference WHERE runs.id=?",
            (args.run_id,),
        ).fetchone()
    if not rows or baseline is None:
        parser.error("Run and batch must have persisted valid predictions")
    profile = json.loads(baseline["payload"])
    train, lineage = monitoring_data(args.data, "train")
    if lineage["sha256"] != profile["lineage"]["sha256"]:
        raise ValueError("Report reference differs from the persisted training partition")
    reference = train.loc[:, list(CONSERVATIVE)].assign(score=profile["prediction"]["values"])
    current = pd.DataFrame([json.loads(row["features"]) for row in rows])
    current["score"] = [row["score"] for row in rows]
    definition = DataDefinition(
        numerical_columns=[name for name in CONSERVATIVE if name in NUMERICAL] + ["score"],
        categorical_columns=[name for name in CONSERVATIVE if name not in NUMERICAL],
    )
    report = Report([DataDriftPreset()])
    snapshot = report.run(
        Dataset.from_pandas(current, data_definition=definition),
        Dataset.from_pandas(reference, data_definition=definition),
    )
    args.output.mkdir(parents=True, exist_ok=True)
    stem = args.output / f"evidently-{args.run_id}-batch-{args.batch}"
    snapshot.save_html(str(stem.with_suffix(".html")))
    stem.with_suffix(".json").write_text(snapshot.json(), encoding="utf-8")
    print(stem.with_suffix(".html"))


if __name__ == "__main__":
    main()
