import asyncio
from datetime import date

import httpx

from pricerecord import FxRecord


class FxFetchError(RuntimeError):
    pass


class FxClient:
    URL = "https://api.frankfurter.dev/v2/rates"
    FIRST_ECB_DATE = date(1999, 1, 4)

    def __init__(self, timeout_seconds: float = 30, retries: int = 3, base_delay: float = 1):
        self.client = httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=True)
        self.retries = retries
        self.base_delay = base_delay

    async def close(self):
        await self.client.aclose()

    async def fetch_usd_eur_history(
        self, start_date: date = FIRST_ECB_DATE, end_date: date | None = None
    ) -> list[FxRecord]:
        """Return ECB observations in EUR per 1 USD, without filling missing dates."""
        end_date = end_date or date.today()
        if start_date > end_date:
            raise ValueError("FX start date must not be after end date")
        start_date = max(start_date, self.FIRST_ECB_DATE)
        if start_date > end_date:
            return []
        params = {
            "base": "USD", "quotes": "EUR", "providers": "ecb",
            "from": start_date.isoformat(), "to": end_date.isoformat(),
        }
        for attempt in range(self.retries + 1):
            try:
                response = await self.client.get(self.URL, params=params)
                response.raise_for_status()
                payload = response.json()
                break
            except (httpx.RequestError, httpx.HTTPStatusError, ValueError) as ex:
                retryable = not isinstance(ex, httpx.HTTPStatusError) or ex.response.status_code in (
                    429, 500, 502, 503, 504
                )
                if attempt >= self.retries or not retryable:
                    raise FxFetchError(f"Failed to fetch USD/EUR rates: {ex}") from ex
                await asyncio.sleep(self.base_delay * (attempt + 1))

        try:
            if not isinstance(payload, list):
                raise TypeError("Expected a list of FX observations")
            records = []
            for item in payload:
                if item["base"] != "USD" or item["quote"] != "EUR":
                    raise ValueError("Expected USD/EUR, quoted as EUR per USD")
                record = FxRecord("USD", "EUR", date.fromisoformat(item["date"]), item["rate"])
                if start_date <= record.date <= end_date:
                    records.append(record)
        except (KeyError, TypeError, ValueError) as ex:
            raise FxFetchError(f"Invalid USD/EUR response: {ex}") from ex
        return sorted(records, key=lambda record: record.date)
