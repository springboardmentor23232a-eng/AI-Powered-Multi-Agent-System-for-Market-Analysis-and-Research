
from services.drawdown_analysis_service import (
    analyze_maximum_drawdown
)


# Example historical closing prices
closing_prices = [
    100,
    120,
    110,
    90,
    80,
    95
]


# Run maximum drawdown analysis
result = analyze_maximum_drawdown(closing_prices)


# Display results
print("\nMAXIMUM DRAWDOWN ANALYSIS")
print("--------------------------------")

for key, value in result.items():
    print(f"{key}: {value}")
