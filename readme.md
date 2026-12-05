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

The order is FX, Morningstar funds, then BullionStar precious metals. FX is uploaded
first so the API can serve converted prices. A failure stops the run and returns a
nonzero exit code. The Windows launcher works from any directory and forwards its
arguments and exit code.

The default API URL is `http://192.168.129.222:8080`. Override it with `PRICE_API_URL`
or the runner's `--api-url` option. For example, to refresh a recent FX date range:

```powershell
.\run_fetchers.cmd --api-url http://localhost:8080 --fx-start-date 2026-12-01
```

Use `--fx-end-date YYYY-MM-DD` to set the final FX date; otherwise it is today.
These date options affect FX only. Fund and metal fetchers resume after the latest
price already stored for each ticker, or fetch full history when no records exist.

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

The FX fetcher uses [Frankfurter v2 with the ECB provider](https://frankfurter.dev/#filtering-by-provider).
It posts separate USD/EUR records to `/addfxrecord`; a rate of `0.92` means 1 USD =
0.92 EUR. It keeps published observation dates without filling weekends or holidays.
The API requires an exact-date rate when converting a stored price; a missing rate
returns HTTP 422 rather than an unconverted value.

There is no public FX read endpoint. Consequently, the FX fetcher upserts the
requested date range on every run instead of relying on a server-side latest date.
The default range starts January 4, 1999, to support historical price imports.
Use `--fx-start-date` on the runner, or `--start-date` on the FX script, for shorter
routine updates after the initial backfill. Re-running a range is safe: FX inserts
return HTTP 201 and updates return HTTP 200. FX HTTP 409 is retried and ultimately
fails if it persists. Price HTTP 409 means the existing price and currency were
updated successfully.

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
