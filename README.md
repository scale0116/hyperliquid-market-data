# Hyperliquid Public Market Data

Recent 1-minute candles from Hyperliquid's public XYZ perpetual markets, collected as a timestamped snapshot with per-market coverage and SHA-256 checksums.

## Latest snapshot

- Requested window: 60 completed UTC minutes
- Markets: all non-delisted `xyz:` markets returned by the public metadata endpoint at collection time
- Data files: `data/hyperliquid/<SYMBOL>_1m.csv.gz`
- Coverage and hashes: [`snapshot.json`](snapshot.json)
- Data notes and schema: [`DATA.md`](DATA.md)

Missing minutes are reported and are not filled with synthetic candles. The snapshot is a point-in-time public-API sample, not a complete history. Regenerate with `uv run --with-editable . python scripts/publish_snapshot.py`.
