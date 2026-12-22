
from services.company_universe_service import (
    get_company_universe,
)


def main():

    for exchange in ["NSE", "NASDAQ"]:

        print("\n================================")
        print(f"TESTING {exchange}")
        print("================================")

        try:

            companies = get_company_universe(exchange)

            print("Total companies:", len(companies))

            print("\nFirst 10 companies:")

            print(
                companies.head(10).to_string(
                    index=False
                )
            )

            print("\nColumns:")
            print(companies.columns.tolist())

            print("\nMissing values:")
            print(companies.isnull().sum())

            print("\nPASS:", exchange)

        except Exception as error:

            print("\nFAIL:", exchange)
            print(type(error).__name__, str(error))


if __name__ == "__main__":
    main()
