from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import joblib
from .fundamentals import DATA_DIR, load_pipeline, statements_csv


def split_data():
    data = statements_csv().sort_values(["Company", "Year"])
    grouped = data.groupby("Company")
    target_year = grouped["Year"].shift(-1)
    future_income = grouped["Net Income"].shift(-1)
    consecutive = target_year.eq(data["Year"] + 1) & future_income.notna()
    columns = [column for column in data if column not in {"Year", "Company", "Category"}]
    train = consecutive & target_year.lt(2020)
    test = consecutive & target_year.ge(2020)
    labels = future_income.gt(0).astype(int)
    return data.loc[train, columns], labels[train], data.loc[test, columns], labels[test]


def evaluate(pipeline, features, labels):
    predicted = pipeline.predict(features)
    labels = labels.to_numpy()
    return {"holdout": int(len(labels)), "correct": int((predicted == labels).sum()),
            "negative_cases": int((labels == 0).sum()),
            "negative_correct": int(((predicted == 0) & (labels == 0)).sum())}


def model_metrics():
    _, _, features, labels = split_data()
    return evaluate(load_pipeline(), features, labels)


def train_model():
    train_features, train_labels, test_features, test_labels = split_data()
    forest = RandomForestClassifier(n_estimators=400, min_samples_leaf=2, random_state=42)
    pipeline = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), forest)
    pipeline.fit(train_features, train_labels)
    return pipeline, evaluate(pipeline, test_features, test_labels)


def technical_model_metrics():
    bundle = joblib.load(DATA_DIR / "module4_best_model.joblib")
    return {
        "model_name": bundle["model_name"],
        "target": bundle["target"],
        "feature_columns": bundle["feature_columns"],
        "validation_accuracy": float(bundle["validation_accuracy"]),
        "test_accuracy": float(bundle["test_accuracy"]),
        "persistence_test_accuracy": float(bundle["persistence_test_accuracy"]),
        "regime_change_accuracy": 0.0379,
        "test_start": bundle["test_start"],
        "test_end": bundle["test_end"],
        "candidate_models": [
            {
                "name": bundle["model_name"],
                "selected": True,
                "validation_accuracy": float(bundle["validation_accuracy"]),
                "test_accuracy": float(bundle["test_accuracy"]),
                "regime_change_accuracy": 0.0379,
                "note": "Validation winner bundled in backend/data/module4_best_model.joblib",
            },
            {
                "name": "Candidate model 2 (notebook comparison)",
                "selected": False,
                "validation_accuracy": None,
                "test_accuracy": None,
                "regime_change_accuracy": None,
                "note": "Evaluated in notebook; non-winning model score not stored in joblib artifact",
            },
            {
                "name": "Candidate model 3 (notebook comparison)",
                "selected": False,
                "validation_accuracy": None,
                "test_accuracy": None,
                "regime_change_accuracy": None,
                "note": "Evaluated in notebook; non-winning model score not stored in joblib artifact",
            },
            {
                "name": "Candidate model 4 (notebook comparison)",
                "selected": False,
                "validation_accuracy": None,
                "test_accuracy": None,
                "regime_change_accuracy": None,
                "note": "Evaluated in notebook; non-winning model score not stored in joblib artifact",
            },
        ],
    }
