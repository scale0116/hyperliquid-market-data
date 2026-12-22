# Published Data

## Historical Parquet panel

- Source: locally stored canonical Hyperliquid candle partitions from the research data store
- Venue filter: `venue=hyperliquid`
- Published rows: 27,068,658
- Markets: 101
- Partitions: 771
- Format: Parquet with Zstandard compression
- Files: `data/hyperliquid/history/symbol=<SYMBOL>/year=<YYYY>/month=<MM>/candles.parquet`
- Manifest and SHA-256 checksums: [`data/hyperliquid/history/manifest.json`](data/hyperliquid/history/manifest.json)
- Time column: `minute_ms`, UTC Unix milliseconds
- Columns: `venue`, `symbol`, `minute_ms`, `open`, `high`, `low`, `close`, `volume`, `source`

The public export intentionally omits internal fields such as `fetched_at_utc` and `ingest_run_id`. The data is a fixed publication of the rows available in the local store at export time. It is not an official Hyperliquid archive and does not claim complete coverage for every market or date. Gaps are retained as gaps.

## Recent CSV snapshot

- Source endpoint: Hyperliquid public `candleSnapshot` Info endpoint
- API endpoint: `https://api.hyperliquid.xyz/info`
- Collected at: recorded in `snapshot.json`
- Requested window: up to 5,000 completed UTC minutes per market; the endpoint may return fewer minutes
- Files: one gzip CSV per market under `data/hyperliquid/`
- Columns: `venue,symbol,minute_utc,open,high,low,close,volume,source`
- Gap policy: no synthetic candles; missing requested minutes are recorded in `snapshot.json`

Run `python scripts/publish_snapshot.py` to regenerate the API snapshot and its coverage report. That command does not rebuild the historical panel.

## Reproducibility

Parquet files can be read with DuckDB, PyArrow, pandas, or other standard Parquet readers. The manifest records each file's row count, time bounds, byte size, and SHA-256 checksum.

The code in this repository is MIT-licensed. Code licensing does not grant a separate license to exchange data; users should perform their own data-use and redistribution review.
