from datetime import date

import pytest

from pricerecord import FxRecord, MinimalPriceRecord
from recordsync import changed_fx, changed_prices


@pytest.mark.parametrize(
    ("stored", "source", "changed"),
    [(1.01, 1.005, False), (10.00, 9.995, False), (1.00, 1.005, True), (8.32, 8.319, False)],
)
def test_price_comparison_matches_api_rounding_without_rounding_the_upload(stored, source, changed):
    existing = [MinimalPriceRecord("V3AA", stored, date(2026, 12, 4))]
    incoming = [MinimalPriceRecord("V3AA", source, date(2026, 12, 4))]
    assert changed_prices(incoming, existing) == (incoming if changed else [])
    assert incoming[0].price == source


def test_currency_change_updates_a_matching_symbol_and_date():
    existing = [MinimalPriceRecord("v3aa", 8.32, "2026-12-04T00:00:00Z", currency="EUR")]
    incoming = [MinimalPriceRecord("V3AA", 8.319, date(2026, 12, 4), currency="USD")]
    assert changed_prices(incoming, existing) == incoming


def test_fx_comparison_retains_full_rate_precision_and_pair_direction():
    existing = [
        FxRecord("USD", "EUR", date(2026, 12, 4), 0.92584),
        FxRecord("EUR", "USD", date(2026, 12, 3), 1.08),
    ]
    incoming = [
        FxRecord("USD", "EUR", date(2026, 12, 3), 0.92362),
        FxRecord("USD", "EUR", date(2026, 12, 4), 0.925840000001),
    ]
    assert changed_fx(incoming, existing) == incoming
