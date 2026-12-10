# Data

The datasets are not stored in Git. Download them from Kaggle (free account) and unzip as shown.

| Dataset | Used by | Download | Unzip to |
|---|---|---|---|
| NIFTY-50 Stock Market Data (2000-2021) | Notebooks 1 and 3, offline data provider | https://www.kaggle.com/datasets/rohanrao/nifty50-stock-market-data | `data/raw/nifty50/` |
| Sentiment Analysis for Financial News (Financial PhraseBank) | Notebook 4 | https://www.kaggle.com/datasets/ankurzing/sentiment-analysis-for-financial-news | `data/raw/financial_news/` (contains `all-data.csv`) |
| Company Bankruptcy Prediction (Taiwan) | Notebook 2 | https://www.kaggle.com/datasets/fedesoriano/company-bankruptcy-prediction (also UCI: https://archive.ics.uci.edu/dataset/572) | `data/raw/bankruptcy/` (contains `data.csv`) |

Expected layout:

```
data/raw/nifty50/INFY.csv, TCS.csv, ..., stock_metadata.csv
data/raw/bankruptcy/data.csv
data/raw/financial_news/all-data.csv
```

Then run the notebooks in order (`notebooks/01_...`, `02_...`, `03_...`, `04_...`). Notebook 1 writes:

- `data/processed/nifty50_clean.csv.gz` - cleaned, split-adjusted OHLCV (used by notebook 3 and `MARKET_DATA_PROVIDER=dataset`)
- `data/processed/data_quality_report.csv` - what was found and fixed per stock
- `data/processed/large_moves_for_review.csv` - one-day moves over 25% to check manually
- `data/processed/sources.json` - dataset source and processing record
