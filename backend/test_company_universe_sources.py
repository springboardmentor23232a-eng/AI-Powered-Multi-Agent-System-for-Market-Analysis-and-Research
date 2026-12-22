
import requests

urls = {
    "NSE": "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
    "NASDAQ": "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
}

for name, url in urls.items():
    try:
        response = requests.get(
            url,
            timeout=20,
            headers={"User-Agent": "Mozilla/5.0"},
        )

        print(f"\n{name}")
        print("HTTP status:", response.status_code)
        print("Response size:", len(response.content))
        print("Content type:", response.headers.get("Content-Type"))
        print("First 150 characters:", response.text[:150])

    except requests.RequestException as error:
        print(f"\n{name} request failed:", error)
