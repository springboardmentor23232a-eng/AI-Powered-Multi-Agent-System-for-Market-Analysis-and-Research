
from pathlib import Path

import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix


# ============================================================
# MARKETMIND AI - HIGH-RISK FALSE-NEGATIVE ANALYSIS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

FOLD_DIR = BASE_DIR / "datasets" / "risk_rolling_validation"

OUTPUT_DIR = BASE_DIR / "datasets" / "risk_false_negative_analysis"

FEATURE_COLUMNS = [
    "daily_return",
    "return_5d",
    "return_20d",
    "volatility_20d",
    "volatility_60d",
    "rsi_14",
    "sma_20_ratio",
    "sma_50_ratio",
    "volume_ratio_20d",
    "historical_drawdown_63d",
]

LABELS = ["Low", "Medium", "High"]

CLASS_WEIGHTS = {
    "Low": 1.0,
    "Medium": 1.2,
    "High": 1.5,
}

RANDOM_STATE = 42


def create_model():

    return RandomForestClassifier(
        n_estimators=100,
        max_depth=12,
        min_samples_leaf=5,
        max_features="sqrt",
        class_weight=CLASS_WEIGHTS,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )


def main():

    print("=" * 70)
    print("MARKETMIND AI - HIGH-RISK FALSE-NEGATIVE ANALYSIS")
    print("=" * 70)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    all_false_negatives = []
    stock_summaries = []
    fold_summaries = []

    # --------------------------------------------------------
    # 1. Process four chronological folds
    # --------------------------------------------------------

    for fold in range(1, 5):

        print("\n" + "=" * 70)
        print(f"FOLD {fold}")
        print("=" * 70)

        train_path = (
            FOLD_DIR / f"risk_fold_{fold}_train.csv"
        )

        validation_path = (
            FOLD_DIR / f"risk_fold_{fold}_validation.csv"
        )

        if not train_path.exists():
            raise FileNotFoundError(train_path)

        if not validation_path.exists():
            raise FileNotFoundError(validation_path)

        train_df = pd.read_csv(train_path)
        validation_df = pd.read_csv(validation_path)

        X_train = train_df[FEATURE_COLUMNS]
        y_train = train_df["risk_label"]

        X_validation = validation_df[FEATURE_COLUMNS]
        y_validation = validation_df["risk_label"]

        # ----------------------------------------------------
        # 2. Train model
        # ----------------------------------------------------

        model = create_model()

        print("Training records:", len(train_df))
        print("Validation records:", len(validation_df))

        model.fit(X_train, y_train)

        predictions = model.predict(X_validation)

        validation_df = validation_df.copy()

        validation_df["predicted_risk"] = predictions
        validation_df["fold"] = fold

        # ----------------------------------------------------
        # 3. Identify false negatives
        # ----------------------------------------------------

        actual_high = validation_df[
            validation_df["risk_label"] == "High"
        ]

        false_negatives = actual_high[
            actual_high["predicted_risk"] != "High"
        ].copy()

        false_negatives["false_negative_type"] = (
            false_negatives["predicted_risk"]
            .map({
                "Low": "High predicted as Low",
                "Medium": "High predicted as Medium",
            })
        )

        all_false_negatives.append(false_negatives)

        total_high = len(actual_high)
        missed_high = len(false_negatives)

        detected_high = total_high - missed_high

        recall = (
            detected_high / total_high
            if total_high > 0
            else 0.0
        )

        print("\nHIGH-RISK DETECTION")
        print("-" * 70)

        print("Actual High-risk records:", total_high)
        print("Correctly detected:", detected_high)
        print("False negatives:", missed_high)
        print(f"High-risk recall: {recall:.4f}")

        print("\nFALSE-NEGATIVE BREAKDOWN")

        print(
            false_negatives["predicted_risk"]
            .value_counts()
            .reindex(LABELS, fill_value=0)
            .to_string()
        )

        fold_summaries.append({
            "fold": fold,
            "actual_high": total_high,
            "detected_high": detected_high,
            "false_negatives": missed_high,
            "high_recall": recall,
        })

        # ----------------------------------------------------
        # 4. Stock-wise false-negative analysis
        # ----------------------------------------------------

        for (market, ticker), stock_df in actual_high.groupby(
            ["market", "ticker"]
        ):

            stock_false_negatives = stock_df[
                stock_df["predicted_risk"] != "High"
            ]

            stock_total = len(stock_df)
            stock_missed = len(stock_false_negatives)

            stock_detected = stock_total - stock_missed

            stock_recall = (
                stock_detected / stock_total
                if stock_total > 0
                else 0.0
            )

            stock_summaries.append({
                "fold": fold,
                "market": market,
                "ticker": ticker,
                "actual_high": stock_total,
                "detected_high": stock_detected,
                "false_negatives": stock_missed,
                "high_recall": stock_recall,
            })

        # ----------------------------------------------------
        # 5. Market-wise breakdown
        # ----------------------------------------------------

        for market in ["NSE", "USA"]:

            market_high = actual_high[
                actual_high["market"] == market
            ]

            market_false_negatives = false_negatives[
                false_negatives["market"] == market
            ]

            total = len(market_high)
            missed = len(market_false_negatives)

            market_recall = (
                (total - missed) / total
                if total > 0
                else 0.0
            )

            print(f"\n{market}")
            print("Actual High:", total)
            print("False negatives:", missed)
            print(f"High recall: {market_recall:.4f}")

    # --------------------------------------------------------
    # 6. Combine diagnostic results
    # --------------------------------------------------------

    false_negative_df = pd.concat(
        all_false_negatives,
        ignore_index=True,
    )

    stock_summary_df = pd.DataFrame(stock_summaries)

    fold_summary_df = pd.DataFrame(fold_summaries)

    # --------------------------------------------------------
    # 7. Overall stock-level analysis
    # --------------------------------------------------------

    print("\n" + "=" * 70)
    print("STOCKS WITH MOST HIGH-RISK FALSE NEGATIVES")
    print("=" * 70)

    stock_totals = (
        stock_summary_df.groupby(
            ["market", "ticker"]
        )
        .agg(
            actual_high=("actual_high", "sum"),
            detected_high=("detected_high", "sum"),
            false_negatives=("false_negatives", "sum"),
        )
        .reset_index()
    )

    stock_totals["high_recall"] = (
        stock_totals["detected_high"]
        / stock_totals["actual_high"]
    )

    stock_totals = stock_totals.sort_values(
        by="false_negatives",
        ascending=False,
    )

    print(
        stock_totals.head(20).round(4).to_string(index=False)
    )

    # --------------------------------------------------------
    # 8. Overall market summary
    # --------------------------------------------------------

    print("\n" + "=" * 70)
    print("OVERALL MARKET FALSE-NEGATIVE SUMMARY")
    print("=" * 70)

    market_summary = (
        stock_summary_df.groupby("market")
        .agg(
            actual_high=("actual_high", "sum"),
            detected_high=("detected_high", "sum"),
            false_negatives=("false_negatives", "sum"),
        )
    )

    market_summary["high_recall"] = (
        market_summary["detected_high"]
        / market_summary["actual_high"]
    )

    print(market_summary.round(4).to_string())

    # --------------------------------------------------------
    # 9. False-negative prediction breakdown
    # --------------------------------------------------------

    print("\n" + "=" * 70)
    print("HIGH-RISK PREDICTION ERROR BREAKDOWN")
    print("=" * 70)

    print(
        pd.crosstab(
            false_negative_df["market"],
            false_negative_df["predicted_risk"],
        ).reindex(
            index=["NSE", "USA"],
            columns=["Low", "Medium"],
            fill_value=0,
        ).to_string()
    )

    # --------------------------------------------------------
    # 10. Save outputs
    # --------------------------------------------------------

    false_negative_df.to_csv(
        OUTPUT_DIR / "risk_high_false_negatives.csv",
        index=False,
    )

    stock_totals.to_csv(
        OUTPUT_DIR / "risk_stock_false_negative_summary.csv",
        index=False,
    )

    fold_summary_df.to_csv(
        OUTPUT_DIR / "risk_fold_false_negative_summary.csv",
        index=False,
    )

    market_summary.to_csv(
        OUTPUT_DIR / "risk_market_false_negative_summary.csv",
    )

    print("\n" + "=" * 70)
    print("FALSE-NEGATIVE ANALYSIS COMPLETED")
    print("=" * 70)

    print("Total false-negative records:", len(false_negative_df))

    print("Output directory:")
    print(OUTPUT_DIR)

    print("\nExisting model and datasets were not modified.")
    print("Final test dataset was not used.")


if __name__ == "__main__":
    main()
