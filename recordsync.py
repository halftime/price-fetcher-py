"""Select missing or changed records using the API's published read precision."""
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from pricerecord import FxRecord, MinimalPriceRecord


def _date_key(value: date | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(value.split("T", 1)[0])


def _price(value: float) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def changed_prices(
    source: list[MinimalPriceRecord], existing: list[MinimalPriceRecord]
) -> list[MinimalPriceRecord]:
    stored = {(record.symbol.upper(), _date_key(record.date)): record for record in existing}
    changed = []
    for record in source:
        previous = stored.get((record.symbol.upper(), _date_key(record.date)))
        if previous is None or previous.currency != record.currency or _price(previous.price) != _price(record.price):
            changed.append(record)
    return changed


def changed_fx(source: list[FxRecord], existing: list[FxRecord]) -> list[FxRecord]:
    stored = {
        (record.baseCurrency, record.quoteCurrency, _date_key(record.date)): record
        for record in existing
    }
    return [
        record for record in source
        if (previous := stored.get((record.baseCurrency, record.quoteCurrency, _date_key(record.date)))) is None
        or Decimal(str(previous.rate)) != Decimal(str(record.rate))
    ]
