from __future__ import annotations

from pa_agent.data.base import IndicatorBundle, KlineBar, KlineFrame
from pa_agent.records.analysis_history import (
    compute_incremental_bar_delta,
    count_new_bars_since_record,
    list_successful_record_entries,
    list_successful_records,
)
from pa_agent.records.schema import AnalysisRecord, FollowupTurn, RecordMeta


def _record_with_latest(ts_open: float) -> AnalysisRecord:
    return AnalysisRecord(
        meta=RecordMeta(
            timestamp_local_iso="2026-01-01T00:00:00.000",
            timestamp_local_ms=1,
            symbol="XAUUSD",
            timeframe="1h",
            bar_count=3,
            ai_provider={},
        ),
        kline_data=[
            {
                "seq": 1,
                "ts_open": ts_open,
                "open": 1,
                "high": 1,
                "low": 1,
                "close": 1,
                "volume": 1,
                "closed": True,
            }
        ],
        htf_text="",
        stage1_messages=[],
        stage1_response=None,
        stage1_diagnosis={"cycle_position": "spike"},
        stage2_messages=[],
        stage2_response=None,
        stage2_decision={"decision": {"order_type": "不下单"}},
        strategy_files_used=[],
        experience_loaded=[],
        exception=None,
        usage_total={},
    )


def _frame(timestamps: list[float]) -> KlineFrame:
    bars = tuple(
        KlineBar(
            seq=i + 1,
            ts_open=ts,
            open=1,
            high=1,
            low=1,
            close=1,
            volume=1,
            closed=True,
        )
        for i, ts in enumerate(timestamps)
    )
    return KlineFrame(
        symbol="XAUUSD",
        timeframe="1h",
        bars=bars,
        indicators=IndicatorBundle(
            ema20=tuple(1.0 for _ in bars),
            atr14=tuple(1.0 for _ in bars),
        ),
        snapshot_ts_local_ms=1,
    )


def test_count_new_bars_since_record_uses_previous_latest_index():
    previous = _record_with_latest(1000.0)
    frame = _frame([3000.0, 2000.0, 1000.0, 0.0])

    assert count_new_bars_since_record(frame, previous) == 2


def test_count_new_bars_since_record_returns_none_without_overlap():
    previous = _record_with_latest(1000.0)
    frame = _frame([4000.0, 3000.0, 2000.0])

    assert count_new_bars_since_record(frame, previous) is None


def test_count_new_bars_since_record_normalizes_millisecond_timestamps():
    previous = _record_with_latest(1_700_000_000_000.0)
    frame = _frame([1_700_003_600.0, 1_700_000_000.0])

    assert count_new_bars_since_record(frame, previous) == 1


def test_compute_incremental_delta_only_counts_ts_after_anchor():
    """Anchor bar still in window must not be counted as a new bar."""
    previous = _record_with_latest(2000.0)
    frame = _frame([3000.0, 2000.0, 1000.0])

    delta = compute_incremental_bar_delta(frame, previous)
    assert delta is not None
    assert delta.new_count == 1
    assert delta.new_bar_ts_opens == (3000.0,)


def test_compute_incremental_delta_two_new_bars():
    previous = _record_with_latest(1000.0)
    frame = _frame([3000.0, 2000.0, 1000.0])

    delta = compute_incremental_bar_delta(frame, previous)
    assert delta is not None
    assert delta.new_count == 2
    assert delta.new_bar_ts_opens == (3000.0, 2000.0)


def test_list_successful_records_is_scoped_by_symbol_and_timeframe(tmp_path):
    latest = _record_with_latest(3000.0)
    older = _record_with_latest(2000.0).model_copy(
        update={
            "meta": _record_with_latest(2000.0).meta.model_copy(update={"timestamp_local_ms": 2})
        }
    )
    other_symbol = _record_with_latest(1000.0).model_copy(
        update={"meta": _record_with_latest(1000.0).meta.model_copy(update={"symbol": "EURUSD"})}
    )
    paths = [
        ("latest.json", latest, 30),
        ("older.json", older, 20),
        ("other.json", other_symbol, 10),
    ]
    for name, record, mtime in paths:
        path = tmp_path / name
        path.write_text(record.model_dump_json(), encoding="utf-8")
        path.touch()
        import os

        os.utime(path, (mtime, mtime))

    records = list_successful_records(symbol="XAUUSD", timeframe="1h", directory=tmp_path)

    assert [record.kline_data[0]["ts_open"] for record in records] == [3000.0, 2000.0]


def test_list_successful_records_skips_failed_and_honours_limit(tmp_path):
    for index in range(3):
        record = _record_with_latest(float(index))
        path = tmp_path / f"{index}.json"
        path.write_text(record.model_dump_json(), encoding="utf-8")
        import os

        os.utime(path, (index + 1, index + 1))
    failed = _record_with_latest(99.0).model_copy(update={"exception": {"type": "test"}})
    failed_path = tmp_path / "failed.json"
    failed_path.write_text(failed.model_dump_json(), encoding="utf-8")
    import os

    os.utime(failed_path, (100, 100))

    records = list_successful_records(symbol="XAUUSD", directory=tmp_path, limit=2)

    assert [record.kline_data[0]["ts_open"] for record in records] == [2.0, 1.0]


def test_list_successful_record_entries_include_path_and_followup_count(tmp_path):
    record = _record_with_latest(1000.0)
    record_path = tmp_path / "entry.json"
    record_path.write_text(record.model_dump_json(), encoding="utf-8")
    followup = FollowupTurn(
        turn=1,
        ts_ms=1,
        user="Q",
        ai_content="A",
        ai_reasoning=None,
        usage={},
        cancelled=False,
    )
    (tmp_path / "entry.followups.jsonl").write_text(
        followup.model_dump_json() + "\n",
        encoding="utf-8",
    )

    entries = list_successful_record_entries(symbol="XAUUSD", directory=tmp_path)

    assert len(entries) == 1
    assert entries[0].path == record_path
    assert entries[0].record.meta.symbol == "XAUUSD"
    assert entries[0].followup_count == 1
