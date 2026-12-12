
import yfinance as yf

ticker = yf.Ticker("RELIANCE.NS")

print("TESTING YAHOO FINANCE NEWS AVAILABILITY")
print("=" * 60)

for tab in ["news", "all", "press releases"]:

    print(f"\nTesting tab: {tab}")

    try:
        records = ticker.get_news(
            count=100,
            tab=tab
        )

        print("Records returned:", len(records or []))

        if records:
            for item in (records or [])[:3]:
                content = item.get("content", {})
                print("Headline:", content.get("title"))
                print("Published:", content.get("pubDate"))

    except Exception as error:
        print("Error:", str(error))
