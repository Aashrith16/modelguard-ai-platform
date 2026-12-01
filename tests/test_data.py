import csv
import io
import json
from urllib.error import URLError
from zipfile import ZipFile

import pytest

from modelguard import data

PROPORTIONS = dict(zip(data.PARTITIONS, (50, 15, 25, 10), strict=True))


def csv_bytes(rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";")
    writer.writerows(rows)
    return stream.getvalue().encode()


def row(age=30, target="yes"):
    values = dict.fromkeys(data.HEADER, "unknown")
    values.update(dict.fromkeys(data.NUMERICAL, "1"))
    values.update(age=str(age), y=target)
    return tuple(values[name] for name in data.HEADER)


def zipped(*members):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        for name, content in members:
            archive.writestr(name, content)
    return stream.getvalue()


@pytest.fixture
def source():
    rows = [row(i, ("yes", "no")[i % 2]) for i in range(40, 0, -1)]
    raw = csv_bytes([data.HEADER, *rows])
    inner = zipped((f"bank-additional/{data.FILENAME}", raw))
    archive = zipped(("bank-additional.zip", inner), ("../ignored.txt", b"ignored"))
    config = {
        "source": {
            "rows": len(rows),
            "page": "fixture",
            "url": "https://invalid.test",
            "license": "fixture",
            "csv_sha256": data.sha256(raw),
            "archive_sha256": data.sha256(archive),
        },
        "partitions": PROPORTIONS,
    }
    return rows, raw, archive, config


def test_parse_preserves_order_and_unknown(source):
    rows, raw, _, _ = source
    assert data.parse(raw) == rows
    assert data.profile(rows)["features"]["job"] == {"unknown": 40}


def test_development_parser_does_not_parse_later_rows():
    raw = csv_bytes([data.HEADER, row(), row(target="invalid")])
    assert data.parse(raw, limit=1) == [row()]
    assert data.parse(csv_bytes([data.HEADER, row()]) + b"\xff\n", limit=1) == [row()]


def test_schema_and_feature_contract():
    with pytest.raises(ValueError, match="schema"):
        data.parse(csv_bytes([data.HEADER[:-1], row()[:-1]]))
    assert set(data.CATEGORICAL) | data.NUMERICAL == set(data.HEADER[:-1])
    assert len(data.FEATURES) == 19
    assert {"duration", "y"}.isdisjoint(data.FEATURES)


@pytest.mark.parametrize(
    ("record", "error"),
    [
        (row(target="maybe"), "invalid target"),
        (row(age="NaN"), "numeric field age"),
        (row(age=""), "blank value"),
        (row()[:-1], "field count"),
    ],
)
def test_invalid_record(record, error):
    with pytest.raises(ValueError, match=error):
        data.parse(csv_bytes([data.HEADER, record]))


def test_partition_bounds():
    expected = [(0, 20), (20, 26), (26, 36), (36, 40)]
    actual = data.boundaries(40, PROPORTIONS)
    assert list(actual.values()) == expected
    assert [i for start, stop in actual.values() for i in range(start, stop)] == list(range(40))
    with pytest.raises(ValueError, match="totaling"):
        data.boundaries(40, {**PROPORTIONS, "train": 51})


def test_holdout_access(tmp_path):
    with pytest.raises(ValueError, match="explicit"):
        data.partition_path(tmp_path, "final_holdout")
    expected = tmp_path / "holdout" / "final_holdout.csv"
    assert data.partition_path(tmp_path, "final_holdout", final_evaluation=True) == expected
    with pytest.raises(ValueError, match="Unknown partition"):
        data.partition_path(tmp_path, "../holdout/final_holdout")


def test_checksum():
    expected = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert data.sha256(b"abc") == expected


def test_allowlisted_extraction(source, tmp_path):
    _, raw, archive, _ = source
    assert data.extract_csv(archive) == raw
    assert list(tmp_path.iterdir()) == []
    with pytest.raises(ValueError, match="Expected one"):
        data.extract_csv(zipped(("../bank-additional.zip", b"ignored")))


def test_download_and_cache_manifest(source, tmp_path, monkeypatch):
    rows, _, archive, config = source
    calls = []

    def download(url, *, timeout):
        calls.append((url, timeout))
        return io.BytesIO(archive)

    monkeypatch.setattr(data, "urlopen", download)
    manifest = data.prepare(tmp_path, config)
    document = tmp_path / "manifests" / "partitions.json"
    first = document.read_bytes()
    assert json.loads(first) == json.loads(json.dumps(manifest))
    for part in manifest["partitions"].values():
        output = tmp_path / part["path"]
        content = output.read_bytes()
        assert part["sha256"] == data.sha256(content)
        assert part["targets"] == data.counts(rows[part["start"] : part["stop"]])
        header, *records = csv.reader(io.StringIO(content.decode()), delimiter=";")
        assert header == [*data.FEATURES, "y"]
        assert [r[0] for r in records] == [r[0] for r in rows[part["start"] : part["stop"]]]
    assert data.prepare(tmp_path, config) == manifest
    assert document.read_bytes() == first
    assert data.prepare(tmp_path, config, verify=True) == manifest
    assert calls == [(config["source"]["url"], 60)]
    (tmp_path / "processed" / "train.csv").write_bytes(b"changed")
    with pytest.raises(ValueError, match="inconsistent"):
        data.prepare(tmp_path, config, verify=True)


def test_rejects_invalid_source_hash(source, tmp_path, monkeypatch):
    _, _, archive, config = source
    monkeypatch.setattr(data, "urlopen", lambda *args, **kwargs: io.BytesIO(archive))
    config["source"]["csv_sha256"] = "bad digest"
    with pytest.raises(ValueError, match="integrity mismatch"):
        data.prepare(tmp_path, config)
    assert list(tmp_path.iterdir()) == []


def test_cli_reports_download_failure(source, tmp_path, monkeypatch, capsys):
    _, _, _, config = source
    config_file = tmp_path / "data.toml"
    entries = [f"{key} = {json.dumps(value)}" for key, value in config["source"].items()]
    partitions = [f"{key} = {value}" for key, value in PROPORTIONS.items()]
    config_file.write_text("\n".join(["[source]", *entries, "[partitions]", *partitions]))
    output = tmp_path / "output"

    def fail(url, *, timeout):
        raise URLError("source offline")

    monkeypatch.setattr(data, "urlopen", fail)
    monkeypatch.setattr(
        "sys.argv", ["modelguard.data", "--config", str(config_file), "--data-dir", str(output)]
    )
    with pytest.raises(SystemExit) as error:
        data.main()
    assert error.value.code == 1
    assert "source offline" in capsys.readouterr().err
    assert not output.exists()
