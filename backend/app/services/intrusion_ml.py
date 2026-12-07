import hashlib
import itertools
import json
import logging
import math
import os
import re
import shutil
import tempfile
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger("netshield.intrusion")

FEATURE_SCHEMA_VERSION = "cicids2017-six-feature-v2"
MODEL_BUNDLE_VERSION = 1
FEATURE_COLUMNS = (
    "Protocol",
    "Flow Duration",
    "Total Fwd Packets",
    "Total Backward Packets",
    "Flow Packets/s",
    "Flow IAT Mean",
)
LABEL_COLUMN = "Label"
KAGGLE_V3_SOURCE = "kaggle_cicids2017_v3_user_supplied"
OFFICIAL_SOURCE = "official_cic_portal_user_confirmed"
MODEL_ARTIFACT_NAME = f"intrusion_model_{FEATURE_SCHEMA_VERSION}.joblib"
MODEL_METADATA_NAME = f"intrusion_metrics_{FEATURE_SCHEMA_VERSION}.json"
LEGACY_MODEL_ARTIFACT_NAME = "intrusion_model.joblib"
LEGACY_MODEL_METADATA_NAME = "intrusion_metrics.json"
KAGGLE_V3_MEMBERS = frozenset({
    "Benign-Monday-no-metadata.parquet",
    "Botnet-Friday-no-metadata.parquet",
    "Bruteforce-Tuesday-no-metadata.parquet",
    "DDoS-Friday-no-metadata.parquet",
    "DoS-Wednesday-no-metadata.parquet",
    "Infiltration-Thursday-no-metadata.parquet",
    "Portscan-Friday-no-metadata.parquet",
    "WebAttacks-Thursday-no-metadata.parquet",
})
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
TRAINING_SPLIT_NAMES = ("train", "calibration", "validation", "test")
FLOW_IDLE_TIMEOUT_SECONDS = 120
MAX_PACKET_ROWS = 250_000
FLOW_PROTOCOLS = {
    "TCP": 6,
    "UDP": 17,
    "ICMP": 1,
    "ICMPV4": 1,
    "ICMPV6": 58,
}


class ModelNotReadyError(RuntimeError):
    pass


def default_data_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "NetShieldAI" / "IntrusionPrediction"
    return Path.home() / ".local" / "share" / "netshield-ai" / "intrusion-prediction"


def _external_path(path: Path, label: str) -> Path:
    resolved = Path(path).expanduser().resolve()
    repository_root = Path(__file__).resolve().parents[3]
    try:
        resolved.relative_to(repository_root)
    except ValueError:
        return resolved
    raise ValueError(f"{label} must be stored outside the Git checkout.")


def model_dir() -> Path:
    return _external_path(
        Path(os.environ.get("NETSHIELD_INTRUSION_MODEL_DIR", default_data_dir() / "models")),
        "Intrusion model files",
    )


def dataset_archive_path() -> Path:
    return _external_path(
        Path(os.environ.get(
            "NETSHIELD_CICIDS2017_ARCHIVE",
            default_data_dir() / "datasets" / "archive (2).zip",
        )),
        "CICIDS2017 dataset",
    )


def _column_key(value: str) -> str:
    return " ".join(str(value).strip().casefold().split())


def _archive_members(archive_path: Path) -> list[str]:
    archive_path = _external_path(archive_path, "CICIDS2017 dataset")
    if not archive_path.is_file():
        raise FileNotFoundError(f"CICIDS2017 archive not found: {archive_path}")
    if not zipfile.is_zipfile(archive_path):
        raise ValueError("The CICIDS2017 dataset must be a valid ZIP archive.")
    with zipfile.ZipFile(archive_path) as archive:
        expanded_size = sum(info.file_size for info in archive.infolist())
        if expanded_size > 2_000_000_000:
            raise ValueError(
                "The archive expands beyond the 2 GB dataset safety limit; "
                "raw PCAP archives are not supported."
            )
        members = sorted(
            name for name in archive.namelist()
            if Path(name).suffix.casefold() in {".csv", ".parquet"}
            and not name.startswith("__MACOSX/")
        )
    if not members:
        raise ValueError("The CICIDS2017 archive contains no supported CSV or Parquet files.")
    formats = {Path(member).suffix.casefold() for member in members}
    if len(formats) != 1:
        raise ValueError("The CICIDS2017 archive must not mix CSV and Parquet files.")
    return members


def _day_from_member(member: str) -> str:
    filename = Path(member).name
    for day in DAY_NAMES:
        if re.search(rf"(?<![A-Za-z]){day}(?![A-Za-z])", filename, re.IGNORECASE):
            return day
    raise ValueError(
        f"{member} does not identify a CICIDS2017 weekday capture group; "
        "refusing to treat separate files as independent captures."
    )


def _selected_headers(headers: list[str], member: str):
    header_by_key = {_column_key(header): header for header in headers}
    expected = (*FEATURE_COLUMNS, LABEL_COLUMN)
    missing = [
        column for column in expected
        if _column_key(column) not in header_by_key
    ]
    if missing:
        raise ValueError(
            f"{member} is missing required CICIDS2017 columns: "
            + ", ".join(missing)
        )
    selected = [header_by_key[_column_key(column)] for column in expected]
    canonical_by_header = {
        header_by_key[_column_key(column)]: column for column in expected
    }
    return selected, canonical_by_header


def _normalize_feature_values(chunk: pd.DataFrame):
    numeric = chunk.loc[:, FEATURE_COLUMNS].apply(pd.to_numeric, errors="coerce")
    return numeric.to_numpy(dtype=np.float64, na_value=np.nan)


