"""Trains the optional ML sentiment model (TF-IDF + logistic regression) on a labelled financial-news corpus and reports
accuracy on a held-out 20% against the lexicon alone. The agent then blends both.

Recommended corpus: Financial PhraseBank (Malo et al.), on Kaggle as "Sentiment Analysis for Financial News" (all-data.csv),
4,846 sentences labelled positive / negative / neutral by finance experts. Save it as backend/data/news/financial_phrasebank.csv, then:

  python scripts/train_sentiment.py                      # uses data/news/financial_phrasebank.csv
  python scripts/train_sentiment.py --data path/to.csv

Accepted layouts: no header with columns (sentiment, sentence), or a header with Sentence/Sentiment (or text/label) columns.
Check the dataset's licence before redistributing it; this script only reads it locally.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import joblib  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score  # noqa: E402
from sklearn.model_selection import train_test_split  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402

from app.news.sentiment import label_of, lexicon_score  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--data", default=str(root / "data" / "news" / "financial_phrasebank.csv"))
a = ap.parse_args()
if not Path(a.data).exists():
    sys.exit(f"Dataset not found: {a.data}\nDownload Financial PhraseBank (Kaggle: 'Sentiment Analysis for Financial News') and save it there. See the top of this file.")

try:
    df = pd.read_csv(a.data, encoding="utf-8")
except UnicodeDecodeError:
    df = pd.read_csv(a.data, encoding="latin-1", header=None)
cols = {c.lower(): c for c in df.columns}
if "sentence" in cols or "text" in cols:
    text, lab = cols.get("sentence") or cols["text"], cols.get("sentiment") or cols["label"]
else:  # headerless: the first row was read as the header, so re-read
    df = pd.read_csv(a.data, header=None, names=["sentiment", "sentence"], encoding="latin-1")
    text, lab = "sentence", "sentiment"
df = df[[text, lab]].dropna()
df.columns = ["text", "label"]
df["label"] = df["label"].str.lower().str.strip()
df = df[df["label"].isin(["positive", "negative", "neutral"])].drop_duplicates("text")
print(f"{len(df)} labelled sentences:", df["label"].value_counts().to_dict())

tr, te = train_test_split(df, test_size=0.2, stratify=df["label"], random_state=7)
model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, lowercase=True),
                      LogisticRegression(C=4.0, max_iter=2000, class_weight="balanced"))
model.fit(tr["text"], tr["label"])
cls = list(model.classes_)
P = model.predict_proba(te["text"])
lex = [lexicon_score(t)[0] for t in te["text"]]
ml_pred = model.predict(te["text"])
blend = [label_of(0.6 * (p[cls.index("positive")] - p[cls.index("negative")]) + 0.4 * l) for p, l in zip(P, lex)]
lex_pred = [label_of(l) for l in lex]
res = {n: {"accuracy": round(float(accuracy_score(te["label"], p)), 4), "macro_f1": round(float(f1_score(te["label"], p, average="macro")), 4)}
       for n, p in (("lexicon_only", lex_pred), ("tfidf_only", ml_pred), ("blend_used_by_agent", blend))}
labels = ["negative", "neutral", "positive"]
res["blend_used_by_agent"]["confusion"] = confusion_matrix(te["label"], blend, labels=labels).tolist()
res["confusion_labels"] = labels
res["test_rows"], res["train_rows"] = int(len(te)), int(len(tr))
print(json.dumps(res, indent=1))

model.fit(df["text"], df["label"])  # final model uses every labelled sentence
out = root / "models"
out.mkdir(exist_ok=True)
joblib.dump(model, out / "sentiment_tfidf.joblib", compress=3)
(out / "sentiment_card.json").write_text(json.dumps({"trained_on": f"{Path(a.data).name} ({len(df)} labelled financial sentences)", "metrics": res,
                                                     "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, indent=1))
print("Saved models/sentiment_tfidf.joblib. The agent will use it automatically (SENTIMENT_ENGINE=auto).")
