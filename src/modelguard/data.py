"""Prepare and verify chronological UCI Bank Marketing partitions."""

import argparse
import codecs
import csv
import hashlib
import io
import json
import math
import statistics
import tempfile
import tomllib
from collections import Counter
from itertools import islice
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

FILENAME = "bank-additional-full.csv"
HEADER = tuple(
    "age job marital education default housing loan contact month day_of_week duration "
    "campaign pdays previous poutcome emp.var.rate cons.price.idx cons.conf.idx euribor3m "
    "nr.employed y".split()
)
INTEGER = frozenset("age duration campaign pdays previous".split())
DECIMAL = frozenset("emp.var.rate cons.price.idx cons.conf.idx euribor3m nr.employed".split())
NUMERICAL = INTEGER | DECIMAL
CATEGORICAL = tuple(name for name in HEADER[:-1] if name not in NUMERICAL)
EXCLUSIONS = {"duration": "Call duration is unavailable before the call ends."}
FEATURES = tuple(name for name in HEADER[:-1] if name not in EXCLUSIONS)
PARTITIONS = ("train", "validation", "replay", "final_holdout")
MAX_BYTES = 16 * 1024 * 1024


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def bounded_read(stream: io.BufferedIOBase) -> bytes:
    data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Source member exceeds the dataset size limit")
    return data


def read_member(archive: ZipFile, names: tuple[str, ...]) -> bytes:
    matches = [entry for entry in archive.infolist() if entry.filename in names]
    if len(matches) != 1 or matches[0].file_size > MAX_BYTES:
        raise ValueError(f"Expected one bounded source member among {names}")
    # Read only the exact allowlisted member into memory. ZipFile verifies its CRC.
    with archive.open(matches[0]) as member:
        return bounded_read(member)


def extract_csv(data: bytes) -> bytes:
    with ZipFile(io.BytesIO(data)) as outer:
        archive = read_member(outer, ("bank-additional.zip",))
    with ZipFile(io.BytesIO(archive)) as inner:
        return read_member(inner, (FILENAME, f"bank-additional/{FILENAME}"))


def parse(data: bytes, limit: int | None = None) -> list[tuple[str, ...]]:
    lines = (
        io.StringIO(data.decode("utf-8-sig"), newline="")
        if limit is None
        else codecs.iterdecode(io.BytesIO(data), "utf-8-sig")
    )
    reader = csv.reader(lines, delimiter=";", strict=True)
    if tuple(next(reader, ())) != HEADER:
        raise ValueError("Source columns do not match the documented schema")
    rows = []
    for index, row in enumerate(reader if limit is None else islice(reader, limit), 1):
        if len(row) != len(HEADER) or any(not value.strip() for value in row):
            raise ValueError(f"Row {index}: invalid field count or blank value")
        if row[-1] not in {"yes", "no"}:
            raise ValueError(f"Row {index}: invalid target")
        for column, value in zip(HEADER, row, strict=True):
            try:
                if column in INTEGER:
                    int(value)
                elif column in DECIMAL and not math.isfinite(float(value)):
                    raise ValueError("Nonfinite feature")
            except ValueError as exc:
                raise ValueError(f"Row {index}: invalid numeric field {column}") from exc
        rows.append(tuple(row))
    return rows


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        staged = Path(temporary.name)
        try:
            temporary.write(data)
            temporary.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def counts(rows: list[tuple[str, ...]]) -> dict[str, int]:
    targets = Counter(row[-1] for row in rows)
    return {label: targets[label] for label in ("no", "yes")}


def boundaries(size: int, proportions: dict[str, int]) -> dict[str, tuple[int, int]]:
    if (
        set(proportions) != set(PARTITIONS)
        or any(type(value) is not int or value <= 0 for value in proportions.values())
        or sum(proportions.values()) != 100
    ):
        raise ValueError("Partition percentages must be positive integers totaling 100")
    ranges = {}
    cumulative = 0
    for name in PARTITIONS:
        start = size * cumulative // 100
        cumulative += proportions[name]
        stop = size * cumulative // 100
        if start == stop:
            raise ValueError(f"Empty partition: {name}")
        ranges[name] = (start, stop)
    return ranges


def partition_path(root: Path, name: str, *, final_evaluation: bool = False) -> Path:
    if name not in PARTITIONS:
        raise ValueError(f"Unknown partition: {name}")
    if name == "final_holdout":
        if not final_evaluation:
            raise ValueError("Final holdout requires explicit final evaluation access")
        return root / "holdout" / f"{name}.csv"
    return root / "processed" / f"{name}.csv"


def partition_bytes(rows: list[tuple[str, ...]]) -> bytes:
    columns = (*FEATURES, "y")
    indices = [HEADER.index(name) for name in columns]
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";", lineterminator="\n")
    writer.writerow(columns)
    writer.writerows([row[index] for index in indices] for row in rows)
    return stream.getvalue().encode("utf-8")


