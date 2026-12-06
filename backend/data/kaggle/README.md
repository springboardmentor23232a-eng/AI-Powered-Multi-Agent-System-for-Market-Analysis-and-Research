# Kaggle dataset

ORIONNEX reads the Kaggle dataset **New York Stock Exchange** (`dgawlik/nyse`): S&P 500 companies, daily prices from 2010 to 2016, annual statements from SEC 10-K filings (2012 to 2016) and GICS sectors. The three CSV files are kept out of Git (`.gitignore`), so a fresh clone needs to download them once. The project zip you were given already contains them. They came from a public GitHub copy of the Kaggle files and match the Kaggle structure: 851,264 price rows for 501 symbols, 1,781 statement rows for 448 companies, and 505 securities. The data belongs to its original author, so check the dataset's licence on Kaggle before sharing it publicly. To download them yourself:

1. Open https://www.kaggle.com/datasets/dgawlik/nyse and choose **Download** (a free Kaggle account is needed).
2. Unzip, and copy these three files into this folder (`backend/data/kaggle/`):
   - `prices-split-adjusted.csv`
   - `securities.csv`
   - `fundamentals.csv`
3. Check them: from `backend/` run `python scripts/check_kaggle_data.py`.

With the Kaggle command line instead: `kaggle datasets download -d dgawlik/nyse --unzip -p data/kaggle`.

Notes: the dataset covers US companies only (no NSE or BSE), and does not say whether a ticker trades on NYSE or NASDAQ, so US tickers are accepted under either market. Periods are counted back from the end of the data (December 2016).
