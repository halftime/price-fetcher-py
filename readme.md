# price-fetcher-py

Fetch prices and exchange rates for [price-web-api](https://github.com/halftime/price-web-api).
Python 3.11 or newer is required.

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Run all fetchers on Windows:

```powershell
.\run_fetchers.cmd
```

Or run the Python entry point on any platform:

```sh
python run_fetchers.py
```

The runner first reads all stored FX records from `/fxrecords` and the complete
price history of every configured fund and metal. All these API reads must succeed
before any uploads begin. That snapshot is reused by each fetcher.

The upload order is FX, Morningstar funds, then BullionStar precious metals. FX is
uploaded first so the API can serve converted prices. Only missing or changed
records are submitted. A failure stops the run and returns a nonzero exit code.
The Windows launcher works from any directory and forwards its arguments and exit
code. Each standalone fetcher also reads its existing API records before syncing.

The default API URL is `http://192.168.129.222:8080`. Override it with `PRICE_API_URL`
or the runner's `--api-url` option. For example, to refresh a recent FX date range:

```powershell
.\run_fetchers.cmd --api-url http://localhost:8080 --fx-start-date 2026-12-01
```

Use `--fx-end-date YYYY-MM-DD` to set the final FX date; otherwise it is today.
These date options affect FX only. Fund and metal fetchers compare their full
source histories against the stored dates and values, so they also repair older
gaps and corrections instead of only appending dates after the latest record.

Run the fetchers separately:

```sh
python morningstarfetch.py
python bullionstarfetch.py
python fxfetch.py --start-date 2026-12-01 --end-date 2026-12-05
```

All three honor `PRICE_API_URL`. The FX script also accepts `--api-url`.

Every `/addpricerecord` request explicitly includes `symbol`, `price`, `date`, and
`currency`. Morningstar preserves each configured listing's currency: USD for V3AA
and RBOT; EUR for VWCE, IWDA, VOLT, and SXRS. V3AA and RBOT fund IDs are mapped to
public listing IDs for their USD prices. BullionStar explicitly requests and stores
EUR per troy ounce. Historical reads explicitly request the source currency to
avoid the API's default EUR conversion while deciding which dates to sync.

Morningstar first requests daily closing prices from the legacy public endpoint.
If that endpoint returns its XML authorization error (service code 102), the
fetcher uses daily closes from Morningstar's chart service with the same listing
IDs. It collects and caches the chart token from the public Morningstar page,
including the current Nuxt page format. Empty or invalid JSON responses are
retried; persistent source failures stop the sync with a descriptive error.

The FX fetcher uses [Frankfurter v2 with the ECB provider](https://frankfurter.dev/#filtering-by-provider).
It posts separate USD/EUR records to `/addfxrecord`; a rate of `0.92` means 1 USD =
0.92 EUR. It keeps published observation dates without filling weekends or holidays.
The API requires an exact-date rate when converting a stored price; a missing rate
returns HTTP 422 rather than an unconverted value.

The FX fetcher reads `/fxrecords`, compares records by base currency, quote
currency, date, and full rate value, and uploads only missing or changed rates
within the requested source date range. Reverse pairs remain separate records.
The default range starts January 4, 1999, to support historical price imports.
Use `--fx-start-date` on the runner, or `--start-date` on the FX script, for shorter
routine updates after the initial backfill. Re-running a range skips unchanged
records: FX inserts return HTTP 201 and updates return HTTP 200. FX HTTP 409 is retried and ultimately
fails if it persists. Price HTTP 409 means the existing price and currency were
updated successfully.

Price comparisons match the API's two-decimal rounding with halfway values rounded
away from zero. For example, a source value of `8.319` matches an API value of
`8.32`, avoiding repeated uploads of an unchanged price. When a change is detected,
the full source value is submitted without rounding. Differences hidden by the
API's read rounding cannot be detected from these responses. Price reads also
return the requested currency, so they do not reveal a different underlying stored
currency when the API converts it. Comparison does not delete API records that are
absent from a source response.

The unused `pricecache.py` module and its SQLAlchemy dependency have been removed.
No local database or FX checkpoint is needed; resetting the API database can be
followed by a full run to resubmit history.

Run the local tests without the live API integration tests:

```powershell
python -m pip install pytest
python -m pytest tests -q -p no:cacheprovider --ignore-glob="*_test.py"
```

The files ending in `_test.py` are separate API integration tests. They read and
write the API selected by `--base-url`; they are not needed for the local checks.
