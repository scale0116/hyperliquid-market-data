from pathlib import Path

import pandas as pd
import pytest

from marketdata import collector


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
        collector.collect(tmp_path, symbols=["AAPL"], lookback_minutes=1001)


def test_quality_report_exposes_missing_minutes_without_filling_them():
    frame = pd.DataFrame({"minute_utc": ["2026-01-01T00:00:00+00:00", "2026-01-01T00:02:00+00:00"]})
    report = collector.quality_report(frame, 1767225600000, 1767225720000)
    assert report["requested_minutes"] == 3
    assert report["returned_rows"] == 2
    assert report["missing_minutes"] == 1
    assert not report["complete_requested_window"]
