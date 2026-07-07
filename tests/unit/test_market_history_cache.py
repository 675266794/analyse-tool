from __future__ import annotations

from types import SimpleNamespace

from pa_agent.data.base import KlineBar
from pa_agent.data.market_history_cache import (
    MarketHistoryCache,
    detect_possible_gaps,
    merge_fetched_bars_newest_first,
)
from pa_agent.data.snapshot import build_analysis_frame

BASE_TS = 1_700_000_000_000


def _bar(ts: int, close: float | None = None, *, closed: bool = True, volume=10.0):
    price = float(close if close is not None else ts // 60_000)
    return KlineBar(
        seq=1,
        ts_open=float(ts),
        open=price - 0.5,
        high=price + 1,
        low=price - 1,
        close=price,
        volume=volume,
        closed=closed,
    )


def _cache(tmp_path) -> MarketHistoryCache:
    return MarketHistoryCache(tmp_path / "market_cache.sqlite")


def test_insert_and_reinsert_overlap_without_duplicates(tmp_path) -> None:
    cache = _cache(tmp_path)
    bars = [_bar(BASE_TS), _bar(BASE_TS + 60_000), _bar(BASE_TS + 60_000)]
    assert cache.upsert_bars("spy", "NYSE", "tradingview", "1m", bars) == 2
    assert cache.upsert_bars("SPY", "NYSE", "tradingview", "1m", bars) == 0
    assert len(cache.load_bars("SPY", "NYSE", "tradingview", "1m")) == 2


def test_possible_gaps_are_reported_without_blocking_merge(tmp_path) -> None:
    cache = _cache(tmp_path)
    bars = [_bar(BASE_TS), _bar(BASE_TS + 60_000), _bar(BASE_TS + 600_000)]
    merged = cache.merge_cached_with_fetched("SPY", "", "mt5", "1m", bars)
    assert detect_possible_gaps(merged, "1m") == [(BASE_TS + 60_000, BASE_TS + 600_000)]


def test_merge_overlap_is_sorted_and_latest_value_wins(tmp_path) -> None:
    cache = _cache(tmp_path)
    cache.upsert_bars("SPY", "", "mt5", "1m", [_bar(BASE_TS), _bar(BASE_TS + 60_000)])
    merged = cache.merge_cached_with_fetched(
        "SPY", "", "mt5", "1m", [_bar(BASE_TS + 60_000, 99), _bar(BASE_TS + 120_000)]
    )
    assert [bar.ts_open for bar in merged] == [BASE_TS, BASE_TS + 60_000, BASE_TS + 120_000]
    assert merged[1].close == 99


def test_analysis_frame_uses_cache_extended_history(tmp_path) -> None:
    cache = _cache(tmp_path)
    cache.upsert_bars(
        "SPY", "", "mt5", "1m", [_bar(BASE_TS + offset) for offset in (0, 60_000, 120_000)]
    )
    merged = merge_fetched_bars_newest_first(
        cache,
        symbol="SPY",
        exchange="",
        data_source="mt5",
        timeframe="1m",
        fetched_bars=[_bar(BASE_TS + offset) for offset in (240_000, 180_000, 120_000)],
        has_forming_head=False,
    )
    frame = build_analysis_frame(merged, 5, "SPY", "1m", now_ms=BASE_TS + 300_000)
    assert frame is not None
    assert [bar.ts_open for bar in frame.bars] == [
        BASE_TS + 240_000,
        BASE_TS + 180_000,
        BASE_TS + 120_000,
        BASE_TS + 60_000,
        BASE_TS,
    ]


def test_star_and_unstar_preserve_cached_bars(tmp_path) -> None:
    cache = _cache(tmp_path)
    cache.set_favorite("SPY", True)
    cache.upsert_bars("SPY", "", "mt5", "1m", [_bar(BASE_TS)])
    assert cache.is_favorite("SPY")
    cache.set_favorite("SPY", False)
    assert not cache.is_favorite("SPY")
    assert len(cache.load_bars("SPY", "", "mt5", "1m")) == 1


def test_backfill_existing_record_kline_data(tmp_path) -> None:
    cache = _cache(tmp_path)
    record = SimpleNamespace(
        meta=SimpleNamespace(symbol="NVDA", timeframe="5m"),
        kline_data=[_bar(BASE_TS).__dict__, _bar(BASE_TS + 300_000).__dict__],
    )
    assert cache.backfill_records([record], data_source="tradingview") == 2
    assert len(cache.load_bars("NVDA", "", "tradingview", "5m")) == 2


def test_missing_optional_volume_does_not_crash(tmp_path) -> None:
    cache = _cache(tmp_path)
    raw = {"ts_open": BASE_TS, "open": 1, "high": 2, "low": 0.5, "close": 1.5}
    cache.upsert_bars("GOOG", "", "record", "1m", [raw])
    assert cache.load_bars("GOOG", "", "record", "1m")[0].volume == 0.0


def test_manual_and_api_paths_share_same_merge_source(tmp_path) -> None:
    cache = _cache(tmp_path)
    cache.upsert_bars("SPY", "", "mt5", "1m", [_bar(BASE_TS)])
    kwargs = dict(
        cache=cache,
        symbol="SPY",
        exchange="",
        data_source="mt5",
        timeframe="1m",
        fetched_bars=[_bar(BASE_TS + 60_000)],
        has_forming_head=False,
    )
    api_bars = merge_fetched_bars_newest_first(**kwargs)
    manual_bars = merge_fetched_bars_newest_first(**kwargs)
    assert api_bars == manual_bars
    assert [bar.ts_open for bar in manual_bars] == [BASE_TS + 60_000, BASE_TS]


def test_forming_bar_is_displayed_but_not_persisted(tmp_path) -> None:
    cache = _cache(tmp_path)
    fetched = [
        _bar(BASE_TS + 120_000, closed=False),
        _bar(BASE_TS + 60_000),
        _bar(BASE_TS),
    ]
    merged = merge_fetched_bars_newest_first(
        cache,
        symbol="SPY",
        exchange="",
        data_source="mt5",
        timeframe="1m",
        fetched_bars=fetched,
        has_forming_head=True,
    )
    assert merged[0].seq == 0
    assert merged[0].closed is False
    assert [bar.ts_open for bar in cache.load_bars("SPY", "", "mt5", "1m")] == [
        BASE_TS,
        BASE_TS + 60_000,
    ]