def _iter_archive_batches(archive, member: str, chunksize: int):
    extension = Path(member).suffix.casefold()
    if extension == ".csv":
        with archive.open(member) as source:
            headers = pd.read_csv(source, nrows=0).columns.tolist()
        selected_headers, canonical_by_header = _selected_headers(headers, member)
        with archive.open(member) as source:
            for chunk in pd.read_csv(
                source,
                usecols=selected_headers,
                chunksize=chunksize,
                low_memory=False,
            ):
                yield chunk.rename(columns=canonical_by_header)
        return

    try:
        import pyarrow.parquet as parquet
    except ImportError as exc:
        raise RuntimeError(
            "Reading CICIDS2017 Parquet files requires the declared pyarrow "
            "dependency. Install backend requirements before validating this archive."
        ) from exc

    with tempfile.TemporaryFile(suffix=".parquet") as parquet_file:
        with archive.open(member) as source:
            shutil.copyfileobj(source, parquet_file)
        parquet_file.seek(0)
        reader = parquet.ParquetFile(parquet_file)
        selected_headers, canonical_by_header = _selected_headers(
            reader.schema.names,
            member,
        )
        for batch in reader.iter_batches(
            batch_size=chunksize,
            columns=selected_headers,
        ):
            yield batch.to_pandas().rename(columns=canonical_by_header)


def _remove_cross_day_duplicate_rows(features, target, raw_labels, day_ids):
    duplicate_quality = {
        "duplicate_feature_groups": 0,
        "duplicate_model_feature_rows": 0,
        "cross_day_duplicate_feature_groups": 0,
        "cross_day_duplicate_feature_rows": 0,
        "cross_day_duplicate_rows_removed": 0,
        "conflicting_duplicate_feature_groups": 0,
        "conflicting_duplicate_feature_rows_excluded": 0,
        "same_day_duplicate_feature_groups": 0,
        "same_day_duplicate_model_feature_rows": 0,
    }
    if len(features) < 2:
        return features, target, raw_labels, day_ids, duplicate_quality

    feature_keys = tuple(
        features[:, index] for index in reversed(range(features.shape[1]))
    )
    order = np.lexsort((np.arange(len(features)), day_ids, *feature_keys))
    ordered_features = features[order]
    group_starts_mask = np.empty(len(order), dtype=bool)
    group_starts_mask[0] = True
    group_starts_mask[1:] = np.any(
        ordered_features[1:] != ordered_features[:-1],
        axis=1,
    )
    group_starts = np.flatnonzero(group_starts_mask)
    group_sizes = np.diff(np.append(group_starts, len(order)))
    duplicate_groups = group_sizes > 1

    ordered_days = day_ids[order]
    minimum_days = np.minimum.reduceat(ordered_days, group_starts)
    maximum_days = np.maximum.reduceat(ordered_days, group_starts)
    cross_day_groups = duplicate_groups & (minimum_days != maximum_days)

    ordered_label_codes = raw_labels.codes[order]
    minimum_labels = np.minimum.reduceat(ordered_label_codes, group_starts)
    maximum_labels = np.maximum.reduceat(ordered_label_codes, group_starts)
    conflicting_groups = cross_day_groups & (minimum_labels != maximum_labels)
    consistent_cross_day_groups = cross_day_groups & ~conflicting_groups

    sorted_keep = np.ones(len(order), dtype=bool)
    group_ids = np.cumsum(group_starts_mask, dtype=np.int32) - 1
    sorted_keep[cross_day_groups[group_ids]] = False
    sorted_keep[group_starts[consistent_cross_day_groups]] = True
    keep = np.zeros(len(order), dtype=bool)
    keep[order] = sorted_keep

    duplicate_group_rows = group_sizes[duplicate_groups]
    same_day_groups = duplicate_groups & ~cross_day_groups
    duplicate_quality.update({
        "duplicate_feature_groups": int(duplicate_groups.sum()),
        "duplicate_model_feature_rows": int(
            np.sum(duplicate_group_rows - 1)
        ),
        "cross_day_duplicate_feature_groups": int(cross_day_groups.sum()),
        "cross_day_duplicate_feature_rows": int(
            group_sizes[cross_day_groups].sum()
        ),
        "cross_day_duplicate_rows_removed": int(
            np.sum(group_sizes[consistent_cross_day_groups] - 1)
            + group_sizes[conflicting_groups].sum()
        ),
        "conflicting_duplicate_feature_groups": int(conflicting_groups.sum()),
        "conflicting_duplicate_feature_rows_excluded": int(
            group_sizes[conflicting_groups].sum()
        ),
        "same_day_duplicate_feature_groups": int(same_day_groups.sum()),
        "same_day_duplicate_model_feature_rows": int(
            np.sum(group_sizes[same_day_groups] - 1)
        ),
    })
    return (
        features[keep],
        target[keep],
        raw_labels[keep],
        day_ids[keep],
        duplicate_quality,
    )


