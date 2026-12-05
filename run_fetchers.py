#!/usr/bin/env python3
"""Run FX first, followed by fund and precious-metal prices."""
import argparse
import asyncio
from datetime import date
import sys

import bullionstarfetch
import fxfetch
import morningstarfetch
from fxclient import FxClient
from mywebapi import MyWebApi
from pricerecord import FxRecord, MinimalPriceRecord


async def load_existing_records(
    api_url: str | None,
) -> tuple[list[FxRecord], dict[str, list[MinimalPriceRecord]]]:
    """Complete every API history read before any fetcher can upload changes."""
    api = MyWebApi(main_api_url=api_url)
    try:
        fx_records = await api.get_fx_records()
        prices = {}
        for fund in morningstarfetch.UCITS_FUNDS:
            prices[fund.symbol] = await api.get_sorted_pricerecs(
                fund.symbol,
                currency=morningstarfetch.MorningstarClient.get_price_currency(fund.morningStarId),
            )
        for metal in bullionstarfetch.PRECIOUS_METALS_LIST:
            prices[metal.symbol] = await api.get_sorted_pricerecs(metal.symbol, currency="EUR")
        print(f"Read {len(fx_records)} FX records and {sum(map(len, prices.values()))} price records.", flush=True)
        return fx_records, prices
    finally:
        await api.close()


async def run_all(
    api_url: str | None = None,
    fx_start_date: date = FxClient.FIRST_ECB_DATE,
    fx_end_date: date | None = None,
):
    print("Reading all existing API records before syncing...", flush=True)
    existing_fx, existing_prices = await load_existing_records(api_url)
    stages = [
        ("FX", lambda: fxfetch.main(api_url, fx_start_date, fx_end_date, existing_records=existing_fx)),
        ("Morningstar", lambda: morningstarfetch.morningstarasync(api_url=api_url, existing_prices=existing_prices)),
        ("BullionStar", lambda: bullionstarfetch.main(api_url=api_url, existing_prices=existing_prices)),
    ]
    for name, run in stages:
        print(f"Running {name} fetcher...", flush=True)
        await run()
        print(f"{name} fetcher completed.", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", help="API URL; defaults to PRICE_API_URL or the configured LAN API")
    parser.add_argument("--fx-start-date", type=date.fromisoformat, default=FxClient.FIRST_ECB_DATE)
    parser.add_argument("--fx-end-date", type=date.fromisoformat, help="Last FX date; defaults to today")
    args = parser.parse_args(argv)
    try:
        asyncio.run(run_all(args.api_url, args.fx_start_date, args.fx_end_date))
    except Exception as ex:
        print(f"Fetcher run failed: {ex}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
