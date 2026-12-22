# Public Market Data Collector

A small, independent tool that saves recent one-minute candles from Binance and Hyperliquid to your own computer. Hyperliquid is collected first and is the project's main data focus. Binance is supported as an optional comparison source; this project does not include a Binance data archive.

## Quick start

Install Python 3.10 or newer, then run:

```bash
python -m venv .venv
. .venv/bin/activate
pip install .
market-data-collect --output ./data --lookback-minutes 1000
```

To collect only Hyperliquid:

```bash
market-data-collect --output ./data --lookback-minutes 1000 --venues hyperliquid
```

To choose symbols instead of discovering currently shared markets:

```bash
market-data-collect --output ./data --symbols AAPL,TSLA --venues hyperliquid
```

Files are stored by exchange and symbol. Parquet is the default; use `--format csv.gz` for compressed CSV. Each run also writes `latest_report.json`, including requested minutes, returned rows, and missing minutes for every venue/symbol. Missing intervals are reported, never synthetically filled.

## Daily GitHub run

The included GitHub Actions workflow runs daily at 02:17 UTC and collects Hyperliquid only. Its data files are temporary workflow artifacts retained for 30 days. They are not a permanent public archive and are not committed to the repository. To keep a long-running personal archive, run the collector on a computer or server you control and back up its `data/` folder.

## What it does

- Reads public market endpoints only; no account login, keys, wallets, or trading.
- By default, checks the current shared symbol list and requests up to 1,000 recent minutes per run.
- Keeps existing local files and merges new minutes without duplicates.
- Writes data safely and checks the saved row count.
- GitHub Actions can run the collector daily and keep each run's files as a temporary artifact. It does not commit market files into Git history.

## Important limits

This is a recent-data collector, not a complete-history downloader. Hyperliquid minute history can have gaps, and a successful API response does not prove every historical minute exists. The report shows what was returned; it does not fill missing minutes or claim completeness. API limits and listed markets can change.

The code uses public endpoints. This repository does not grant permission to republish bulk historical exchange data. Anyone publishing collected files should first check the exchange's current rules. No exchange sponsors or endorses this project.

## Checks

```bash
pip install -e '.[test]'
pytest
```

## Data fields

`venue` and `symbol` identify the source and market. `minute_utc` is the UTC start time of the one-minute candle. `open`, `high`, `low`, and `close` are prices; `volume` is the exchange-reported volume. `source` names the public API used.

## License

The software is offered under the MIT License. This software license does not grant rights over exchange data.