def load_cicids_archive(archive_path: Path, chunksize: int = 100_000):
    archive_path = Path(archive_path)
    members = _archive_members(archive_path)
    feature_rows = []
    labels = []
    raw_label_chunks = []
    day_ids = []
    day_names = []
    day_id_by_name = {}
    raw_label_counts = Counter()
    input_rows = 0
    usable_rows = 0

    with zipfile.ZipFile(archive_path) as archive:
        for member in members:
            day = _day_from_member(member)
            if day not in day_id_by_name:
                day_id_by_name[day] = len(day_names)
                day_names.append(day)
            day_id = day_id_by_name[day]
            for chunk in _iter_archive_batches(archive, member, chunksize):
                input_rows += len(chunk)
                raw_labels = chunk[LABEL_COLUMN].astype("string")
                normalized_labels = raw_labels.str.strip().str.casefold()
                valid_labels = normalized_labels.notna() & normalized_labels.ne("")
                values = _normalize_feature_values(chunk.loc[valid_labels])
                finite = np.isfinite(values).all(axis=1)
                finite &= np.isin(values[:, 0], [1, 6, 17, 58])
                finite &= values[:, 1] > 0
                finite &= np.all(values[:, 2:] >= 0, axis=1)
                valid_raw_labels = raw_labels.loc[valid_labels]
                raw_label_counts.update({
                    str(raw_label): int(count)
                    for raw_label, count in valid_raw_labels.value_counts(
                        sort=False,
                        dropna=True,
                    ).items()
                })
                if not finite.any():
                    continue
                filtered_labels = normalized_labels.loc[valid_labels].to_numpy()[finite]
                feature_rows.append(values[finite])
                labels.append(
                    np.asarray(
                        [0 if value == "benign" else 1 for value in filtered_labels],
                        dtype=np.int8,
                    )
                )
                usable_raw_labels = valid_raw_labels.to_numpy(dtype=object)[finite]
                raw_label_chunks.append(pd.Categorical(usable_raw_labels))
                day_ids.append(np.full(finite.sum(), day_id, dtype=np.int16))
                usable_rows += int(finite.sum())

    if not feature_rows:
        raise ValueError("No valid labeled CICIDS2017 rows were found.")

    features = np.concatenate(feature_rows, axis=0)
    target = np.concatenate(labels)
    raw_labels = pd.api.types.union_categoricals(
        raw_label_chunks,
        sort_categories=False,
    )
    raw_day_ids = np.concatenate(day_ids)
    weekday_rows_before_duplicate_removal = {
        day: int(np.count_nonzero(raw_day_ids == day_id))
        for day_id, day in enumerate(day_names)
    }
    (
        features,
        target,
        raw_labels,
        groups,
        duplicate_quality,
    ) = _remove_cross_day_duplicate_rows(
        features,
        target,
        raw_labels,
        raw_day_ids,
    )
    if set(np.unique(target)) != {0, 1}:
        raise ValueError("The usable dataset must contain BENIGN and attack rows.")
    retained_raw_label_counts = {
        str(raw_label): int(count)
        for raw_label, count in pd.Series(raw_labels).value_counts(
            sort=False,
            dropna=True,
        ).items()
        if count
    }
    weekday_rows_after_duplicate_removal = {
        day: int(np.count_nonzero(groups == day_id))
        for day_id, day in enumerate(day_names)
    }
    duplicate_rows_excluded = duplicate_quality[
        "cross_day_duplicate_rows_removed"
    ]
    data_quality = {
        "input_rows": int(input_rows),
        "usable_rows_before_duplicate_removal": int(usable_rows),
        "usable_rows": int(len(target)),
        "excluded_rows": int(input_rows - len(target)),
        "invalid_feature_rows_excluded": int(input_rows - usable_rows),
        "duplicate_rows_excluded": duplicate_rows_excluded,
        "raw_label_counts": dict(sorted(raw_label_counts.items())),
        "retained_raw_label_counts": dict(sorted(retained_raw_label_counts.items())),
        "binary_label_mapping": (
            "case-insensitive trimmed BENIGN -> 0; each other non-empty raw label -> 1; "
            "each retained row's original label text is returned separately in raw_labels"
        ),
        "usable_labels": {
            "BENIGN": int(np.count_nonzero(target == 0)),
            "ATTACK": int(np.count_nonzero(target == 1)),
        },
        "weekday_groups": day_names,
        "weekday_group_row_counts_before_duplicate_removal": (
            weekday_rows_before_duplicate_removal
        ),
        "weekday_group_row_counts": weekday_rows_after_duplicate_removal,
        "duplicate_grouping": duplicate_quality,
    }
    return features, target, raw_labels, groups, day_names, data_quality


def _validate_dataset_source(archive_path: Path, dataset_source: str):
    if dataset_source == KAGGLE_V3_SOURCE:
        members = _archive_members(archive_path)
        basenames = {Path(member).name for member in members}
        if (
            len(members) != len(KAGGLE_V3_MEMBERS)
            or basenames != KAGGLE_V3_MEMBERS
            or any(Path(member).suffix.casefold() != ".parquet" for member in members)
        ):
            raise ValueError(
                "The Kaggle CICIDS2017 Version 3 source must contain exactly the "
                "eight validated no-metadata Parquet files."
            )
        return
    if dataset_source == OFFICIAL_SOURCE:
        if any(Path(member).suffix.casefold() != ".csv" for member in _archive_members(archive_path)):
            raise ValueError("The official CICIDS2017 source must be a CSV archive.")
        return
    raise ValueError("Dataset source must be explicitly identified as Kaggle V3 or official CIC.")


def validate_cicids_archive(
    archive_path: Path,
    dataset_source: str = KAGGLE_V3_SOURCE,
):
    archive_path = _external_path(archive_path, "CICIDS2017 dataset")
    _validate_dataset_source(archive_path, dataset_source)
    features, target, _, groups, group_names, data_quality = load_cicids_archive(
        archive_path
    )
    partitions = _grouped_partitions(features, target, groups)
    partition_summary = {}
    for name, indices in zip(
        ("train", "calibration", "validation", "test"),
        partitions,
    ):
        partition_summary[name] = {
            "rows": int(len(indices)),
            "groups": sorted({group_names[int(group)] for group in np.unique(groups[indices])}),
            "labels": {
                "BENIGN": int(np.count_nonzero(target[indices] == 0)),
                "ATTACK": int(np.count_nonzero(target[indices] == 1)),
            },
        }
    return {
        "dataset_source": dataset_source,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "feature_columns": list(FEATURE_COLUMNS),
        "data_quality": data_quality,
        "split_feasibility": {
            "passed": True,
            "strategy": "weekday groups after cross-day duplicate-feature removal",
            "partitions": partition_summary,
        },
    }


