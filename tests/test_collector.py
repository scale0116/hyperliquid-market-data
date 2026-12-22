from pathlib import Path
import importlib.util

import pandas as pd
import pytest

from marketdata import collector


MERGER_PATH = Path(__file__).parents[1] / "scripts" / "merge_hyperliquid_history.py"
MERGER_SPEC = importlib.util.spec_from_file_location("merge_hyperliquid_history", MERGER_PATH)
MERGER = importlib.util.module_from_spec(MERGER_SPEC)
MERGER_SPEC.loader.exec_module(MERGER)


def test_discovery_uses_only_active_shared_symbols(monkeypatch):
    def request(method, url, **kwargs):
        if method == "GET":
            return {"symbols": [
                {"baseAsset": "AAPL", "quoteAsset": "USDT", "contractType": "TRADIFI_PERPETUAL", "status": "TRADING"},
                {"baseAsset": "BNONLY", "quoteAsset": "USDT", "contractType": "TRADIFI_PERPETUAL", "status": "TRADING"},
            ]}
        return [{"universe": [{"name": "xyz:AAPL"}, {"name": "xyz:HLONLY"}, {"name": "xyz:OLD", "isDelisted": True}]}]

    monkeypatch.setattr(collector, "request_json", request)
    assert collector.discover_symbols() == ["AAPL"]


def test_candle_rows_normalizes_hyperliquid(monkeypatch):
    monkeypatch.setattr(collector, "request_json", lambda *args, **kwargs: [
        {"t": 60_000, "o": "1", "h": "2", "l": "0.5", "c": "1.5", "v": "12"}
    ])
    rows = collector.candle_rows("hyperliquid", "AAPL", 60_000, 60_000)
    assert rows[0]["venue"] == "hyperliquid"
    assert rows[0]["close"] == 1.5
    assert rows[0]["volume"] == 12.0
    assert rows[0]["minute_utc"].endswith("+00:00")


def test_collect_saves_only_requested_venue_and_merges_without_duplicates(tmp_path, monkeypatch):
    calls = []

    def candles(venue, symbol, start, end):
        calls.append(venue)
        return [{"venue": venue, "symbol": symbol, "minute_utc": "2026-12-22T00:00:00+00:00",
                 "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 3, "source": "test"}]

    monkeypatch.setattr(collector, "candle_rows", candles)
    collector.collect(tmp_path, symbols=["aapl"], lookback_minutes=2, venues=("hyperliquid",))
    collector.collect(tmp_path, symbols=["AAPL"], lookback_minutes=2, venues=("hyperliquid",))
    saved = pd.read_parquet(tmp_path / "hyperliquid" / "AAPL_1m.parquet")
    assert calls == ["hyperliquid", "hyperliquid"]
    assert len(saved) == 1
    assert not (tmp_path / "binance").exists()
    assert (tmp_path / "latest_report.json").exists()


def test_invalid_lookback_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="lookback_minutes"):
        collector.collect(tmp_path, symbols=["AAPL"], lookback_minutes=5001)


def test_quality_report_exposes_missing_minutes_without_filling_them():
    frame = pd.DataFrame({"minute_utc": ["2026-01-01T00:00:00+00:00", "2026-01-01T00:02:00+00:00"]})
    report = collector.quality_report(frame, 1767225600000, 1767225720000)
    assert report["requested_minutes"] == 3
    assert report["returned_rows"] == 2
    assert report["missing_minutes"] == 1
    assert not report["complete_requested_window"]


def test_history_merge_deduplicates_and_splits_months(tmp_path):
    incoming = tmp_path / "incoming"
    history = tmp_path / "history"
    (incoming / "hyperliquid").mkdir(parents=True)
    old = pd.DataFrame([{
        "venue": "hyperliquid", "symbol": "AAPL", "minute_ms": 1798761540000,
        "open": 1, "high": 2, "low": 0.5, "close": 1.5, "volume": 3, "source": "old",
    }])
    old_path = history / "symbol=AAPL" / "year=2026" / "month=12" / "candles.parquet"
    old_path.parent.mkdir(parents=True)
    old.to_parquet(old_path, index=False)
    new = pd.DataFrame([
        {"venue": "hyperliquid", "symbol": "AAPL", "minute_utc": "2026-12-31T23:59:00Z", "open": 9, "high": 9, "low": 9, "close": 9, "volume": 9, "source": "new"},
        {"venue": "hyperliquid", "symbol": "AAPL", "minute_utc": "2027-01-01T00:00:00Z", "open": 2, "high": 3, "low": 1, "close": 2.5, "volume": 4, "source": "new"},
    ])
    new.to_parquet(incoming / "hyperliquid" / "AAPL_1m.parquet", index=False)

    result = MERGER.merge(incoming, history)

    assert result["partitions_updated"] == 2
    assert result["total_rows"] == 2
    assert len(pd.read_parquet(history / "symbol=AAPL" / "year=2026" / "month=12" / "candles.parquet")) == 1
    assert len(pd.read_parquet(history / "symbol=AAPL" / "year=2027" / "month=01" / "candles.parquet")) == 1
