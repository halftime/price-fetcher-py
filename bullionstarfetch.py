import asyncio
from datetime import date, timedelta

import httpx

from bullionstarreply import BullionStarReply
from mywebapi import MyWebApi
from preciousmetals import PRECIOUS_METALS_LIST
from pricerecord import MinimalPriceRecord, normalize_currency
from recordsync import changed_prices


async def fetch_bullionstar_spot_price(
    fromIndex: str, toIndex: str = "EUR", period: str = "MAX", *,
    client: httpx.AsyncClient | None = None,
) -> dict[date, float]:
    if client is None:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as owned_client:
            return await fetch_bullionstar_spot_price(fromIndex, toIndex, period, client=owned_client)

    currency = normalize_currency(toIndex)
    response = await client.get("https://services.bullionstar.com/spot-chart/getChart", params={
        "product": "false", "productId": "0", "productTo": "false", "productIdTo": "0",
        "fromIndex": fromIndex, "toIndex": currency, "period": period,
        "width": "1000", "height": "1000", "timeZoneId": "Europe/Brussels", "weightUnit": "tr_oz",
    })
    response.raise_for_status()
    payload = response.json()
    reply = BullionStarReply(**payload)
    if reply.toIndex != currency or reply.fromIndex != fromIndex:
        raise ValueError("BullionStar returned an unexpected metal or currency")
    if not reply.dataSeries:
        return {}

    days_diff = (reply.endDate - reply.startDate).days
    first_offset = reply.dataSeries[0]["d"]
    delta = reply.dataSeries[-1]["d"] - first_offset
    prices = {}
    for point in reply.dataSeries:
        offset = round((point["d"] - first_offset) * days_diff / delta) if delta else 0
        prices[reply.startDate + timedelta(days=offset)] = point["v"]
    print(f"{fromIndex}/{currency} ; fetched {len(prices)} spot prices")
    return prices


async def main(
    api_url: str | None = None, *,
    existing_prices: dict[str, list[MinimalPriceRecord]] | None = None,
):
    api = MyWebApi(main_api_url=api_url)
    client = httpx.AsyncClient(timeout=30, follow_redirects=True)
    currency = "EUR"
    try:
        if existing_prices is None:
            existing_prices = {
                metal.symbol: await api.get_sorted_pricerecs(metal.symbol, currency=currency)
                for metal in PRECIOUS_METALS_LIST
            }
        for metal in PRECIOUS_METALS_LIST:
            prices = await fetch_bullionstar_spot_price(
                fromIndex=metal.symbol, toIndex=currency, client=client
            )
            source_records = [
                MinimalPriceRecord(
                    symbol=metal.symbol, price=price, date=record_date, currency=currency
                )
                for record_date, price in sorted(prices.items())
            ]
            records = changed_prices(source_records, existing_prices[metal.symbol])
            print(f"{metal.symbol}/{currency} ; price records to sync: {len(records)}")
            if records:
                await api.add_precious_metal(metal)
            for record in records:
                response = await api.add_price_record(record)
                if response.status_code not in (201, 409):
                    raise RuntimeError(f"Failed to sync {metal.symbol} on {record.date}: HTTP {response.status_code}")
            print(f"{metal.symbol}/{currency} ; synced {len(records)} price records")
    finally:
        try:
            await client.aclose()
        finally:
            await api.close()


if __name__ == "__main__":
    asyncio.run(main())
