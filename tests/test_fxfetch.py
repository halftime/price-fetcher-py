import asyncio
from datetime import date

import httpx
import pytest

import fxfetch
from pricerecord import FxRecord


@pytest.mark.parametrize("fails", [False, True])
def test_fx_fetcher_reads_existing_rates_before_upload_and_closes_clients(monkeypatch, fails):
    calls = []

    class FakeApi:
        def __init__(self, *, main_api_url):
            assert main_api_url == "http://example.test"

        async def get_fx_records(self):
            calls.append("read FX")
            return []

        async def add_fx_record(self, record):
            calls.append(record)
            return httpx.Response(409 if fails else 200)

        async def close(self):
            calls.append("api closed")

    class FakeFxClient:
        async def fetch_usd_eur_history(self, *, start_date, end_date):
            assert (start_date, end_date) == (date(2026, 12, 1), date(2026, 12, 5))
            calls.append("read source")
            return [FxRecord("USD", "EUR", date(2026, 12, 4), 0.92584)]

        async def close(self):
            calls.append("fx closed")

    monkeypatch.setattr(fxfetch, "MyWebApi", FakeApi)
    monkeypatch.setattr(fxfetch, "FxClient", FakeFxClient)
    if fails:
        with pytest.raises(RuntimeError, match="409"):
            asyncio.run(fxfetch.main("http://example.test", date(2026, 12, 1), date(2026, 12, 5)))
    else:
        asyncio.run(fxfetch.main("http://example.test", date(2026, 12, 1), date(2026, 12, 5)))
    assert calls == ["read FX", "read source", FxRecord("USD", "EUR", date(2026, 12, 4), 0.92584), "fx closed", "api closed"]


def test_fx_sync_skips_unchanged_rates_and_repairs_older_gaps_and_values(monkeypatch):
    written = []
    stored = [
        FxRecord("USD", "EUR", date(2026, 12, 2), 0.90),
        FxRecord("USD", "EUR", date(2026, 12, 4), 0.92584),
        FxRecord("EUR", "USD", date(2026, 12, 1), 1.08),
    ]

    class FakeApi:
        def __init__(self, **kwargs):
            pass

        async def get_fx_records(self):
            pytest.fail("The runner's snapshot must be reused")

        async def add_fx_record(self, record):
            written.append(record)
            return httpx.Response(200)

        async def close(self):
            pass

    class FakeFxClient:
        async def fetch_usd_eur_history(self, **kwargs):
            return [
                FxRecord("USD", "EUR", date(2026, 12, 1), 0.91684),
                FxRecord("USD", "EUR", date(2026, 12, 2), 0.92115),
                FxRecord("USD", "EUR", date(2026, 12, 4), 0.92584),
            ]

        async def close(self):
            pass

    monkeypatch.setattr(fxfetch, "MyWebApi", FakeApi)
    monkeypatch.setattr(fxfetch, "FxClient", FakeFxClient)
    asyncio.run(fxfetch.main(existing_records=stored))
    assert written == [
        FxRecord("USD", "EUR", date(2026, 12, 1), 0.91684),
        FxRecord("USD", "EUR", date(2026, 12, 2), 0.92115),
    ]
