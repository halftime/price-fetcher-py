import argparse
import asyncio
from datetime import date

from fxclient import FxClient
from mywebapi import MyWebApi
from pricerecord import FxRecord
from recordsync import changed_fx


async def main(
    api_url: str | None = None,
    start_date: date = FxClient.FIRST_ECB_DATE,
    end_date: date | None = None,
    *, existing_records: list[FxRecord] | None = None,
):
    api = MyWebApi(main_api_url=api_url)
    client = FxClient()
    try:
        if existing_records is None:
            existing_records = await api.get_fx_records()
        records = await client.fetch_usd_eur_history(start_date=start_date, end_date=end_date)
        records = changed_fx(records, existing_records)
        print(f"USD/EUR ; FX records to sync: {len(records)}")
        for record in records:
            response = await api.add_fx_record(record)
            if response.status_code not in (200, 201):
                raise RuntimeError(f"Failed to sync FX rate on {record.date}: HTTP {response.status_code}")
        print(f"USD/EUR ; synced {len(records)} FX records")
    finally:
        try:
            await client.close()
        finally:
            await api.close()


def cli():
    parser = argparse.ArgumentParser(description="Sync daily ECB USD/EUR rates to /addfxrecord.")
    parser.add_argument("--api-url", help="API URL; defaults to PRICE_API_URL or the configured LAN API")
    parser.add_argument("--start-date", type=date.fromisoformat, default=FxClient.FIRST_ECB_DATE)
    parser.add_argument("--end-date", type=date.fromisoformat, help="Last date to fetch; defaults to today")
    args = parser.parse_args()
    asyncio.run(main(args.api_url, args.start_date, args.end_date))


if __name__ == "__main__":
    cli()