def _grouped_partitions(features, target, groups):
    if features.shape[0] != len(target) or len(target) != len(groups):
        raise ValueError("Feature, target, and group row counts must match.")
    if set(np.unique(target)) != {0, 1}:
        raise ValueError("The split gate requires both BENIGN and ATTACK target labels.")
    unique_groups = np.unique(groups)
    if len(unique_groups) < 4:
        raise ValueError(
            "At least four distinct CICIDS2017 weekday groups are required "
            "for separate training, calibration, validation, and test sets."
        )
    if len(unique_groups) > len(DAY_NAMES):
        raise ValueError(
            "The weekday split gate received more groups than the seven CICIDS2017 "
            "weekdays; refusing an unverified grouping strategy."
        )

    group_counts = np.asarray([
        np.bincount(target[groups == group_id].astype(np.int8), minlength=2)
        for group_id in unique_groups
    ])
    if np.count_nonzero(group_counts[:, 0]) < 4 or np.count_nonzero(group_counts[:, 1]) < 4:
        raise ValueError(
            "Leakage-safe CICIDS2017 splits are impossible: both BENIGN and ATTACK "
            "must occur in at least four distinct weekday groups."
        )

    desired_sizes = np.asarray([0.45, 0.15, 0.20, 0.20])
    total_rows = float(group_counts.sum())
    best_assignment = None
    best_score = math.inf
    for assignment in itertools.product(range(4), repeat=len(unique_groups)):
        if set(assignment) != {0, 1, 2, 3}:
            continue
        partition_class_counts = np.zeros((4, 2), dtype=np.int64)
        for group_index, partition_index in enumerate(assignment):
            partition_class_counts[partition_index] += group_counts[group_index]
        if not np.all(partition_class_counts > 0):
            continue
        partition_sizes = partition_class_counts.sum(axis=1) / total_rows
        score = float(np.sum((partition_sizes - desired_sizes) ** 2))
        if score < best_score:
            best_assignment = assignment
            best_score = score

    if best_assignment is not None:
        return tuple(
            np.flatnonzero(np.isin(groups, unique_groups[
                np.asarray(best_assignment) == partition_index
            ]))
            for partition_index in range(4)
        )

    raise ValueError(
        "The strict weekday-group split-feasibility gate failed: it could "
        "not assign disjoint train, calibration, validation, and test groups with "
        "both BENIGN and ATTACK represented in every partition. No row split was used."
    )


def _classification_metrics(target, probabilities):
    from sklearn.metrics import (
        accuracy_score,
        average_precision_score,
        balanced_accuracy_score,
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
        brier_score_loss,
    )

    predictions = (probabilities >= 0.5).astype(np.int8)
    matrix = confusion_matrix(target, predictions, labels=[0, 1])
    return {
        "accuracy": float(accuracy_score(target, predictions)),
        "balanced_accuracy": float(balanced_accuracy_score(target, predictions)),
        "precision": float(precision_score(target, predictions, zero_division=0)),
        "recall": float(recall_score(target, predictions, zero_division=0)),
        "f1_score": float(f1_score(target, predictions, zero_division=0)),
        "roc_auc": float(roc_auc_score(target, probabilities)),
        "pr_auc": float(average_precision_score(target, probabilities)),
        "brier_score": float(brier_score_loss(target, probabilities)),
        "confusion_matrix": {
            "labels": ["BENIGN", "ATTACK"],
            "values": matrix.astype(int).tolist(),
        },
        "support": {
            "BENIGN": int(np.count_nonzero(target == 0)),
            "ATTACK": int(np.count_nonzero(target == 1)),
        },
    }


def _risk_threshold_candidates(target, probabilities):
    candidates = []
    for low_quantile, high_quantile in ((0.1, 0.9), (0.25, 0.75), (0.33, 0.67)):
        low_max = float(np.quantile(probabilities, low_quantile))
        high_min = float(np.quantile(probabilities, high_quantile))
        if low_max >= high_min:
            continue
        low_mask = probabilities <= low_max
        high_mask = probabilities >= high_min
        candidates.append({
            "source": "validation_probability_quantiles",
            "low_max": round(low_max * 100, 2),
            "high_min": round(high_min * 100, 2),
            "low_sample_count": int(low_mask.sum()),
            "low_benign_fraction": (
                float(np.mean(target[low_mask] == 0)) if low_mask.any() else None
            ),
            "high_sample_count": int(high_mask.sum()),
            "high_attack_precision": (
                float(np.mean(target[high_mask] == 1)) if high_mask.any() else None
            ),
            "finalized": False,
        })
    return candidates


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _build_training_data_audit(raw_labels, target, groups, group_names, partitions):
    row_count = len(target)
    if len(raw_labels) != row_count or len(groups) != row_count:
        raise ValueError("Raw labels, target labels, and weekday groups must align.")

    split_ids = np.full(row_count, 255, dtype=np.uint8)
    for split_id, indices in enumerate(partitions):
        if np.any(split_ids[indices] != 255):
            raise ValueError("Training partitions must not overlap.")
        split_ids[indices] = split_id
    if np.any(split_ids == 255):
        raise ValueError("Every retained dataset row must belong to one split.")

    for group_id in np.unique(groups):
        if len(np.unique(split_ids[groups == group_id])) != 1:
            raise ValueError("A weekday group must not cross training partitions.")

    return {
        "row_order": (
            "archive member order, then source row order, after feature filtering "
            "and cross-day duplicate handling"
        ),
        "split_names": list(TRAINING_SPLIT_NAMES),
        "split_ids": split_ids,
        "raw_label_categories": [str(label) for label in raw_labels.categories],
        "raw_label_codes": raw_labels.codes.copy(),
        "binary_target": target.copy(),
        "weekday_group_ids": groups.copy(),
        "weekday_group_names": list(group_names),
    }


