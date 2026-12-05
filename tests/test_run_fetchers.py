import asyncio
from datetime import date

import pytest

import run_fetchers


def test_runner_runs_fx_before_funds_and_metals_and_forwards_configuration(monkeypatch):
    calls = []
    stored_fx, stored_prices = [], {}

    async def read_all(api_url):
        calls.append(("read all", api_url))
        return stored_fx, stored_prices

    async def fx(api_url, start, end, *, existing_records):
        assert existing_records is stored_fx
        calls.append(("FX", api_url, start, end))

    async def funds(*, api_url, existing_prices):
        assert existing_prices is stored_prices
        calls.append(("Morningstar", api_url))

    async def metals(*, api_url, existing_prices):
        assert existing_prices is stored_prices
        calls.append(("BullionStar", api_url))

    monkeypatch.setattr(run_fetchers, "load_existing_records", read_all)
    monkeypatch.setattr(run_fetchers.fxfetch, "main", fx)
    monkeypatch.setattr(run_fetchers.morningstarfetch, "morningstarasync", funds)
    monkeypatch.setattr(run_fetchers.bullionstarfetch, "main", metals)
    asyncio.run(run_fetchers.run_all("http://example.test", date(2026, 12, 1), date(2026, 12, 5)))
    assert calls == [
        ("read all", "http://example.test"),
        ("FX", "http://example.test", date(2026, 12, 1), date(2026, 12, 5)),
        ("Morningstar", "http://example.test"), ("BullionStar", "http://example.test"),
    ]


def test_runner_stops_on_failure_and_returns_a_nonzero_exit_code(monkeypatch, capsys):
    async def read_all(api_url):
        return [], {}

    async def fail(*args, **kwargs):
        raise RuntimeError("FX upload failed")

    async def unexpected(**kwargs):
        pytest.fail("Prices must not run after an FX failure")

    monkeypatch.setattr(run_fetchers.fxfetch, "main", fail)
    monkeypatch.setattr(run_fetchers, "load_existing_records", read_all)
    monkeypatch.setattr(run_fetchers.morningstarfetch, "morningstarasync", unexpected)
    assert run_fetchers.main([]) == 1
    assert "FX upload failed" in capsys.readouterr().err


@pytest.mark.parametrize("fails", [False, True])
def test_runner_reads_every_history_and_aborts_before_uploads_on_read_failure(monkeypatch, fails):
    calls = []

    class FakeApi:
        def __init__(self, **kwargs):
            pass

        async def get_fx_records(self):
            calls.append("FX")
            return []

        async def get_sorted_pricerecs(self, symbol, *, currency):
            calls.append((symbol, currency))
            if fails and symbol == run_fetchers.bullionstarfetch.PRECIOUS_METALS_LIST[-1].symbol:
                raise RuntimeError("Stored prices unavailable")
            return []

        async def close(self):
            calls.append("closed")

    async def unexpected(*args, **kwargs):
        pytest.fail("A failed preflight must not start any uploads")

    monkeypatch.setattr(run_fetchers, "MyWebApi", FakeApi)
    if fails:
        monkeypatch.setattr(run_fetchers.fxfetch, "main", unexpected)
        assert run_fetchers.main([]) == 1
    else:
        assert asyncio.run(run_fetchers.load_existing_records(None)) == (
            [], {item[0]: [] for item in calls if isinstance(item, tuple)}
        )
    assert calls == [
        "FX", ("VWCE", "EUR"), ("V3AA", "USD"), ("IWDA", "EUR"),
        ("RBOT", "USD"), ("VOLT", "EUR"), ("SXRS", "EUR"),
        ("XAG", "EUR"), ("XAU", "EUR"), ("XPT", "EUR"), "closed",
    ]
