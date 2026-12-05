import asyncio
import json
from datetime import date

import httpx
import pytest

from mywebapi import MyWebApi
from pricerecord import FxRecord, MinimalPriceRecord


def with_api(handler, action, retries=0):
    async def run():
        api = MyWebApi(max_retries=retries, retry_delay_seconds=0)
        await api.client.aclose()
        api.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            return await action(api)
        finally:
            await api.close()
    return asyncio.run(run())


def test_price_payload_explicitly_includes_currency_and_409_is_success_without_retry():
    requests = []

    def handler(request):
        requests.append(request)
        assert request.url.path == "/addpricerecord"
        assert json.loads(request.content) == {
            "symbol": "V3AA", "price": 8.319, "date": "2026-12-04", "currency": "USD",
        }
        return httpx.Response(409)

    response = with_api(handler, lambda api: api.add_price_record(
        MinimalPriceRecord("V3AA", 8.319, date(2026, 12, 4), currency=" usd ")
    ), retries=2)
    assert response.status_code == 409
    assert len(requests) == 1


@pytest.mark.parametrize("currency", ["EUR", "USD"])
def test_history_requests_currency_and_preserves_returned_currency(currency):
    def handler(request):
        assert request.url.params["currency"] == currency
        return httpx.Response(200, json=[
            {"symbol": "V3AA", "price": 8.3, "currency": currency, "date": "2026-12-04"},
            {"symbol": "V3AA", "price": 8.2, "currency": currency, "date": "2026-12-03T00:00:00Z"},
        ])

    records = with_api(handler, lambda api: api.get_sorted_pricerecs("V3AA", currency=currency))
    assert [record.date for record in records] == [date(2026, 12, 3), date(2026, 12, 4)]
    assert all(record.currency == currency for record in records)


def test_default_price_read_requests_eur():
    def handler(request):
        assert request.url.params["currency"] == "EUR"
        return httpx.Response(404)
    assert with_api(handler, lambda api: api.get_price_record("V3AA", date(2026, 12, 4))) is None


def test_missing_fx_error_is_not_treated_as_an_empty_history():
    def handler(request):
        return httpx.Response(422, text="Missing USD/EUR rate for 2026-12-04")
    with pytest.raises(RuntimeError, match="422"):
        with_api(handler, lambda api: api.get_sorted_pricerecs("V3AA"))


@pytest.mark.parametrize("status", [200, 201])
def test_fx_submits_only_to_documented_write_endpoint_and_accepts_updates(status):
    def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/addfxrecord"
        assert json.loads(request.content) == {
            "baseCurrency": "USD", "quoteCurrency": "EUR", "date": "2026-12-04", "rate": 0.92584,
        }
        return httpx.Response(status)
    record = FxRecord("USD", "EUR", date(2026, 12, 4), 0.92584)
    assert with_api(handler, lambda api: api.add_fx_record(record)).status_code == status


@pytest.mark.parametrize("recovers", [True, False])
def test_fx_conflicts_are_retried_and_persistent_conflicts_fail(recovers):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200 if recovers and len(requests) == 3 else 409)

    record = FxRecord("USD", "EUR", date(2026, 12, 4), 0.92584)
    if recovers:
        assert with_api(handler, lambda api: api.add_fx_record(record), retries=2).status_code == 200
    else:
        with pytest.raises(RuntimeError, match="409"):
            with_api(handler, lambda api: api.add_fx_record(record), retries=2)
    assert len(requests) == 3


@pytest.mark.parametrize("currency", [None, "", "EURO", "12A"])
def test_invalid_currency_is_rejected(currency):
    with pytest.raises(ValueError):
        MinimalPriceRecord("V3AA", 8.3, date(2026, 12, 4), currency=currency)


def test_fx_history_reads_all_pairs_and_normalizes_dates_and_order():
    def handler(request):
        assert request.method == "GET"
        assert request.url.path == "/fxrecords"
        return httpx.Response(200, json=[
            {"baseCurrency": "USD", "quoteCurrency": "EUR", "date": "2026-12-04", "rate": 0.92584},
            {"baseCurrency": "eur", "quoteCurrency": "usd", "date": "2026-12-03T00:00:00Z", "rate": 1.08},
        ])
    assert with_api(handler, lambda api: api.get_fx_records()) == [
        FxRecord("EUR", "USD", date(2026, 12, 3), 1.08),
        FxRecord("USD", "EUR", date(2026, 12, 4), 0.92584),
    ]


def test_empty_fx_history_is_a_successful_empty_array():
    assert with_api(lambda request: httpx.Response(200, json=[]), lambda api: api.get_fx_records()) == []


@pytest.mark.parametrize("status", [404, 500])
def test_fx_history_failure_is_not_treated_as_an_empty_database(status):
    with pytest.raises(RuntimeError, match=str(status)):
        with_api(lambda request: httpx.Response(status), lambda api: api.get_fx_records())
