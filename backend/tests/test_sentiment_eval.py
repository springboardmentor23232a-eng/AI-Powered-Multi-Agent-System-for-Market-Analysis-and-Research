"""Evaluation helper tests (tiny made-up labelled rows; the real dataset is evaluated by the user in Colab)."""
from app.news_sentiment import LexiconEngine
from app.sentiment_eval import engine_predict, evaluate, load_pairs

ROWS = [("Profit surges on record sales", "positive"), ("Shares plunge after fraud probe", "negative"),
        ("Company holds annual meeting", "neutral"), ("Raises guidance for the year", "positive"),
        ("Fails to beat expectations", "negative"), ("Board meets on Tuesday", "neutral"),
        ("Quarterly report released", "neutral")]


def test_evaluate_reports_accuracy_and_baseline():
    r = evaluate(ROWS, engine_predict(LexiconEngine()))
    assert r["n"] == 7 and r["accuracy"] == 1.0
    assert r["baseline_label"] == "neutral" and abs(r["baseline_accuracy"] - 3 / 7) < 1e-9
    assert r["confusion"]["positive"]["positive"] == 2 and r["per_label"]["negative"]["recall"] == 1.0


def test_loads_headerless_phrasebank_layout_and_header_layout(tmp_path):
    p = tmp_path / "all-data.csv"
    p.write_text('neutral,"Company holds annual meeting"\npositive,"Profit surges"\n', encoding="latin-1")
    assert load_pairs(str(p)) == [("Company holds annual meeting", "neutral"), ("Profit surges", "positive")]
    q = tmp_path / "h.csv"
    q.write_text("Sentiment,Headline\nnegative,Shares plunge\nbogus,skip me\n")
    assert load_pairs(str(q)) == [("Shares plunge", "negative")]
