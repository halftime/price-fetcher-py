import asyncio
from datetime import date

import httpx
import pytest

import fxfetch
from pricerecord import FxRecord


@pytest.mark.parametrize("fails", [False, True])
def test_fx_fetcher_posts_supplied_dates_without_a_read_endpoint_and_closes_clients(monkeypatch, fails):
    calls = []

    class FakeApi:
        def __init__(self, *, main_api_url):
            assert main_api_url == "http://example.test"

        async def add_fx_record(self, record):
            calls.append(record)
            return httpx.Response(409 if fails else 200)

        async def close(self):
            calls.append("api closed")

    class FakeFxClient:
        async def fetch_usd_eur_history(self, *, start_date, end_date):
            assert (start_date, end_date) == (date(2026, 12, 1), date(2026, 12, 5))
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
    assert calls == [FxRecord("USD", "EUR", date(2026, 12, 4), 0.92584), "fx closed", "api closed"]