def profile(rows: list[tuple[str, ...]]) -> dict:
    features = {}
    for index, name in enumerate(HEADER[:-1]):
        if name in NUMERICAL:
            values = [float(row[index]) for row in rows]
            features[name] = {
                "min": min(values),
                "max": max(values),
                "mean": statistics.fmean(values),
                "median": statistics.median(values),
                "stddev": statistics.pstdev(values),
            }
        else:
            features[name] = dict(sorted(Counter(row[index] for row in rows).items()))
    return {
        "rows": len(rows),
        "columns": len(HEADER),
        "targets": counts(rows),
        "missing": {name: sum(not row[i].strip() for row in rows) for i, name in enumerate(HEADER)},
        "duplicate_rows_beyond_first": len(rows) - len(set(rows)),
        "features": features,
    }


def prepare(root: Path, config: dict, *, verify: bool = False, development: bool = False) -> dict:
    source = config["source"]
    archive = root / "raw" / "uci-bank-marketing.zip"
    cached = archive.is_file()
    if verify and development:
        raise ValueError("Verify development partitions through the development loader")
    if verify and not cached:
        raise ValueError("Verification requires the cached official archive")
    if cached:
        with archive.open("rb") as stream:
            payload = bounded_read(stream)
    else:
        with urlopen(source["url"], timeout=60) as stream:
            payload = bounded_read(stream)
    archive_hash = sha256(payload)
    raw = extract_csv(payload)
    raw_hash = sha256(raw)
    for key, actual in (("archive_sha256", archive_hash), ("csv_sha256", raw_hash)):
        if key in source and source[key] != actual:
            raise ValueError(f"Source integrity mismatch for {key}: {actual}")
    ranges = boundaries(source["rows"], config["partitions"])
    expected = ranges["final_holdout"][0] if development else source["rows"]
    rows = parse(raw, expected if development else None)
    if len(rows) != expected:
        raise ValueError(f"Expected {expected} rows, found {len(rows)}")
    summary = profile(rows)
    manifest = {
        "source": {
            **source,
            "filename": FILENAME,
            "archive_sha256": archive_hash,
            "csv_sha256": raw_hash,
        },
        "partition_percentages": config["partitions"],
        "row_indexing": "zero-based, start inclusive, stop exclusive, excluding CSV header",
        "target": "y",
        "model_features": FEATURES,
        "numerical_features": [name for name in FEATURES if name in NUMERICAL],
        "categorical_features": CATEGORICAL,
        "exclusions": EXCLUSIONS,
        "profile": summary,
        "partitions": {},
    }
    files = {} if development else {root / "raw" / FILENAME: raw}
    for name, (start, stop) in ranges.items():
        if development and name == "final_holdout":
            continue
        window = rows[start:stop]
        targets = counts(window)
        if min(targets.values()) == 0:
            raise ValueError(f"Partition {name} does not contain both target classes")
        output = partition_path(root, name, final_evaluation=True)
        data = partition_bytes(window)
        files[output] = data
        manifest["partitions"][name] = {
            "start": start,
            "stop": stop,
            "rows": len(window),
            "targets": targets,
            "positive_rate": targets["yes"] / len(window),
            "feature_count": len(FEATURES),
            "sha256": sha256(data),
            "path": output.relative_to(root).as_posix(),
        }
    files[root / "manifests" / "partitions.json"] = (
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    lines = [
        "# Dataset preparation report",
        "",
        f"Source: {source['page']} ({source['license']})",
        f"Dataset: {FILENAME}, {len(rows)} rows, {len(HEADER)} columns",
        f"Dataset SHA-256: {raw_hash}",
        f"Archive SHA-256: {archive_hash}",
        f"Targets: {summary['targets']}",
        f"Blank values: {sum(summary['missing'].values())}",
        f"Duplicate rows beyond first occurrence: {summary['duplicate_rows_beyond_first']}",
        f"Model inputs: {len(FEATURES)}, excluding duration and target",
        "",
        "Zero-based source ranges (stop exclusive):",
    ]
    for name, part in manifest["partitions"].items():
        lines.append(
            f"- {name}: [{part['start']}, {part['stop']}), {part['rows']} rows, "
            f"{part['targets']}, {part['positive_rate']:.2%} positive"
        )
    lines.extend(["", "## Feature profiles", ""])
    lines.extend(f"- {name}: {values}" for name, values in summary["features"].items())
    files[root / "manifests" / "dataset_report.md"] = ("\n".join(lines) + "\n").encode()
    if verify:
        for path, expected in files.items():
            if not path.is_file() or path.read_bytes() != expected:
                raise ValueError(f"Prepared output missing or inconsistent: {path}")
    else:
        if not cached and not development:
            atomic_write(archive, payload)
        for path, expected in files.items():
            atomic_write(path, expected)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/data.toml"))
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        with args.config.open("rb") as stream:
            config = tomllib.load(stream)
        manifest = prepare(args.data_dir, config, verify=args.verify)
    except (OSError, ValueError, KeyError, csv.Error, BadZipFile, URLError) as exc:
        parser.exit(1, f"Dataset preparation failed: {exc}\n")
    operation = "Verified" if args.verify else "Prepared"
    print(f"{operation} {manifest['profile']['rows']} rows in {args.data_dir}")


if __name__ == "__main__":
    main()
