
import yfinance as yf
import pandas as pd
import time


companies = {
    "RELIANCE.NS": "Reliance Industries",
    "TCS.NS": "TCS",
    "INFY.NS": "Infosys",
    "HDFCBANK.NS": "HDFC Bank",
    "ICICIBANK.NS": "ICICI Bank",
    "TATAMOTORS.NS": "Tata Motors",
    "BHARTIARTL.NS": "Bharti Airtel",
    "WIPRO.NS": "Wipro",
    "AAPL": "Apple",
    "MSFT": "Microsoft"
}


all_news = []

print("MULTI-COMPANY YAHOO FINANCE NEWS COLLECTION")
print("=" * 65)


for ticker, company_name in companies.items():

    print(f"\nCollecting: {company_name} ({ticker})")

    try:

        stock = yf.Ticker(ticker)

        news_items = stock.get_news(
            count=100,
            tab="news"
        )

        company_count = 0

        for item in news_items or []:

            content = item.get("content", {})

            provider = content.get("provider", {})

            canonical_url = content.get("canonicalUrl", {})
            click_url = content.get("clickThroughUrl", {})

            record = {
                "company": company_name,
                "ticker": ticker,
                "headline": content.get("title"),
                "publisher": provider.get("displayName"),
                "published_datetime_utc": content.get("pubDate"),
                "source_url": (
                    canonical_url.get("url")
                    or click_url.get("url")
                ),
                "summary": (
                    content.get("summary")
                    or content.get("description")
                )
            }

            if record["headline"]:

                all_news.append(record)
                company_count += 1

        print("Records collected:", company_count)

    except Exception as error:

        print("Collection error:", str(error))

    time.sleep(1)


# Convert to DataFrame
news_df = pd.DataFrame(all_news)


if not news_df.empty:

    news_df["headline"] = news_df["headline"].astype(str).str.strip()

    # Remove duplicate headlines
    news_df = news_df.drop_duplicates(
        subset=["headline"],
        keep="first"
    )

    news_df = news_df.reset_index(drop=True)


print("\n" + "=" * 65)
print("COLLECTION SUMMARY")
print("=" * 65)

print("Total unique news records:", len(news_df))

if not news_df.empty:

    print("\nCOMPANY DISTRIBUTION")
    print(news_df["company"].value_counts())

    print("\nPUBLISHER DISTRIBUTION")
    print(news_df["publisher"].value_counts().head(10))

    print("\nSAMPLE NEWS")
    print(
        news_df[
            ["company", "headline", "publisher"]
        ].head(10).to_string(index=False)
    )

    news_df.to_csv(
        "yahoo_finance_multi_company_news.csv",
        index=False
    )

    print("\nDataset saved successfully!")
