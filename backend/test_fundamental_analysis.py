
import yfinance as yf

ticker = "TCS.NS"

print("\nFetching financial data for:", ticker)

stock = yf.Ticker(ticker)

income_stmt = stock.income_stmt

print("\n========== INCOME STATEMENT ROW NAMES ==========")

if income_stmt is None or income_stmt.empty:
    print("Income statement is empty.")
else:
    for row_name in income_stmt.index:
        print(row_name)

print("================================================")

print("\n========== INCOME STATEMENT DATA ==========")
print(income_stmt)
print("===========================================")
