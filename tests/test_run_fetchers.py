import asyncio
from datetime import date

import pytest

import run_fetchers


def test_runner_runs_fx_before_funds_and_metals_and_forwards_configuration(monkeypatch):
    calls = []

    async def fx(api_url, start, end):
        calls.append(("FX", api_url, start, end))

    async def funds(*, api_url):
        calls.append(("Morningstar", api_url))

    async def metals(*, api_url):
        calls.append(("BullionStar", api_url))

    monkeypatch.setattr(run_fetchers.fxfetch, "main", fx)
    monkeypatch.setattr(run_fetchers.morningstarfetch, "morningstarasync", funds)
    monkeypatch.setattr(run_fetchers.bullionstarfetch, "main", metals)
    asyncio.run(run_fetchers.run_all("http://example.test", date(2026, 12, 1), date(2026, 12, 5)))
    assert calls == [
        ("FX", "http://example.test", date(2026, 12, 1), date(2026, 12, 5)),
        ("Morningstar", "http://example.test"), ("BullionStar", "http://example.test"),
    ]


def test_runner_stops_on_failure_and_returns_a_nonzero_exit_code(monkeypatch, capsys):
    async def fail(*args):
        raise RuntimeError("FX upload failed")

    async def unexpected(**kwargs):
        pytest.fail("Prices must not run after an FX failure")

    monkeypatch.setattr(run_fetchers.fxfetch, "main", fail)
    monkeypatch.setattr(run_fetchers.morningstarfetch, "morningstarasync", unexpected)
    assert run_fetchers.main([]) == 1
    assert "FX upload failed" in capsys.readouterr().err
