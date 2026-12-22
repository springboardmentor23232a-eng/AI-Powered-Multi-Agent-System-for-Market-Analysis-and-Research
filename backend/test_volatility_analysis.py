
import unittest

from services.volatility_analysis_service import (
    analyze_historical_volatility,
)


class TestHistoricalVolatility(unittest.TestCase):

    def test_basic_volatility_calculation(self):
        prices = [100, 102, 101, 105, 103, 108, 106, 110, 107, 112]

        result = analyze_historical_volatility(prices)

        self.assertEqual(result["status"], "success")
        self.assertIsNotNone(result["daily_volatility"])
        self.assertIsNotNone(result["annualized_volatility"])
        self.assertEqual(result["number_of_closing_prices"], 10)

    def test_insufficient_closing_prices(self):
        result = analyze_historical_volatility([100, 101])

        self.assertEqual(result["status"], "insufficient_data")

    def test_invalid_closing_prices(self):
        result = analyze_historical_volatility([100, -101, 102])

        self.assertEqual(result["status"], "invalid_data")

    def test_20_day_volatility(self):
        prices = [100 + i for i in range(22)]

        result = analyze_historical_volatility(prices)

        self.assertEqual(
            result["volatility_windows"]["20_day"]["status"],
            "success",
        )

        self.assertIsNotNone(
            result["volatility_windows"]["20_day"]["annualized_volatility"]
        )

    def test_60_day_volatility(self):
        prices = [100 + i for i in range(62)]

        result = analyze_historical_volatility(prices)

        self.assertEqual(
            result["volatility_windows"]["60_day"]["status"],
            "success",
        )

    def test_one_year_volatility(self):
        prices = [100 + i for i in range(253)]

        result = analyze_historical_volatility(prices)

        self.assertEqual(
            result["volatility_windows"]["1_year"]["status"],
            "success",
        )

    def test_beta_calculation(self):
        stock_prices = [100, 102, 101, 104, 103, 106]
        benchmark_prices = [100, 101, 100, 102, 101, 103]

        result = analyze_historical_volatility(
            stock_prices,
            benchmark_prices,
        )

        self.assertEqual(result["beta_status"], "success")
        self.assertIsNotNone(result["beta"])

    def test_unavailable_beta(self):
        prices = [100, 102, 101, 104]

        result = analyze_historical_volatility(prices)

        self.assertIsNone(result["beta"])
        self.assertEqual(
            result["beta_status"],
            "benchmark_data_unavailable",
        )

    def test_risk_classification(self):
        prices = [100 + i for i in range(30)]

        result = analyze_historical_volatility(prices)

        self.assertIn(
            result["risk_classification"]["risk_level"],
            ["Low", "Moderate", "Elevated"],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
