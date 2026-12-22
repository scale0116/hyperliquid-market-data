from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

HISTORY_COLUMNS = ["venue", "symbol", "minute_ms", "open", "high", "low", "close", "volume", "source"]
KEY_COLUMNS = ["symbol", "minute_ms"]


def atomic_parquet(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".history-", suffix=".parquet", dir=path.parent)
    os.close(fd)
    temp = Path(name)
    try:
        frame.to_parquet(temp, index=False, compression="zstd")
        check = pd.read_parquet(temp)
        if len(check) != len(frame) or list(check.columns) != HISTORY_COLUMNS:
            raise RuntimeError(f"Parquet verification failed for {path}")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def normalise(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    if "minute_utc" in frame.columns:
        parsed = pd.to_datetime(frame["minute_utc"], utc=True)
        frame["minute_ms"] = parsed.dt.as_unit("ms").astype("int64")
    missing = set(HISTORY_COLUMNS) - set(frame.columns)
    if missing:
        raise ValueError(f"incoming data is missing columns: {sorted(missing)}")
    out = frame.loc[:, HISTORY_COLUMNS].copy()
    out["venue"] = out["venue"].astype(str)
    out["symbol"] = out["symbol"].astype(str).str.upper()
    out["minute_ms"] = out["minute_ms"].astype("int64")
    for column in ["open", "high", "low", "close", "volume"]:
        out[column] = pd.to_numeric(out[column], errors="raise")
    if (out[["open", "high", "low", "close"]] <= 0).any().any() or (out["volume"] < 0).any():
        raise ValueError("incoming data contains invalid candle values")
    if out[KEY_COLUMNS].duplicated().any():
        out = out.drop_duplicates(KEY_COLUMNS, keep="last")
    return out.sort_values(KEY_COLUMNS).reset_index(drop=True)


def load_incoming(path: Path) -> pd.DataFrame:
    files = sorted(path.glob("hyperliquid/*_1m.parquet"))
    if not files:
        raise RuntimeError(f"no Hyperliquid Parquet files found under {path}")
    frames = []
    for file in files:
        frame = pd.read_parquet(file)
        if frame.empty:
            continue
        frames.append(normalise(frame))
    if not frames:
        raise RuntimeError("all incoming Hyperliquid files are empty")
    return pd.concat(frames, ignore_index=True).drop_duplicates(KEY_COLUMNS, keep="last").sort_values(KEY_COLUMNS)


def existing_files(history: Path) -> list[Path]:
    return sorted(history.glob("symbol=*/year=*/month=*/candles.parquet"))


def rebuild_manifest(history: Path, incoming_rows: int) -> dict[str, Any]:
    files = []
    all_symbols: set[str] = set()
    total_rows = 0
    total_bytes = 0
    first_ms: int | None = None
    last_ms: int | None = None
    for path in existing_files(history):
        frame = pd.read_parquet(path)
        if list(frame.columns) != HISTORY_COLUMNS:
            raise RuntimeError(f"invalid history schema: {path}")
        if frame[KEY_COLUMNS].duplicated().any():
            raise RuntimeError(f"duplicate natural keys in history: {path}")
        if frame.empty:
            raise RuntimeError(f"empty history partition: {path}")
        symbols = set(frame["symbol"].astype(str))
        if len(symbols) != 1:
            raise RuntimeError(f"partition contains multiple symbols: {path}")
        symbol = next(iter(symbols))
        all_symbols.update(symbols)
        minutes = frame["minute_ms"].astype("int64")
        lo, hi = int(minutes.min()), int(minutes.max())
        total_rows += len(frame)
        total_bytes += path.stat().st_size
        first_ms = lo if first_ms is None else min(first_ms, lo)
        last_ms = hi if last_ms is None else max(last_ms, hi)
        files.append({
            "file": str(path.relative_to(history.parent.parent.parent)),
            "symbol": symbol,
            "rows": len(frame),
            "first_minute_ms": lo,
            "last_minute_ms": hi,
            "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        })
    manifest = {
        "dataset": "Hyperliquid 1-minute candles",
        "source": "Hyperliquid public candleSnapshot API, merged with previously published history",
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "format": "Parquet Zstandard",
        "columns": HISTORY_COLUMNS,
        "excluded_internal_columns": ["fetched_at_utc", "ingest_run_id"],
        "file_count": len(files),
        "symbol_count": len(all_symbols),
        "total_rows": total_rows,
        "total_bytes": total_bytes,
        "first_minute_ms": first_ms,
        "last_minute_ms": last_ms,
        "incoming_rows_merged": incoming_rows,
        "files": files,
    }
    (history / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def merge(incoming: Path, history: Path) -> dict[str, Any]:
    history.mkdir(parents=True, exist_ok=True)
    new_rows = load_incoming(incoming)
    touched: set[tuple[str, int, int]] = set()
    new_rows["year"] = pd.to_datetime(new_rows["minute_ms"], unit="ms", utc=True).dt.year
    new_rows["month"] = pd.to_datetime(new_rows["minute_ms"], unit="ms", utc=True).dt.month
    for (symbol, year, month), group in new_rows.groupby(["symbol", "year", "month"], sort=True):
        target = history / f"symbol={symbol}" / f"year={int(year)}" / f"month={int(month):02d}" / "candles.parquet"
        previous = pd.read_parquet(target) if target.exists() else pd.DataFrame(columns=HISTORY_COLUMNS)
        if not previous.empty:
            previous = normalise(previous.assign(minute_utc=pd.to_datetime(previous["minute_ms"], unit="ms", utc=True)))
        combined = pd.concat([previous, group[HISTORY_COLUMNS]], ignore_index=True)
        combined = combined.drop_duplicates(KEY_COLUMNS, keep="last").sort_values(KEY_COLUMNS).reset_index(drop=True)
        atomic_parquet(combined.loc[:, HISTORY_COLUMNS], target)
        touched.add((str(symbol), int(year), int(month)))
    manifest = rebuild_manifest(history, len(new_rows))
    return {"incoming_rows": len(new_rows), "partitions_updated": len(touched), **{k: manifest[k] for k in ("file_count", "symbol_count", "total_rows")}}


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge a successful Hyperliquid collection into monthly history partitions.")
    parser.add_argument("--incoming", type=Path, required=True)
    parser.add_argument("--history", type=Path, required=True)
    args = parser.parse_args()
    result = merge(args.incoming, args.history)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
