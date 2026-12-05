import asyncio
from datetime import date
import json

import httpx
import pytest

from fxclient import FxClient, FxFetchError
from pricerecord import FxRecord


def fetch(handler, retries=0):
    async def run():
        client = FxClient(retries=retries, base_delay=0)
        await client.client.aclose()
        client.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            return await client.fetch_usd_eur_history(date(2026, 12, 1), date(2026, 12, 5))
        finally:
            await client.close()
    return asyncio.run(run())


def test_fx_requests_ecb_eur_per_usd_and_keeps_actual_observation_dates():
    def handler(request):
        assert dict(request.url.params) == {
            "base": "USD", "quotes": "EUR", "providers": "ecb",
            "from": "2026-12-01", "to": "2026-12-05",
        }
        return httpx.Response(200, json=[
            {"base": "USD", "quote": "EUR", "date": "2026-12-04", "rate": 0.92584},
            {"base": "USD", "quote": "EUR", "date": "2026-12-03", "rate": 0.92362},
        ])
    assert fetch(handler) == [
        FxRecord("USD", "EUR", date(2026, 12, 3), 0.92362),
        FxRecord("USD", "EUR", date(2026, 12, 4), 0.92584),
    ]


@pytest.mark.parametrize("body", [
    {}, [None],
    [{"base": "EUR", "quote": "USD", "date": "2026-12-04", "rate": 1.08}],
    [{"base": "USD", "quote": "EUR", "date": "bad-date", "rate": 0.92}],
    [{"base": "USD", "quote": "EUR", "date": "2026-12-04", "rate": 0}],
    [{"base": "USD", "quote": "EUR", "date": "2026-12-04", "rate": True}],
    [{"base": "USD", "quote": "EUR", "date": "2026-12-04", "rate": float("inf")}],
])
def test_fx_rejects_bad_rates_and_wrong_direction(body):
    with pytest.raises(FxFetchError):
        fetch(lambda request: httpx.Response(200, content=json.dumps(body)))


@pytest.mark.parametrize("status", [200, 429, 503])
def test_fx_retries_empty_json_and_transient_failures(status):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(status, content=b"") if len(calls) == 1 else httpx.Response(200, json=[])

    assert fetch(handler, retries=1) == []
    assert len(calls) == 2


def test_fx_request_failure_raises_instead_of_reporting_no_rates():
    def handler(request):
        raise httpx.ReadTimeout("Source unavailable", request=request)
    with pytest.raises(FxFetchError):
        fetch(handler, retries=1)
