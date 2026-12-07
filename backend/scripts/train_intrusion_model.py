import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.intrusion_ml import (
    KAGGLE_V3_SOURCE,
    OFFICIAL_SOURCE,
    dataset_archive_path,
    model_dir,
    train_cicids_baseline,
    validate_cicids_archive,
)


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Validate or train the CICIDS2017 Logistic Regression benchmark baseline."
        )
    )
    parser.add_argument(
        "--archive",
        type=Path,
        default=dataset_archive_path(),
        help="CICIDS2017 ZIP saved outside the repository.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=model_dir(),
        help="External directory for the trained model and evaluation metadata.",
    )
    parser.add_argument(
        "--dataset-source",
        choices=(KAGGLE_V3_SOURCE, OFFICIAL_SOURCE),
        default=KAGGLE_V3_SOURCE,
        help="Explicit provenance attestation for the selected CICIDS2017 archive.",
    )
    parser.add_argument(
        "--confirm-official-source",
        action="store_true",
        help="Required only when --dataset-source is the official CIC portal.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate the archive and split feasibility without training a model.",
    )
    args = parser.parse_args()
    if args.dataset_source == OFFICIAL_SOURCE and not args.confirm_official_source:
        parser.error(
            "Official-source attestation requires --confirm-official-source."
        )
    if args.dataset_source == KAGGLE_V3_SOURCE and args.confirm_official_source:
        parser.error(
            "Do not attest the Kaggle archive as an official CIC portal download."
        )
    try:
        if args.validate_only:
            result = validate_cicids_archive(args.archive, args.dataset_source)
        else:
            result = train_cicids_baseline(
                args.archive,
                args.output_dir,
                dataset_source=args.dataset_source,
            )
    except (FileNotFoundError, OSError, RuntimeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
