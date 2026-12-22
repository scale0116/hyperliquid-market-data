# Hyperliquid Public Market Data

公开的 Hyperliquid XYZ 永续市场 1 分钟行情数据，包含可复核的历史 Parquet 数据集和近期 CSV 快照。

## Published datasets

### Historical panel

- Coverage: 101 markets, 27,068,658 one-minute rows
- Storage: 771 Zstandard-compressed Parquet partitions under `data/hyperliquid/history/`
- Partitioning: `symbol=<SYMBOL>/year=<YYYY>/month=<MM>/candles.parquet`
- Manifest: [`data/hyperliquid/history/manifest.json`](data/hyperliquid/history/manifest.json)
- Columns: `venue`, `symbol`, `minute_ms`, `open`, `high`, `low`, `close`, `volume`, `source`
- Internal ingestion columns are excluded from the public files.

This is a fixed publication of locally stored Hyperliquid candle data. It is not claimed to be the exchange's complete historical archive. Missing minutes remain missing; no forward-fill, interpolation, or synthetic candles are added.

### Recent snapshot

- Markets: the non-delisted `xyz:` markets returned by the public metadata endpoint at collection time
- Files: `data/hyperliquid/<SYMBOL>_1m.csv.gz`
- Coverage and hashes: [`snapshot.json`](snapshot.json)
- Data notes and CSV schema: [`DATA.md`](DATA.md)

The snapshot is a point-in-time public-API sample. Regenerate it with `uv run --with-editable . python scripts/publish_snapshot.py`.

## License and provenance

The code in this repository is MIT-licensed. That license does not grant any separate license to exchange data. The published records are identified with their source and publication metadata so users can perform their own compliance review.
