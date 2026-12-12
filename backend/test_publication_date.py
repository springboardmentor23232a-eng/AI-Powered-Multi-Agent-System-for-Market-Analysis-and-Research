
from services.news_data_service import (
    normalize_publication_date
)

print("========== PUBLICATION DATE TEST ==========")

test_dates = [
    "2026-12-03T10:30:00Z",
    "2026-12-03T10:30:00+05:30",
    1796293800,
    1796293800000,
    "1796293800",
    "invalid-date",
    None
]

for value in test_dates:

    result = normalize_publication_date(value)

    print(
        f"Input: {value!r} | "
        f"Normalized UTC: {result}"
    )
