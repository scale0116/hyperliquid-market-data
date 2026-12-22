# Data notes

The repository contains collector code only. It does not contain the privately maintained candle files from any local project.

Hyperliquid's endpoint response is the source for saved candles. A returned row is not evidence that every minute in the requested interval was present. Files can start later than expected, end before the latest minute, or have missing minutes. Use `latest_report.json` to check what each run actually received, and perform a separate gap check before research or reuse.

The daily GitHub workflow collects Hyperliquid only. It keeps each run's output as a temporary artifact for 30 days; it does not build or publish a permanent historical archive. Binance is available only as an optional collector source.

The official Hyperliquid documentation describes an archive of some historical market data and says updates may be delayed or data may be missing. It also says historical candles are not included in that archive and can be recorded through the API. The documentation does not clearly grant permission to republish a bulk candle archive. Therefore this project does not include or automatically publish bulk historical data.

Sources:
- Hyperliquid historical data: https://hyperliquid.gitbook.io/hyperliquid-docs/historical-data
- Hyperliquid API information: https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint

Before distributing bulk data, verify the exchange's current rules. The MIT license applies only to this repository's software and documentation, not to exchange data.
