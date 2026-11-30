"""Checked development data and the prediction-time input contract."""

import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

from modelguard.data import DECIMAL, FEATURES, INTEGER, NUMERICAL, partition_path, sha256

DEVELOPMENT = ("train", "validation")
UNVERIFIED = DECIMAL | {"contact", "month", "day_of_week", "campaign"}
CONSERVATIVE = tuple(name for name in FEATURES if name not in UNVERIFIED)
CONTRACTS = {"conservative": CONSERVATIVE, "full": FEATURES}


def development_data(root: Path, name: str) -> tuple[pd.DataFrame, dict]:
    if name not in DEVELOPMENT:
        raise ValueError(f"Day 2 cannot access partition {name!r}")
    return _verified_partition(root, name)


def monitoring_data(root: Path, name: str) -> tuple[pd.DataFrame, dict]:
    if name not in (*DEVELOPMENT, "replay"):
        raise ValueError(f"Day 3 cannot access partition {name!r}")
    return _verified_partition(root, name)


def _verified_partition(root: Path, name: str) -> tuple[pd.DataFrame, dict]:
    path = partition_path(root, name)
    metadata = json.loads((root / "manifests" / "partitions.json").read_text(encoding="utf-8"))
    part = metadata["partitions"][name]
    content = path.read_bytes()
    if sha256(content) != part["sha256"]:
        raise ValueError(f"Checksum mismatch for {name}")
    frame = pd.read_csv(io.BytesIO(content), sep=";", keep_default_na=False, na_values=[""])
    if tuple(frame.columns) != (*FEATURES, "y") or len(frame) != part["rows"]:
        raise ValueError(f"Schema or row count differs for {name}")
    if frame["y"].value_counts().to_dict() != part["targets"]:
        raise ValueError(f"Target counts differ for {name}")
    lineage = {"source": metadata["source"], "partition": name, **part}
    return frame, lineage


class InputContract(TransformerMixin, BaseEstimator):
    """Validate exact input names and scalar types before preprocessing."""

    def __init__(self, columns: tuple[str, ...]):
        self.columns = columns

    def fit(self, frame: pd.DataFrame, y=None):
        self.transform(frame)
        return self

    def transform(self, frame: pd.DataFrame) -> pd.DataFrame:
        if self.columns not in CONTRACTS.values():
            raise ValueError("Unsupported model feature contract")
        if (
            not isinstance(frame, pd.DataFrame)
            or frame.empty
            or frame.columns.has_duplicates
            or set(frame.columns) != set(self.columns)
        ):
            raise ValueError("Input must contain exactly the model's feature columns")
        normalized = frame.loc[:, list(self.columns)].copy()
        for name in self.columns:
            values = normalized[name].dropna()
            if name in NUMERICAL:
                if pd.api.types.is_bool_dtype(values) or (
                    not values.empty
                    and (
                        not pd.api.types.is_numeric_dtype(values)
                        or pd.api.types.is_complex_dtype(values)
                    )
                ):
                    raise ValueError(f"{name} must be numeric")
                number = values.to_numpy(dtype=float)
                if not np.isfinite(number).all() or (
                    name in INTEGER and not np.equal(number, np.floor(number)).all()
                ):
                    raise ValueError(f"{name} must be finite and match its numeric type")
                normalized[name] = normalized[name].astype(float)
            else:
                if not values.map(
                    lambda value: isinstance(value, str) and bool(value.strip())
                ).all():
                    raise ValueError(f"{name} must contain nonblank strings")
                normalized[name] = (
                    normalized[name].astype(object).where(normalized[name].notna(), np.nan)
                )
        return normalized


def model_input(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    return frame.loc[:, list(columns)]
