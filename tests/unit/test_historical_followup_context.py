from __future__ import annotations

import json
from unittest.mock import MagicMock

from pa_agent.orchestrator.free_chat import FreeChatSession
from pa_agent.records.followup_context import (
    context_from_record,
    followups_path_for_record_path,
    load_followup_turns,
    load_historical_followup_context,
)
from pa_agent.records.pending_writer import PendingWriter
from pa_agent.records.schema import AnalysisRecord, FollowupTurn, RecordMeta


def _record(*, stage2: dict | None = None) -> AnalysisRecord:
    return AnalysisRecord(
        meta=RecordMeta(
            timestamp_local_iso="2026-07-07T14:30:00.000",
            timestamp_local_ms=1_783_432_200_000,
            symbol="SPY",
            timeframe="30m",
            bar_count=2,
            ai_provider={"model": "manual", "data_source": "tradingview", "exchange": "NYSE"},
        ),
        kline_data=[
            {
                "seq": 1,
                "ts_open": 1_783_430_400,
                "open": 100.0,
                "high": 102.0,
                "low": 99.0,
                "close": 101.0,
                "volume": 1000,
                "closed": True,
            }
        ],
        htf_text="HTF",
        stage1_messages=[],
        stage1_response={"content": "stage1 raw"},
        stage1_diagnosis={"cycle_position": "normal_channel", "summary": "stage1 diagnosis"},
        stage2_messages=[],
        stage2_response={"content": "stage2 raw"},
        stage2_decision=stage2 if stage2 is not None else {"decision": {"order_type": "不下单"}},
        strategy_files_used=["strategy.txt"],
        experience_loaded=[{"filename": "case.json"}],
        exception=None,
        usage_total={},
    )


def _turn(turn: int, user: str, answer: str) -> FollowupTurn:
    return FollowupTurn(
        turn=turn,
        ts_ms=turn,
        user=user,
        ai_content=answer,
        ai_reasoning=None,
        usage={},
        cancelled=False,
    )


def test_derives_followups_path_from_record_path(tmp_path) -> None:
    record_path = tmp_path / "2026-07-07_14-30_SPY_30m.json"

    assert followups_path_for_record_path(record_path) == (
        tmp_path / "2026-07-07_14-30_SPY_30m.followups.jsonl"
    )


def test_load_historical_analysis_record_as_followup_context(tmp_path) -> None:
    record_path = tmp_path / "2026-07-07_14-30_SPY_30m.json"
    record_path.write_text(_record().model_dump_json(), encoding="utf-8")

    context = load_historical_followup_context(record_path)

    assert context.source == "historical"
    assert context.record_path == record_path
    assert context.followups_path == followups_path_for_record_path(record_path)
    assert context.symbol == "SPY"
    assert context.timeframe == "30m"
    assert "历史记录" in context.context_label


def test_existing_followups_are_loaded_and_invalid_lines_are_skipped(tmp_path) -> None:
    sidecar = tmp_path / "record.followups.jsonl"
    sidecar.write_text(
        "\n".join(
            [
                _turn(1, "Why no long?", "Because risk is high.").model_dump_json(),
                "{not json",
                json.dumps({"role": "user", "content": "legacy incompatible"}),
                _turn(2, "Still valid?", "Yes.").model_dump_json(),
            ]
        ),
        encoding="utf-8",
    )

    turns = load_followup_turns(sidecar)

    assert [turn.turn for turn in turns] == [1, 2]
    assert turns[0].user == "Why no long?"
    assert turns[1].ai_content == "Yes."


def test_historical_manual_followup_appends_to_selected_sidecar(tmp_path) -> None:
    record_path = tmp_path / "2026-07-07_14-30_SPY_30m.json"
    record = _record()
    record_path.write_text(record.model_dump_json(), encoding="utf-8")
    followups_path = followups_path_for_record_path(record_path)
    followups_path.write_text(
        _turn(1, "Old Q?", "Old A.").model_dump_json() + "\n", encoding="utf-8"
    )
    context = load_historical_followup_context(record_path)
    writer = PendingWriter(tmp_path)
    client = MagicMock()
    session = FreeChatSession(
        base_record=context.record,
        client=client,
        assembler=MagicMock(),
        pending_writer=writer,
        ledger=MagicMock(),
        record_path=context.record_path,
        followups_path=context.followups_path,
        initial_followups=context.followup_history,
        context_source=context.source,
    )

    pending = session.build_manual_followup_prompt("为什么这次不建议做多？")
    turn = session.import_manual_followup_answer("因为阶段二决策仍然是不下单。")

    client.stream_chat.assert_not_called()
    assert turn.turn == 2
    assert "SPY" in pending.prompt_markdown
    assert "30m" in pending.prompt_markdown
    assert "2026-07-07T14:30:00.000" in pending.prompt_markdown
    assert "stage1 diagnosis" in pending.prompt_markdown
    assert "不下单" in pending.prompt_markdown
    assert "为什么这次不建议做多？" in pending.prompt_markdown
    turns = load_followup_turns(followups_path)
    assert [(item.turn, item.user, item.ai_content) for item in turns] == [
        (1, "Old Q?", "Old A."),
        (2, "为什么这次不建议做多？", "因为阶段二决策仍然是不下单。"),
    ]


def test_context_survives_external_symbol_changes() -> None:
    context = context_from_record(_record(), source="historical")
    current_symbol_selector = "NVDA"

    assert current_symbol_selector == "NVDA"
    assert context.symbol == "SPY"
    assert "SPY / 30m" in context.context_label


def test_missing_optional_stage2_fields_do_not_crash_context_loading() -> None:
    context = context_from_record(_record(stage2={}), source="historical")

    assert context.symbol == "SPY"
    assert context.warnings
