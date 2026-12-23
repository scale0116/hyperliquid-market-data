<div align="center">

# Hyperliquid Market Data

**An open, reproducible dataset of Hyperliquid XYZ perpetual 1-minute candles.**

Download historical Parquet partitions, inspect coverage and checksums, or use the Python collector to build your own public-market-data pipeline.

[![Daily Data Update](https://github.com/scale0116/hyperliquid-market-data/actions/workflows/daily.yml/badge.svg)](https://github.com/scale0116/hyperliquid-market-data/actions/workflows/daily.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Parquet](https://img.shields.io/badge/data-Parquet-50ABF1)](https://parquet.apache.org/)
[![License: MIT](https://img.shields.io/badge/code%20license-MIT-green.svg)](LICENSE)

[Browse the data](data/hyperliquid/history/) · [Read data notes](DATA.md) · [Report an issue](https://github.com/scale0116/hyperliquid-market-data/issues) · [Star the project](https://github.com/scale0116/hyperliquid-market-data)

</div>

## What is this?

This repository publishes **Hyperliquid XYZ perpetual market data** as monthly-partitioned Parquet files. It is designed for researchers, quant developers, data engineers, and open-source contributors who need inspectable 1-minute OHLCV data for analysis, backtesting experiments, and reproducible data workflows.

The repository combines a published historical panel with a scheduled public-API collector. Every update is merged into the history, checked for duplicate `(symbol, minute_ms)` keys, and described by a machine-readable manifest with per-file SHA-256 hashes.

> This is a community-maintained dataset, not an official Hyperliquid archive. Coverage varies by market and time. Missing minutes are not fabricated or silently forward-filled.

## Dataset at a glance

| Property | Details |
| --- | --- |
| Venue | Hyperliquid, XYZ namespace |
| Market data | 1-minute OHLCV candles |
| Historical format | Zstandard-compressed Parquet |
| Partition layout | `symbol=<SYMBOL>/year=<YYYY>/month=<MM>/candles.parquet` |
| Public schema | `venue`, `symbol`, `minute_ms`, `open`, `high`, `low`, `close`, `volume`, `source` |
| Coverage and hashes | [`data/hyperliquid/history/manifest.json`](data/hyperliquid/history/manifest.json) |
| Collection schedule | Daily at 04:00 and 16:00 UTC (12:00 and 24:00 Asia/Shanghai) via GitHub Actions |
| API source | Hyperliquid public Info endpoint, `candleSnapshot` |

Counts and time bounds change as the daily workflow publishes new data. The manifest is the authoritative source for the current file count, symbol count, row count, per-file ranges, byte sizes, and checksums.

## Download the historical data

Clone the repository to get the complete Git-tracked dataset:

```bash
git clone https://github.com/scale0116/hyperliquid-market-data.git
cd hyperliquid-market-data
```

To download only one symbol/month partition from GitHub, open the matching path under [`data/hyperliquid/history/`](data/hyperliquid/history/). Each file is a standard Parquet file and can be read without project-specific tooling.

### Read with Python and pandas

```python
import pandas as pd

candles = pd.read_parquet(
    "data/hyperliquid/history/symbol=AAPL/year=2026/month=12/candles.parquet"
)
print(candles.head())
```

### Read with DuckDB

```sql
SELECT symbol, minute_ms, open, high, low, close, volume
FROM read_parquet(
  'data/hyperliquid/history/symbol=AAPL/year=2026/month=12/candles.parquet'
)
ORDER BY minute_ms;
```

To combine a set of partitions with DuckDB:

```sql
SELECT symbol, minute_ms, close, volume
FROM read_parquet('data/hyperliquid/history/symbol=AAPL/year=*/month=*/candles.parquet')
ORDER BY minute_ms;
```

`minute_ms` is a UTC Unix timestamp in milliseconds. Convert it to a timestamp in your analysis tool before joining against data that uses another time convention.

## Verify files against the manifest

The manifest contains a SHA-256 checksum and row count for every published Parquet file. This Python snippet checks a downloaded partition:

```python
import hashlib
import json
from pathlib import Path

manifest = json.loads(Path("data/hyperliquid/history/manifest.json").read_text())
entry = next(x for x in manifest["files"] if x["file"].endswith(
    "symbol=AAPL/year=2026/month=12/candles.parquet"
))
path = Path(entry["file"])
actual = hashlib.sha256(path.read_bytes()).hexdigest()
assert actual == entry["sha256"], "SHA-256 mismatch"
print(f"Verified {entry['rows']} rows: {path}")
```

## Data fields

| Field | Type / unit | Description |
| --- | --- | --- |
| `venue` | string | Venue identifier; `hyperliquid` for this dataset |
| `symbol` | string | XYZ market symbol, without the `xyz:` namespace prefix |
| `minute_ms` | integer, UTC milliseconds | Candle start time as Unix milliseconds |
| `open` | decimal number | Open price for the minute |
| `high` | decimal number | Highest price reported for the minute |
| `low` | decimal number | Lowest price reported for the minute |
| `close` | decimal number | Close price for the minute |
| `volume` | decimal number | Candle volume as returned by the public API |
| `source` | string | Provenance label for the source record |

See [`DATA.md`](DATA.md) for source details, coverage limitations, and licensing notes.

## Daily updates and data quality

The GitHub Actions workflow runs daily. It requests the latest **2,880 completed UTC minutes (48 hours)** for each discovered XYZ market, leaving an overlap between daily runs so temporarily missed recent candles can be picked up when the API still serves them.

The workflow then:

1. Records returned rows, requested-window coverage, and failed markets in a collection report.
2. Merges returned candles into the matching symbol/year/month Parquet partitions.
3. De-duplicates on `(symbol, minute_ms)`; a newly returned candle replaces the prior value for the same key.
4. Rebuilds the manifest with per-file row counts, time bounds, sizes, and SHA-256 checksums.
5. Checks Parquet readability, schema, duplicate keys, and manifest totals before publishing changes.

A missing minute is **not automatically proof of a failed request**: a market may have no trade during that minute and the API may not emit an empty candle. Missing minutes are never synthesized. The daily overlap can repair recent gaps only when the public endpoint returns those timestamps; it cannot guarantee recovery of every historical gap or data that the endpoint no longer exposes. API failures are recorded and cause the workflow's collection validation to fail rather than being silently treated as a clean update.

View [workflow runs](https://github.com/scale0116/hyperliquid-market-data/actions/workflows/daily.yml) for execution status and logs.

## Run the collector yourself

Requirements: Python 3.10 or later. With `uv`:

```bash
uv run --with-editable . market-data-collect \
  --output ./local-data \
  --lookback-minutes 2880 \
  --venues hyperliquid \
  --format parquet
```

The collector discovers active Hyperliquid XYZ markets when `--venues hyperliquid` is selected. It writes per-market data and `latest_report.json` under the output directory. The supported request window is up to 5,000 minutes per run. Public API availability and rate limits apply.

## Repository layout

```text
data/
└── hyperliquid/
    ├── history/
    │   ├── manifest.json
    │   └── symbol=<SYMBOL>/year=<YYYY>/month=<MM>/candles.parquet
    └── <SYMBOL>_1m.csv.gz       # point-in-time snapshot files
scripts/
├── merge_hyperliquid_history.py
└── publish_snapshot.py
src/marketdata/collector.py
.github/workflows/daily.yml
```

The `data/hyperliquid/` CSV gzip files and [`snapshot.json`](snapshot.json) are a separate point-in-time snapshot. The scheduled historical update writes to `data/hyperliquid/history/`; it does not use the snapshot as its archive.

## Contributing

Bug reports, reproducibility checks, documentation improvements, and code contributions are welcome. Please open an [issue](https://github.com/scale0116/hyperliquid-market-data/issues) with the affected symbol, UTC time range, expected behavior, and a small reproducible example when possible.

Before opening a pull request, run:

```bash
uv run --with-editable . pytest -q
python -m compileall -q src tests scripts
git diff --check
```

Do not include credentials, account data, private trading records, or unrelated venue datasets in issues or pull requests.

## Licensing and data-use notice

The repository's **code** is licensed under the [MIT License](LICENSE). The MIT license does not grant rights to exchange data. Candle data is sourced from public Hyperliquid endpoints and may be subject to separate terms, restrictions, or redistribution conditions. Users are responsible for reviewing applicable terms before relying on or redistributing the data.

This dataset is provided for research and engineering use without a guarantee of completeness, continuity, accuracy, or fitness for trading decisions. It is not financial advice and should not be treated as an execution-grade market feed.

## Search terms

Hyperliquid market data, Hyperliquid historical data, Hyperliquid OHLCV, Hyperliquid 1-minute candles, XYZ perpetual data, crypto market data, Parquet dataset, cryptocurrency research data, open-source market data collector.
