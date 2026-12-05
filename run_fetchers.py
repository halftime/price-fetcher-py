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


async def run_all(
    api_url: str | None = None,
    fx_start_date: date = FxClient.FIRST_ECB_DATE,
    fx_end_date: date | None = None,
):
    stages = [
        ("FX", lambda: fxfetch.main(api_url, fx_start_date, fx_end_date)),
        ("Morningstar", lambda: morningstarfetch.morningstarasync(api_url=api_url)),
        ("BullionStar", lambda: bullionstarfetch.main(api_url=api_url)),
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
