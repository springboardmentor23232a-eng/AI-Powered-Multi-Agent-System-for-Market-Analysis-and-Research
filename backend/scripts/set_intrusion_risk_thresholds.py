import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.intrusion_ml import (
    ModelNotReadyError,
    model_dir,
    set_reviewed_risk_thresholds,
)


def main():
    parser = argparse.ArgumentParser(
        description="Apply owner-reviewed risk score thresholds to an evaluated model."
    )
    parser.add_argument("--low-max", type=float, required=True)
    parser.add_argument("--high-min", type=float, required=True)
    parser.add_argument("--model-dir", default=str(model_dir()))
    parser.add_argument(
        "--confirm-review",
        action="store_true",
        help="Confirm that validation threshold candidates have been reviewed.",
    )
    args = parser.parse_args()
    if not args.confirm_review:
        parser.error("Review validation results, then pass --confirm-review.")
    try:
        result = set_reviewed_risk_thresholds(
            args.low_max,
            args.high_min,
            args.model_dir,
        )
    except (ValueError, ModelNotReadyError) as exc:
        parser.error(str(exc))
    print(json.dumps({
        "risk_thresholds": result["risk_thresholds"],
        "risk_threshold_status": result["risk_threshold_status"],
        "thresholds_reviewed_at": result["thresholds_reviewed_at"],
    }, indent=2))


if __name__ == "__main__":
    main()
