import asyncio
from datetime import date, datetime, timezone
from types import SimpleNamespace

import httpx
import pytest

import bullionstarfetch
from fund import PreciousMetal
from pricerecord import MinimalPriceRecord


def test_bullion_source_currency_is_requested_and_verified():
    def handler(request):
        assert request.url.params["toIndex"] == "EUR"
        assert request.url.params["fromIndex"] == "XAU"
        return httpx.Response(200, json={
            "success": True, "fromIndex": "XAU", "toIndex": "EUR",
            "startDate": int(datetime(2026, 12, 1, 12, tzinfo=timezone.utc).timestamp() * 1000),
            "endDate": int(datetime(2026, 12, 4, 12, tzinfo=timezone.utc).timestamp() * 1000),
            "startDateString": "01-12-2026", "endDateString": "04-12-2026",
            "dataSeries": [{"d": 10, "v": 2000.0}, {"d": 40, "v": 2010.5}],
        })

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await bullionstarfetch.fetch_bullionstar_spot_price("XAU", client=client)

    assert asyncio.run(run()) == {date(2026, 12, 1): 2000.0, date(2026, 12, 4): 2010.5}


@pytest.mark.parametrize("fails", [False, True])
def test_bullion_sync_preserves_eur_and_closes_clients_even_on_failure(monkeypatch, fails):
    state = SimpleNamespace(written=[], closed=[])

    class FakeApi:
        def __init__(self, **kwargs):
            pass

        async def add_precious_metal(self, metal):
            assert metal.symbol == "XAU"

        async def get_sorted_pricerecs(self, symbol, *, currency):
            assert (symbol, currency) == ("XAU", "EUR")
            return [MinimalPriceRecord("XAU", 2000, date(2026, 12, 3), currency="EUR")]

        async def add_price_record(self, record):
            state.written.append(record)
            return httpx.Response(500 if fails else 201)

        async def close(self):
            state.closed.append("api")

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        async def aclose(self):
            state.closed.append("source")

    async def fetch(*, fromIndex, toIndex, client):
        assert (fromIndex, toIndex) == ("XAU", "EUR")
        return {date(2026, 12, 3): 2000, date(2026, 12, 4): 2010.5}

    monkeypatch.setattr(bullionstarfetch, "MyWebApi", FakeApi)
    monkeypatch.setattr(bullionstarfetch.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(bullionstarfetch, "fetch_bullionstar_spot_price", fetch)
    monkeypatch.setattr(bullionstarfetch, "PRECIOUS_METALS_LIST", [PreciousMetal(symbol="XAU", name="Gold")])
    if fails:
        with pytest.raises(RuntimeError, match="500"):
            asyncio.run(bullionstarfetch.main())
    else:
        asyncio.run(bullionstarfetch.main())
    assert state.written == [MinimalPriceRecord("XAU", 2010.5, date(2026, 12, 4), currency="EUR")]
    assert state.closed == ["source", "api"]


def test_bullion_sync_repairs_old_gaps_and_updates_using_the_runner_snapshot(monkeypatch):
    written = []
    snapshot = {"XAU": [
        MinimalPriceRecord("XAU", 2000, date(2026, 12, 3), currency="EUR"),
        MinimalPriceRecord("XAU", 2010.5, date(2026, 12, 4), currency="EUR"),
    ]}

    class FakeApi:
        def __init__(self, **kwargs):
            pass

        async def get_sorted_pricerecs(self, *args, **kwargs):
            pytest.fail("The runner's snapshot must be reused")

        async def add_precious_metal(self, metal):
            pass

        async def add_price_record(self, record):
            written.append(record)
            return httpx.Response(409)

        async def close(self):
            pass

    async def fetch(**kwargs):
        return {date(2026, 12, 1): 1900, date(2026, 12, 3): 2001.25, date(2026, 12, 4): 2010.504}

    monkeypatch.setattr(bullionstarfetch, "MyWebApi", FakeApi)
    monkeypatch.setattr(bullionstarfetch, "fetch_bullionstar_spot_price", fetch)
    monkeypatch.setattr(bullionstarfetch, "PRECIOUS_METALS_LIST", [PreciousMetal(symbol="XAU", name="Gold")])
    asyncio.run(bullionstarfetch.main(existing_prices=snapshot))
    assert written == [
        MinimalPriceRecord("XAU", 1900, date(2026, 12, 1), currency="EUR"),
        MinimalPriceRecord("XAU", 2001.25, date(2026, 12, 3), currency="EUR"),
    ]
