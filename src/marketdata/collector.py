from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests

BINANCE_INFO = "https://fapi.binance.com/fapi/v1/exchangeInfo"
BINANCE_KLINES = "https://fapi.binance.com/fapi/v1/klines"
HYPERLIQUID_INFO = "https://api.hyperliquid.xyz/info"
COLUMNS = ["venue", "symbol", "minute_utc", "open", "high", "low", "close", "volume", "source"]
MIN_REQUEST_INTERVAL_SECONDS = 1.0
_last_request_at = 0.0


def request_json(method: str, url: str, **kwargs: Any) -> Any:
    """Request public exchange data with bounded retries and a shared pacing interval."""
    global _last_request_at
    for attempt in range(5):
        wait = MIN_REQUEST_INTERVAL_SECONDS - (time.monotonic() - _last_request_at)
        if wait > 0:
            time.sleep(wait)
        try:
            response = requests.request(method, url, timeout=30, **kwargs)
            _last_request_at = time.monotonic()
            if response.status_code in {418, 429, 500, 502, 503, 504}:
                if attempt == 4:
                    response.raise_for_status()
                retry_after = response.headers.get("Retry-After")
                if response.status_code in {418, 429} and retry_after:
                    try:
                        delay = min(120, max(1, float(retry_after)))
                    except ValueError:
                        delay = min(30, 2**attempt)
                else:
                    delay = min(30, 2**attempt)
                time.sleep(delay)
                continue
            response.raise_for_status()
            return response.json()
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(min(30, 2**attempt))
    raise RuntimeError("request retry limit reached")


def discover_hyperliquid_symbols() -> list[str]:
    data = request_json("POST", HYPERLIQUID_INFO, json={"type": "metaAndAssetCtxs", "dex": "xyz"})
    if not isinstance(data, list) or not data or not isinstance(data[0].get("universe"), list):
        raise ValueError("Invalid Hyperliquid market list")
    return sorted({str(row["name"]).split(":", 1)[-1] for row in data[0]["universe"]
                   if str(row.get("name", "")).startswith("xyz:") and not row.get("isDelisted", False)})


def discover_symbols() -> list[str]:
    """Return currently trading Binance USDT perpetuals also listed on Hyperliquid xyz."""
    bn = request_json("GET", BINANCE_INFO)
    bn_symbols = {row["baseAsset"].upper() for row in bn["symbols"]
                  if row.get("quoteAsset") == "USDT" and row.get("contractType") == "TRADIFI_PERPETUAL"
                  and row.get("status") == "TRADING"}
    return sorted(bn_symbols & {symbol.upper() for symbol in discover_hyperliquid_symbols()})


def candle_rows(venue: str, symbol: str, start_ms: int, end_ms: int) -> list[dict[str, Any]]:
    if venue == "binance":
        raw = request_json("GET", BINANCE_KLINES, params={
            "symbol": f"{symbol}USDT", "interval": "1m", "startTime": start_ms,
            "endTime": end_ms, "limit": 1000,
        })
        return [{"venue": venue, "symbol": symbol,
                 "minute_utc": datetime.fromtimestamp(int(row[0]) / 1000, timezone.utc).isoformat(),
                 "open": float(row[1]), "high": float(row[2]), "low": float(row[3]),
                 "close": float(row[4]), "volume": float(row[5]), "source": "Binance public API"} for row in raw]
    if venue == "hyperliquid":
        raw = request_json("POST", HYPERLIQUID_INFO, json={
            "type": "candleSnapshot", "req": {"coin": f"xyz:{symbol}", "interval": "1m",
                                                   "startTime": start_ms, "endTime": end_ms},
        })
        return [{"venue": venue, "symbol": symbol,
                 "minute_utc": datetime.fromtimestamp(int(row["t"]) / 1000, timezone.utc).isoformat(),
                 "open": float(row["o"]), "high": float(row["h"]), "low": float(row["l"]),
                 "close": float(row["c"]), "volume": float(row["v"]), "source": "Hyperliquid public API"} for row in raw]
    raise ValueError(f"Unsupported venue: {venue}")


