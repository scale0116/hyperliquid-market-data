from __future__ import annotations

import gzip
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from marketdata.collector import HYPERLIQUID_INFO, candle_rows, discover_hyperliquid_symbols, quality_report  # noqa: E402


def main() -> int:
    lookback = 5000
    end_ms = int(datetime.now(timezone.utc).timestamp() * 1000) // 60_000 * 60_000 - 60_000
    start_ms = end_ms - (lookback - 1) * 60_000
    symbols = discover_hyperliquid_symbols()
    out = ROOT / "data" / "hyperliquid"
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for symbol in symbols:
        frame = pd.DataFrame(candle_rows("hyperliquid", symbol, start_ms, end_ms))
        if not frame.empty:
            frame["minute_utc"] = pd.to_datetime(frame["minute_utc"], utc=True)
            frame = frame.drop_duplicates("minute_utc").sort_values("minute_utc")
        path = out / f"{symbol}_1m.csv.gz"
        frame.to_csv(path, index=False, compression="gzip")
        results.append({
            "symbol": symbol,
            "rows": len(frame),
            "coverage": quality_report(frame, start_ms, end_ms),
            "file": str(path.relative_to(ROOT)),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "bytes": path.stat().st_size,
        })
    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": HYPERLIQUID_INFO,
        "interval": "1m",
        "requested_lookback_minutes": lookback,
        "window_start_utc": datetime.fromtimestamp(start_ms / 1000, timezone.utc).isoformat(),
        "window_end_utc": datetime.fromtimestamp(end_ms / 1000, timezone.utc).isoformat(),
        "markets_requested": len(symbols),
        "total_rows": sum(x["rows"] for x in results),
        "results": results,
    }
    (ROOT / "snapshot.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("generated_at_utc", "markets_requested", "total_rows")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
