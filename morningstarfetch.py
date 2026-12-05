from datetime import date
from ucitsfunds import UCITS_FUNDS
from mywebapi import MyWebApi
from pricerecord import MinimalPriceRecord
from morningstarclient import MorningstarClient
from recordsync import changed_prices
import httpx
import asyncio


async def _sync_price_records_to_api(
    api: MyWebApi, ticker: str, records: list[MinimalPriceRecord]
) -> None:
    print(f"{ticker} ; price records to sync: {len(records)}")
    for pr in records:
        httpx_response: httpx.Response = await api.add_price_record(pr)
        if httpx_response.status_code == 201:
            print(f"Added price record for {ticker} on {pr.date}")
        elif httpx_response.status_code == 409:
            print(f"Updated price record for {ticker} on {pr.date}")
        else:
            raise RuntimeError(f"Failed to add {ticker} on {pr.date}: HTTP {httpx_response.status_code}")


async def morningstarasync(
    api_url: str | None = None, *,
    existing_prices: dict[str, list[MinimalPriceRecord]] | None = None,
):
    ms_client = MorningstarClient()
    try:
        api = MyWebApi(main_api_url=api_url)
        try:
            if existing_prices is None:
                existing_prices = {
                    fund.symbol: await api.get_sorted_pricerecs(
                        fund.symbol, currency=ms_client.get_price_currency(fund.morningStarId)
                    )
                    for fund in UCITS_FUNDS
                }
            for f in UCITS_FUNDS:
                currency = ms_client.get_price_currency(f.morningStarId)
                source_series = await ms_client.fetch_price_history(
                    f.morningStarId,
                    start_date=date(1900, 1, 1),
                )

                cached_pricerecords = [
                    MinimalPriceRecord(symbol=f.symbol, price=s.close, date=s.date, currency=currency)
                    for s in source_series
                    if s.close is not None
                ]
                cached_pricerecords = changed_prices(cached_pricerecords, existing_prices[f.symbol])
                if cached_pricerecords:
                    await api.add_fund(f)

                await _sync_price_records_to_api(api, f.symbol, cached_pricerecords)
        finally:
            await api.close()
    finally:
        await ms_client.close()

if __name__ == "__main__":
    asyncio.run(morningstarasync())