def _atomic_write(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = ".parquet" if path.suffix == ".parquet" else ".csv.gz"
    fd, name = tempfile.mkstemp(prefix=".market-data-", suffix=suffix, dir=path.parent)
    os.close(fd)
    temp = Path(name)
    try:
        if suffix == ".parquet":
            frame.to_parquet(temp, index=False)
            check = pd.read_parquet(temp)
        else:
            frame.to_csv(temp, index=False, compression="gzip")
            check = pd.read_csv(temp)
        if len(check) != len(frame):
            raise RuntimeError("Saved data did not pass the row-count check")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def quality_report(frame: pd.DataFrame, requested_start_ms: int, requested_end_ms: int) -> dict[str, Any]:
    expected = max(0, (requested_end_ms - requested_start_ms) // 60_000 + 1)
    if frame.empty:
        return {"requested_minutes": expected, "returned_rows": 0, "missing_minutes": expected,
                "first_utc": None, "last_utc": None, "complete_requested_window": False}
    times = pd.to_datetime(frame["minute_utc"], utc=True)
    observed = set((times.astype("int64") // 60_000_000).astype(int))
    expected_minutes = set(range(requested_start_ms // 60_000, requested_end_ms // 60_000 + 1))
    missing = len(expected_minutes - observed)
    return {"requested_minutes": expected, "returned_rows": len(frame), "missing_minutes": missing,
            "first_utc": times.min().isoformat(), "last_utc": times.max().isoformat(),
            "complete_requested_window": missing == 0}


def collect(output: Path, symbols: list[str] | None = None, lookback_minutes: int = 1000,
            file_format: str = "parquet", venues: tuple[str, ...] = ("hyperliquid", "binance")) -> dict[str, Any]:
    if lookback_minutes < 1 or lookback_minutes > 5000:
        raise ValueError("lookback_minutes must be between 1 and 5000")
    if file_format not in {"parquet", "csv.gz"}:
        raise ValueError("file_format must be parquet or csv.gz")
    selected = sorted({item.upper() for item in symbols}) if symbols else (
        discover_hyperliquid_symbols() if tuple(venues) == ("hyperliquid",) else discover_symbols())
    if not selected:
        raise RuntimeError("No shared active symbols were found")
    invalid_venues = set(venues) - {"hyperliquid", "binance"}
    if invalid_venues:
        raise ValueError(f"Unsupported venues: {sorted(invalid_venues)}")
    end_ms = (int(time.time() * 1000) // 60_000 - 1) * 60_000
    start_ms = end_ms - (lookback_minutes - 1) * 60_000
    reports, failures = [], []
    for symbol in selected:
        for venue in venues:
            try:
                rows = candle_rows(venue, symbol, start_ms, end_ms)
            except Exception as exc:
                failures.append({"venue": venue, "symbol": symbol, "error": f"{type(exc).__name__}: {exc}"})
                reports.append({"venue": venue, "symbol": symbol, "rows_received": 0, "total_rows": 0,
                                "first_utc": None, "last_utc": None,
                                "coverage": quality_report(pd.DataFrame(columns=COLUMNS), start_ms, end_ms)})
                continue
            frame = pd.DataFrame(rows, columns=COLUMNS)
            if not frame.empty:
                frame["minute_utc"] = pd.to_datetime(frame["minute_utc"], utc=True)
                frame = frame.drop_duplicates(["venue", "symbol", "minute_utc"], keep="last").sort_values("minute_utc")
                prices = frame[["open", "high", "low", "close"]]
                if (prices <= 0).any().any() or (frame["volume"] < 0).any():
                    raise ValueError(f"Invalid candle values for {venue}:{symbol}")
                if frame["minute_utc"].duplicated().any():
                    raise ValueError(f"Duplicate minutes for {venue}:{symbol}")
            extension = ".parquet" if file_format == "parquet" else ".csv.gz"
            target = output / venue / f"{symbol}_1m{extension}"
            if target.exists():
                previous = pd.read_parquet(target) if file_format == "parquet" else pd.read_csv(target)
            else:
                previous = pd.DataFrame(columns=COLUMNS)
            combined = pd.concat([previous, frame], ignore_index=True)
            if not combined.empty:
                combined["minute_utc"] = pd.to_datetime(combined["minute_utc"], utc=True)
                combined = combined.drop_duplicates(["venue", "symbol", "minute_utc"], keep="last").sort_values("minute_utc")
            _atomic_write(combined.loc[:, COLUMNS], target)
            reports.append({"venue": venue, "symbol": symbol, "rows_received": len(frame),
                            "total_rows": len(combined),
                            "first_utc": str(combined.minute_utc.min()) if not combined.empty else None,
                            "last_utc": str(combined.minute_utc.max()) if not combined.empty else None,
                            "coverage": quality_report(frame, start_ms, end_ms)})
    report = {"generated_at_utc": datetime.now(timezone.utc).isoformat(),
              "requested_lookback_minutes": lookback_minutes, "symbols": selected,
              "failed_markets": failures, "results": reports}
    output.mkdir(parents=True, exist_ok=True)
    (output / "latest_report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect recent public 1-minute candles for shared Binance/Hyperliquid markets.")
    parser.add_argument("--output", type=Path, default=Path("data"))
    parser.add_argument("--symbols", default="", help="Comma-separated symbols; default discovers the shared live list")
    parser.add_argument("--lookback-minutes", type=int, default=1000)
    parser.add_argument("--format", choices=("parquet", "csv.gz"), default="parquet")
    parser.add_argument("--venues", default="hyperliquid,binance", help="Comma-separated venues")
    args = parser.parse_args()
    symbols = [item.strip().upper() for item in args.symbols.split(",") if item.strip()] or None
    venues = tuple(item.strip().lower() for item in args.venues.split(",") if item.strip())
    report = collect(args.output, symbols=symbols, lookback_minutes=args.lookback_minutes,
                     file_format=args.format, venues=venues)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