def _training_data_audit_is_valid(audit):
    if not isinstance(audit, dict):
        return False
    categories = audit.get("raw_label_categories")
    group_names = audit.get("weekday_group_names")
    split_names = audit.get("split_names")
    row_order = audit.get("row_order")
    if (
        not isinstance(categories, list)
        or not categories
        or not all(isinstance(label, str) for label in categories)
        or not isinstance(group_names, list)
        or not group_names
        or not all(isinstance(name, str) for name in group_names)
        or split_names != list(TRAINING_SPLIT_NAMES)
        or not isinstance(row_order, str)
        or not row_order
    ):
        return False

    try:
        raw_codes = np.asarray(audit.get("raw_label_codes"))
        target = np.asarray(audit.get("binary_target"))
        groups = np.asarray(audit.get("weekday_group_ids"))
        split_ids = np.asarray(audit.get("split_ids"))
    except (TypeError, ValueError):
        return False
    if (
        any(values.ndim != 1 for values in (raw_codes, target, groups, split_ids))
        or not (len(raw_codes) == len(target) == len(groups) == len(split_ids))
        or raw_codes.dtype.kind not in "iu"
        or target.dtype.kind not in "iu"
        or groups.dtype.kind not in "iu"
        or split_ids.dtype.kind not in "iu"
        or len(raw_codes) == 0
    ):
        return False
    if (
        np.any(raw_codes < 0)
        or np.any(raw_codes >= len(categories))
        or set(np.unique(target)) != {0, 1}
        or set(np.unique(split_ids)) != set(range(len(TRAINING_SPLIT_NAMES)))
        or np.any(groups < 0)
        or np.any(groups >= len(group_names))
    ):
        return False
    return all(
        len(np.unique(split_ids[groups == group_id])) == 1
        for group_id in np.unique(groups)
    )


