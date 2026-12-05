from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from math import isfinite


def normalize_currency(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Currency must contain three ASCII letters")
    normalized = value.strip().upper()
    if len(normalized) != 3 or not normalized.isascii() or not normalized.isalpha():
        raise ValueError("Currency must contain three ASCII letters")
    return normalized

@dataclass
class MinimalPriceRecord:
    symbol: str
    price: float
    date: date
    dateString: str | None = None
    currency: str = "USD"

    def __post_init__(self):
        self.currency = normalize_currency(self.currency)


@dataclass
class FxRecord:
    baseCurrency: str
    quoteCurrency: str
    date: date
    rate: float

    def __post_init__(self):
        self.baseCurrency = normalize_currency(self.baseCurrency)
        self.quoteCurrency = normalize_currency(self.quoteCurrency)
        if self.baseCurrency == self.quoteCurrency:
            raise ValueError("FX currencies must differ")
        if isinstance(self.rate, bool) or not isinstance(self.rate, (int, float)):
            raise ValueError("FX rate must be a finite positive number")
        if not isfinite(self.rate) or self.rate <= 0:
            raise ValueError("FX rate must be a finite positive number")
