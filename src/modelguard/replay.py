"""Deterministic observations and scenario-specific ground truth."""

import numpy as np

SCENARIOS = ("stable", "natural", "gradual", "sudden", "categorical", "quality", "delayed")
SYNTHETIC = frozenset(("stable", "gradual", "sudden", "categorical", "quality"))
MUTATED = SYNTHETIC - {"stable"}


def batches(frame, columns, lineage, scenario, settings, *, external_labels=False):
    rng = np.random.default_rng(settings["seed"])
    size = settings["batch_size"]
    if size <= 0:
        raise ValueError("batch_size must be positive")
    for start in range(0, len(frame), size):
        sequence = start // size + 1
        stop = min(start + size, len(frame))
        indices = (
            rng.integers(0, len(frame), size=stop - start)
            if scenario == "stable"
            else np.arange(start, stop)
        )
        sample = frame.iloc[indices]
        records = sample.loc[:, list(columns)].to_dict("records")
        labels = [None] * len(sample) if external_labels else sample["y"].eq("yes").tolist()
        modified = 0
        if sequence >= settings["onset_batch"] and scenario in MUTATED:
            for row in records:
                if scenario == "gradual":
                    step = settings["gradual_step"] * (sequence - settings["onset_batch"] + 1)
                    row["age"] = min(120, row["age"] + step)
                elif scenario == "sudden":
                    row["age"] = min(120, row["age"] + settings["sudden_shift"])
                elif rng.random() >= settings["mutation_fraction"]:
                    continue
                elif scenario == "categorical":
                    row["job"] = "synthetic_role"
                else:
                    row["age"] = float("nan")
                modified += 1
        batch = []
        for offset, (row, label) in enumerate(zip(records, labels, strict=True)):
            eligible = (
                label is not None
                and scenario not in SYNTHETIC
                and rng.random() < settings["label_availability"]
            )
            batch.append(
                (
                    start + offset,
                    int(indices[offset]) + lineage["start"],
                    row,
                    int(label) if eligible else None,
                )
            )
        yield sequence, batch, modified