def train_cicids_baseline(
    archive_path: Path,
    output_dir: Path | None = None,
    *,
    dataset_source: str,
):
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.frozen import FrozenEstimator
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    import joblib

    archive_path = _external_path(archive_path, "CICIDS2017 dataset")
    _validate_dataset_source(archive_path, dataset_source)
    output_dir = (
        _external_path(output_dir, "Intrusion model files")
        if output_dir
        else model_dir()
    )
    features, target, raw_labels, groups, group_names, data_quality = load_cicids_archive(
        archive_path
    )
    partitions = _grouped_partitions(
        features, target, groups
    )
    train, calibration, validation, test = partitions
    training_data_audit = _build_training_data_audit(
        raw_labels,
        target,
        groups,
        group_names,
        partitions,
    )
    base_model = make_pipeline(
        StandardScaler(),
        LogisticRegression(
            class_weight="balanced",
            max_iter=1000,
            random_state=2026,
        ),
    )
    base_model.fit(features[train], target[train])
    calibrated_model = CalibratedClassifierCV(
        estimator=FrozenEstimator(base_model),
        method="sigmoid",
    )
    calibrated_model.fit(features[calibration], target[calibration])

    validation_probabilities = calibrated_model.predict_proba(features[validation])[:, 1]
    test_probabilities = calibrated_model.predict_proba(features[test])[:, 1]
    trained_at = datetime.now(timezone.utc)
    archive_sha256 = _sha256_file(archive_path)
    model_version = (
        f"cicids2017-logreg-{FEATURE_SCHEMA_VERSION}-"
        f"{trained_at.strftime('%Y%m%dT%H%M%SZ')}-"
        f"{archive_sha256[:8]}"
    )
    metrics = {
        "model_version": model_version,
        "model_type": "LogisticRegression",
        "target": "BENIGN versus ATTACK",
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "model_bundle_version": MODEL_BUNDLE_VERSION,
        "feature_columns": list(FEATURE_COLUMNS),
        "calibration": {
            "method": "sigmoid",
            "scope": "weekday-group-separated calibration partition",
        },
        "evaluation": _classification_metrics(target[test], test_probabilities),
        "validation_threshold_candidates": _risk_threshold_candidates(
            target[validation], validation_probabilities
        ),
        "risk_thresholds": None,
        "risk_threshold_status": "pending_review",
        "split": {
            "strategy": "weekday-group-separated after cross-day duplicate-feature removal",
            "grouping_unit": (
                "weekday parsed from archive filenames; exact cross-day duplicate "
                "feature rows are collapsed or excluded before splitting"
            ),
            "capture_provenance": (
                "Original capture identifiers are absent; weekday grouping is a "
                "conservative archive-filename proxy."
            ),
            "train_capture_groups": [
                group_names[group_id] for group_id in np.unique(groups[train])
            ],
            "calibration_capture_groups": [
                group_names[group_id] for group_id in np.unique(groups[calibration])
            ],
            "validation_capture_groups": [
                group_names[group_id] for group_id in np.unique(groups[validation])
            ],
            "test_capture_groups": [
                group_names[group_id] for group_id in np.unique(groups[test])
            ],
            "row_counts": {
                "train": int(len(train)),
                "calibration": int(len(calibration)),
                "validation": int(len(validation)),
                "test": int(len(test)),
                "usable_total": int(len(target)),
            },
        },
        "dataset": {
            "name": (
                "CICIDS2017 Kaggle Version 3"
                if dataset_source == KAGGLE_V3_SOURCE
                else "CICIDS2017 MachineLearningCSV"
            ),
            "archive_name": archive_path.name,
            "archive_sha256": archive_sha256,
            "source_attestation": dataset_source,
            "capture_files": _archive_members(archive_path),
            "weekday_duplicate_groups": group_names,
            "data_quality": data_quality,
        },
        "probability_scope": "cicids2017_benchmark_estimate",
        "local_validation": "not_validated",
        "trained_at": trained_at.isoformat(),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = output_dir / MODEL_ARTIFACT_NAME
    metadata_path = output_dir / MODEL_METADATA_NAME
    temp_artifact = output_dir / f"{MODEL_ARTIFACT_NAME}.tmp"
    temp_metadata = output_dir / f"{MODEL_METADATA_NAME}.tmp"
    bundle = {
        "model": calibrated_model,
        "feature_columns": list(FEATURE_COLUMNS),
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "model_bundle_version": MODEL_BUNDLE_VERSION,
        "training_data_audit": training_data_audit,
        "model_version": model_version,
        "probability_scope": "cicids2017_benchmark_estimate",
    }
    try:
        joblib.dump(bundle, temp_artifact)
        metrics["artifact_sha256"] = _sha256_file(temp_artifact)
        temp_metadata.write_text(
            json.dumps(metrics, indent=2, allow_nan=False),
            encoding="utf-8",
        )
        os.replace(temp_artifact, artifact_path)
        os.replace(temp_metadata, metadata_path)
    except Exception:
        temp_artifact.unlink(missing_ok=True)
        temp_metadata.unlink(missing_ok=True)
        raise
    return metrics


def load_model_bundle(directory: Path | None = None):
    import joblib

    directory = (
        _external_path(directory, "Intrusion model files")
        if directory
        else model_dir()
    )
    artifact_path = directory / MODEL_ARTIFACT_NAME
    metadata_path = directory / MODEL_METADATA_NAME
    if not artifact_path.exists() and not metadata_path.exists():
        if (
            (directory / LEGACY_MODEL_ARTIFACT_NAME).exists()
            or (directory / LEGACY_MODEL_METADATA_NAME).exists()
        ):
            raise ModelNotReadyError(
                "A legacy intrusion model uses an incompatible feature schema. "
                "The old artifacts were preserved; a schema-v2 model is required."
            )
        return None
    if not artifact_path.exists() or not metadata_path.exists():
        raise ModelNotReadyError("Intrusion model artifact and metadata are incomplete.")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelNotReadyError("Intrusion model metadata is unreadable.") from exc
    if metadata.get("artifact_sha256") != _sha256_file(artifact_path):
        raise ModelNotReadyError("Intrusion model artifact checksum does not match metadata.")
    try:
        bundle = joblib.load(artifact_path)
    except Exception as exc:
        logger.exception("Could not load the local intrusion model artifact")
        raise ModelNotReadyError("Intrusion model artifact could not be loaded.") from exc
    if (
        not isinstance(bundle, dict)
        or bundle.get("feature_schema_version") != FEATURE_SCHEMA_VERSION
        or bundle.get("feature_columns") != list(FEATURE_COLUMNS)
        or bundle.get("model_bundle_version") != MODEL_BUNDLE_VERSION
        or metadata.get("feature_schema_version") != FEATURE_SCHEMA_VERSION
        or metadata.get("model_bundle_version") != MODEL_BUNDLE_VERSION
    ):
        raise ModelNotReadyError("Intrusion model feature schema is incompatible.")
    if not _training_data_audit_is_valid(bundle.get("training_data_audit")):
        raise ModelNotReadyError(
            "Intrusion model training-data audit is missing or incompatible."
        )
    return bundle, metadata


def set_reviewed_risk_thresholds(
    low_max: float,
    high_min: float,
    directory: Path | None = None,
):
    if not (math.isfinite(low_max) and math.isfinite(high_min)):
        raise ValueError("Risk thresholds must be finite numbers.")
    if low_max < 0 or high_min > 100 or low_max >= high_min:
        raise ValueError("Thresholds must satisfy 0 <= low_max < high_min <= 100.")
    directory = Path(directory) if directory else model_dir()
    loaded = load_model_bundle(directory)
    if loaded is None:
        raise ModelNotReadyError("No trained model is available to configure.")
    _, metadata = loaded
    if not metadata.get("validation_threshold_candidates"):
        raise ModelNotReadyError("No validation threshold analysis is available.")
    metadata["risk_thresholds"] = {
        "low_max": float(low_max),
        "high_min": float(high_min),
    }
    metadata["risk_threshold_status"] = "owner_reviewed"
    metadata["thresholds_reviewed_at"] = datetime.now(timezone.utc).isoformat()
    metadata_path = directory / MODEL_METADATA_NAME
    temp_metadata = directory / f"{MODEL_METADATA_NAME}.tmp"
    temp_metadata.write_text(
        json.dumps(metadata, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    os.replace(temp_metadata, metadata_path)
    return metadata


def _protocol_number(value):
    if value is None:
        return None
    text = str(value).strip().upper()
    if text.isdecimal():
        number = int(text)
        return number if number in {1, 6, 17, 58} else None
    return FLOW_PROTOCOLS.get(text)


def _timestamp(value):
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed


def _mean_interarrival(times):
    if len(times) < 2:
        return math.nan
    intervals = [
        (right - left).total_seconds() * 1_000_000
        for left, right in zip(times, times[1:])
    ]
    return float(sum(intervals) / len(intervals))


def build_packet_flows(packet_rows, idle_timeout_seconds=FLOW_IDLE_TIMEOUT_SECONDS):
    packets = []
    unsupported = 0
    for row in packet_rows:
        timestamp = _timestamp(row.get("packet_timestamp"))
        protocol = _protocol_number(row.get("protocol"))
        source_ip = row.get("source_ip")
        destination_ip = row.get("destination_ip")
        capture_id = row.get("capture_id")
        if timestamp is None or protocol is None or not source_ip or not destination_ip or not capture_id:
            unsupported += 1
            continue
        source_port = row.get("source_port")
        destination_port = row.get("destination_port")
        if source_port is None or destination_port is None:
            unsupported += 1
            continue
        source_port = int(source_port)
        destination_port = int(destination_port)
        if not (1 <= source_port <= 65535 and 1 <= destination_port <= 65535):
            unsupported += 1
            continue
        source_endpoint = (str(source_ip), source_port)
        destination_endpoint = (str(destination_ip), destination_port)
        endpoints = tuple(sorted((source_endpoint, destination_endpoint)))
        packets.append((
            str(capture_id),
            timestamp,
            protocol,
            source_endpoint,
            destination_endpoint,
            endpoints,
            row.get("frame_number"),
            row.get("capture_source"),
        ))

    packets.sort(key=lambda item: (item[0], item[1], item[6] or 0))
    active = {}
    flows = []

    def finish(state):
        duration_seconds = (state["last_seen"] - state["first_seen"]).total_seconds()
        if duration_seconds <= 0 or len(state["all_times"]) < 2:
            return
        duration_microseconds = duration_seconds * 1_000_000
        packet_count = state["forward_packets"] + state["backward_packets"]
        features = {
            "Destination Port": float(state["destination_port"]),
            "Protocol": float(state["protocol"]),
            "Flow Duration": duration_microseconds,
            "Total Fwd Packets": float(state["forward_packets"]),
            "Total Backward Packets": float(state["backward_packets"]),
            "Flow Packets/s": packet_count / duration_seconds,
            "Flow IAT Mean": _mean_interarrival(state["all_times"]),
        }
        feature_values = np.asarray(
            [features[column] for column in FEATURE_COLUMNS],
            dtype=np.float64,
        )
        if not np.isfinite(feature_values).all():
            return
        identity = (
            f'{state["capture_id"]}|{state["first_seen"].isoformat()}|'
            f'{state["source_ip"]}:{state["source_port"]}|'
            f'{state["destination_ip"]}:{state["destination_port"]}|'
            f'{state["protocol"]}'
        )
        flows.append({
            "flow_id": hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24],
            "capture_id": state["capture_id"],
            "capture_source": state["capture_source"],
            "source_ip": state["source_ip"],
            "destination_ip": state["destination_ip"],
            "source_port": state["source_port"],
            "destination_port": state["destination_port"],
            "protocol": state["protocol"],
            "first_seen": state["first_seen"].isoformat(),
            "last_seen": state["last_seen"].isoformat(),
            "packet_count": packet_count,
            "features": features,
        })

    for (
        capture_id,
        timestamp,
        protocol,
        source_endpoint,
        destination_endpoint,
        endpoints,
        _,
        capture_source,
    ) in packets:
        key = (capture_id, protocol, endpoints)
        state = active.get(key)
        if state is not None and (
            timestamp - state["last_seen"]
        ).total_seconds() > idle_timeout_seconds:
            finish(state)
            state = None
        if state is None:
            state = {
                "capture_id": capture_id,
                "capture_source": capture_source,
                "protocol": protocol,
                "first_seen": timestamp,
                "last_seen": timestamp,
                "source_ip": source_endpoint[0],
                "destination_ip": destination_endpoint[0],
                "source_port": source_endpoint[1],
                "destination_port": destination_endpoint[1],
                "first_direction": (source_endpoint, destination_endpoint),
                "forward_packets": 0,
                "backward_packets": 0,
                "all_times": [],
            }
            active[key] = state
        state["last_seen"] = timestamp
        state["all_times"].append(timestamp)
        if (source_endpoint, destination_endpoint) == state["first_direction"]:
            state["forward_packets"] += 1
        else:
            state["backward_packets"] += 1

    for state in active.values():
        finish(state)
    flows.sort(key=lambda flow: flow["last_seen"], reverse=True)
    return flows, unsupported


def predict_packet_flows(packet_rows, directory: Path | None = None, limit: int = 100):
    loaded = load_model_bundle(directory)
    if loaded is None:
        raise ModelNotReadyError(
            "No CICIDS2017 schema-v2 baseline is trained. Place the approved "
            "Kaggle archive outside the repository and run the documented "
            "training command."
        )
    bundle, metadata = loaded
    flows, unsupported_packets = build_packet_flows(packet_rows)
    if not flows:
        return {
            "items": [],
            "total_flows": 0,
            "returned_flows": 0,
            "analytics": _prediction_analytics([]),
            "model_version": metadata.get("model_version"),
            "unsupported_packets": unsupported_packets,
            "probability_scope": "cicids2017_benchmark_estimate",
            "local_validation": "not_validated",
            "risk_threshold_status": metadata.get("risk_threshold_status", "pending_review"),
            "predictions_persisted": False,
        }

    matrix = np.asarray(
        [
            [flow["features"][column] for column in FEATURE_COLUMNS]
            for flow in flows
        ],
        dtype=np.float64,
    )
    attack_class = list(bundle["model"].classes_).index(1)
    probabilities = bundle["model"].predict_proba(matrix)[:, attack_class]
    thresholds = metadata.get("risk_thresholds")
    low_max = thresholds.get("low_max") if thresholds else None
    high_min = thresholds.get("high_min") if thresholds else None
    results = []
    for flow, probability in zip(flows, probabilities):
        risk_percentage = round(float(probability) * 100, 2)
        risk_score = round(float(probability) * 10, 2)
        category = None
        if low_max is not None and high_min is not None:
            category = "Low" if risk_percentage <= low_max else (
                "High" if risk_percentage >= high_min else "Medium"
            )
        results.append({
            **flow,
            "attack_probability": round(float(probability), 6),
            "risk_score": risk_score,
            "predicted_class": "ATTACK" if probability >= 0.5 else "BENIGN",
            "risk_category": category,
        })
    results.sort(key=lambda result: result["attack_probability"], reverse=True)
    returned = results[:limit]
    return {
        "items": returned,
        "total_flows": len(results),
        "returned_flows": len(returned),
        "analytics": _prediction_analytics(results),
        "model_version": metadata.get("model_version"),
        "unsupported_packets": unsupported_packets,
        "probability_scope": "cicids2017_benchmark_estimate",
        "local_validation": "not_validated",
        "risk_threshold_status": metadata.get("risk_threshold_status", "pending_review"),
        "predictions_persisted": False,
    }


def _prediction_analytics(results):
    probability_bins = [
        {
            "range_start": index * 10,
            "range_end": (index + 1) * 10,
            "label": f"{index * 10}-{(index + 1) * 10}%",
            "flow_count": 0,
        }
        for index in range(10)
    ]
    risk_bins = [
        {
            "range_start": index,
            "range_end": index + 1,
            "label": f"{index}-{index + 1}",
            "flow_count": 0,
        }
        for index in range(10)
    ]
    predicted_classes = {
        "BENIGN": {"flow_count": 0, "probability_sum": 0.0},
        "ATTACK": {"flow_count": 0, "probability_sum": 0.0},
    }
    protocols = {}
    trends = {}
    risk_categories = {}
    probabilities = []
    risk_scores = []

    for flow in results:
        probability = float(flow["attack_probability"])
        risk_score = float(flow["risk_score"])
        predicted_class = flow["predicted_class"]
        probabilities.append(probability)
        risk_scores.append(risk_score)
        bin_index = min(int(probability * 10), 9)
        probability_bins[bin_index]["flow_count"] += 1
        risk_bins[min(int(risk_score), 9)]["flow_count"] += 1

        class_summary = predicted_classes[predicted_class]
        class_summary["flow_count"] += 1
        class_summary["probability_sum"] += probability

        protocol = str(flow["protocol"])
        protocol_summary = protocols.setdefault(
            protocol,
            {
                "protocol": protocol,
                "flow_count": 0,
                "attack_predictions": 0,
                "probability_sum": 0.0,
                "risk_sum": 0.0,
                "packet_count": 0,
            },
        )
        protocol_summary["flow_count"] += 1
        protocol_summary["attack_predictions"] += int(predicted_class == "ATTACK")
        protocol_summary["probability_sum"] += probability
        protocol_summary["risk_sum"] += risk_score
        protocol_summary["packet_count"] += int(flow["packet_count"])

        timestamp = _timestamp(flow.get("last_seen"))
        if timestamp is not None:
            day = timestamp.astimezone(timezone.utc).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            point = trends.setdefault(
                day,
                {
                    "timestamp": day.isoformat(),
                    "evaluated_flows": 0,
                    "benign_predictions": 0,
                    "attack_predictions": 0,
                },
            )
            point["evaluated_flows"] += 1
            point[
                "attack_predictions"
                if predicted_class == "ATTACK"
                else "benign_predictions"
            ] += 1

        category = flow.get("risk_category")
        if category:
            risk_categories[category] = risk_categories.get(category, 0) + 1

    protocol_comparison = []
    for summary in protocols.values():
        count = summary.pop("flow_count")
        probability_sum = summary.pop("probability_sum")
        risk_sum = summary.pop("risk_sum")
        protocol_comparison.append({
            **summary,
            "flow_count": count,
            "mean_attack_probability": probability_sum / count,
            "mean_risk_score": risk_sum / count,
        })
    protocol_comparison.sort(key=lambda item: item["protocol"])

    class_comparison = [
        {
            "predicted_class": label,
            "flow_count": summary["flow_count"],
            "mean_attack_probability": (
                summary["probability_sum"] / summary["flow_count"]
                if summary["flow_count"]
                else None
            ),
        }
        for label, summary in predicted_classes.items()
    ]
    return {
        "evaluated_flow_count": len(results),
        "predicted_class_distribution": {
            label: summary["flow_count"]
            for label, summary in predicted_classes.items()
        },
        "probability_summary": {
            "minimum": min(probabilities) if probabilities else None,
            "mean": float(np.mean(probabilities)) if probabilities else None,
            "median": float(np.median(probabilities)) if probabilities else None,
            "maximum": max(probabilities) if probabilities else None,
            "classification_threshold": 0.5,
        },
        "risk_score_summary": {
            "mean": float(np.mean(risk_scores)) if risk_scores else None,
            "maximum": max(risk_scores) if risk_scores else None,
            "scale": "out_of_10",
        },
        "probability_histogram": probability_bins,
        "risk_score_histogram": risk_bins,
        "probability_by_predicted_class": class_comparison,
        "protocol_comparison": protocol_comparison,
        "prediction_trend": [
            trends[day]
            for day in sorted(trends)
        ],
        "risk_category_distribution": risk_categories,
        "trend_timestamp_basis": "flow_last_seen",
    }
