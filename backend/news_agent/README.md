# Module 5 · News & Sentiment Analysis

## Run the module

From the repository root, start the API using the existing virtual environment and PostgreSQL configuration.

```powershell
Set-Location backend
.\venv\Scripts\python.exe -m uvicorn main:app --reload
```

In a second terminal, run the frontend.

```powershell
Set-Location frontend
npm.cmd run dev
```

Sign in at `http://localhost:5173`. Add `TCS.NS`, `ITC.NS` and `AAPL` to a watchlist. Open a stock's company details and select **News & Sentiment Analysis**. To see research-task linkage, start research for the same ticker before opening the tab. The API uses the existing JWT cookie and associates new provenance entries with that user's latest matching research task, when one exists.

The existing startup schema creation adds the `news_articles` table to PostgreSQL. Each row stores source metadata, the extractive summary, sentiment, event category, uncertainty, and potential conflicts. An upsert keyed by ticker, normalized URL hash and official/media status makes repeat writes idempotent. Provenance remains in `data_fetch_logs`.

## Reproduce the training

Open `News_Sentiment_Training.ipynb` in `backend/news_agent` using the backend virtual environment and run all cells with that directory as the notebook working directory. The included archive is the Financial PhraseBank v1.0 dataset by Malo et al., distributed under CC BY-NC-SA 3.0. The notebook uses the AllAgree subset and records the archive checksum. [Dataset and attribution](https://huggingface.co/datasets/takala/financial_phrasebank) · [Paper](https://arxiv.org/abs/1307.5336)

The run used 1,581 training, 339 validation and 339 test sentences. It selected Linear SVM by validation macro F1 (0.8887), then measured 0.8909 accuracy and 0.8534 macro F1 on held-out test data. The Joblib artifact reloaded and reproduced every held-out prediction. The `evaluation` directory contains the per-class report, detailed JSON metrics, and plotted confusion matrices.

Run backend regression checks from the `backend` directory.

```powershell
.\venv\Scripts\python.exe -m unittest news_agent.test_news -v
```

## Coverage and interpretation

- Media coverage uses public Yahoo Finance, Bing News and Economic Times Markets feeds. Official coverage uses NSE's corporate announcements feed for `.NS` tickers and Apple Newsroom for `AAPL`. Availability is reported per feed. [NSE RSS directory](https://www.nseindia.in/static/rss-feed) · [Apple Newsroom feed](https://www.apple.com/newsroom/rss-feed.rss)
- Dated records are filtered to a 30-day window. Undated feed items display a missing date. Some Apple entries supply only an updated timestamp.
- The charts aggregate retrieved media. Official statements appear separately and get the same headline sentiment and event analysis.
- Sentiment is a classifier prediction on the headline. Summaries quote feed excerpts, and investor explanations describe why the event category can matter. Potential conflicts use headline overlap, publication proximity, distinct sources, and opposing event wording. They require verification against the original reports.
