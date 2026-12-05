import asyncio
import os
from dataclasses import asdict
from datetime import date, datetime
from typing import Any

import httpx

from fund import FundInfo, PreciousMetal
from pricerecord import FxRecord, MinimalPriceRecord, normalize_currency


class MyWebApi:
    DEFAULT_URL = "http://192.168.129.222:8080"

    def __init__(
        self,
        main_api_url: str | None = None,
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        retry_delay_seconds: float = 0.75,
    ):
        self.client = httpx.AsyncClient(timeout=timeout_seconds)
        self.main_api_url = (main_api_url or os.environ.get("PRICE_API_URL") or self.DEFAULT_URL).rstrip("/")
        self.max_retries = max_retries
        self.retry_delay_seconds = retry_delay_seconds

    async def close(self):
        await self.client.aclose()

    async def _request(
        self, method: str, endpoint: str, *, retry_conflicts: bool = False, **kwargs: Any
    ) -> httpx.Response:
        url = f"{self.main_api_url}{endpoint}"
        if "json" in kwargs:
            kwargs["json"] = self._to_jsonable(kwargs["json"])

        for attempt in range(self.max_retries + 1):
            try:
                response = await self.client.request(method, url, **kwargs)
                retryable = response.status_code in (429, 500, 502, 503, 504) or (
                    retry_conflicts and response.status_code == 409
                )
                if not retryable or attempt == self.max_retries:
                    return response
                print(f"Retrying {method} {endpoint}: HTTP {response.status_code}")
            except httpx.RequestError as ex:
                if attempt == self.max_retries:
                    raise RuntimeError(f"Request failed: {method} {url}: {ex}") from ex
                print(f"Retrying {method} {endpoint}: {ex}")
            await asyncio.sleep(self.retry_delay_seconds * (attempt + 1))
        raise RuntimeError("max_retries must be non-negative")

    @classmethod
    def _to_jsonable(cls, value: Any) -> Any:
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        if isinstance(value, dict):
            return {key: cls._to_jsonable(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [cls._to_jsonable(item) for item in value]
        return value

    @staticmethod
    def _to_date(value: Any) -> date:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            return date.fromisoformat(value.split("T", 1)[0])
        raise ValueError(f"Unsupported date value: {value!r}")

    @staticmethod
    def _expect(response: httpx.Response, statuses: tuple[int, ...]) -> httpx.Response:
        if response.status_code not in statuses:
            raise RuntimeError(
                f"API request failed: HTTP {response.status_code}: {response.text[:300]}"
            )
        return response

    @classmethod
    def _parse_price(cls, payload: dict) -> MinimalPriceRecord:
        return MinimalPriceRecord(
            symbol=payload["symbol"], price=payload["price"],
            currency=payload["currency"], date=cls._to_date(payload["date"]),
        )

    async def add_fund(self, fund_data: FundInfo) -> httpx.Response:
        response = await self._request("POST", "/addfund", json={
            "symbol": fund_data.symbol, "name": fund_data.name,
            "morningStarId": fund_data.morningStarId, "isin": fund_data.isin,
        })
        return self._expect(response, (201, 409))

    async def add_precious_metal(self, metal_data: PreciousMetal) -> httpx.Response:
        response = await self._request("POST", "/addmetal", json={
            "symbol": metal_data.symbol, "name": metal_data.name,
        })
        return self._expect(response, (201, 409))

    async def get_sorted_pricerecs(
        self, ticker: str, currency: str = "EUR"
    ) -> list[MinimalPriceRecord]:
        response = await self._request(
            "GET", f"/prices/{ticker}", params={"currency": normalize_currency(currency)}
        )
        if response.status_code == 404:
            return []
        self._expect(response, (200,))
        records = [self._parse_price(item) for item in response.json()]
        return sorted(records, key=lambda record: record.date)

    async def get_price_record(
        self, ticker: str, price_date: date, currency: str = "EUR"
    ) -> MinimalPriceRecord | None:
        response = await self._request(
            "GET", f"/pricerecord/{ticker}/{price_date.isoformat()}",
            params={"currency": normalize_currency(currency)},
        )
        if response.status_code == 404:
            return None
        return self._parse_price(self._expect(response, (200,)).json())

    async def add_price_record(self, record: MinimalPriceRecord) -> httpx.Response:
        response = await self._request("POST", "/addpricerecord", json={
            "symbol": record.symbol, "price": record.price,
            "date": record.date, "currency": normalize_currency(record.currency),
        })
        return self._expect(response, (201, 409))

    async def add_fx_record(self, record: FxRecord) -> httpx.Response:
        response = await self._request(
            "POST", "/addfxrecord", json=asdict(record), retry_conflicts=True
        )
        # FX conflicts are retryable failures; updates return HTTP 200.
        return self._expect(response, (200, 201))

    async def get_fx_records(self) -> list[FxRecord]:
        response = await self._request("GET", "/fxrecords")
        self._expect(response, (200,))
        records = [
            FxRecord(
                baseCurrency=item["baseCurrency"], quoteCurrency=item["quoteCurrency"],
                date=self._to_date(item["date"]), rate=item["rate"],
            )
            for item in response.json()
        ]
        return sorted(records, key=lambda record: (record.baseCurrency, record.quoteCurrency, record.date))
