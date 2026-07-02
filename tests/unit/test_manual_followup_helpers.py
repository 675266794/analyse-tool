from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from pa_agent.manual_ai.followup import (
    MANUAL_FOLLOWUP_PROMPT_TITLE,
    ManualFollowupSession,
    format_followup_messages_for_manual_ai,
    import_followup_answer_text,
)
from pa_agent.manual_ai.two_stage import format_messages_for_manual_ai
from pa_agent.orchestrator.free_chat import FreeChatSession
from pa_agent.records.schema import AnalysisRecord, RecordMeta


def _base_record() -> AnalysisRecord:
    meta = RecordMeta(
        timestamp_local_iso="2026-05-18T14:00:13.000",
        timestamp_local_ms=1_747_569_613_000,
        symbol="XAUUSD",
        timeframe="1h",
        bar_count=2,
        ai_provider={"model": "deepseek-v4-pro"},
    )
    return AnalysisRecord(
        meta=meta,
        kline_data=[],
        htf_text="",
        stage1_messages=[],
        stage1_response=None,
        stage1_diagnosis={"summary": "trend"},
        stage2_messages=[],
        stage2_response=None,
        stage2_decision={"decision": {"order_type": "不下单"}},
        strategy_files_used=[],
        experience_loaded=[],
        exception=None,
        usage_total={},
    )


def _session(client: MagicMock | None = None) -> FreeChatSession:
    return FreeChatSession(
        base_record=_base_record(),
        client=client or MagicMock(),
        assembler=MagicMock(),
        pending_writer=MagicMock(),
        ledger=MagicMock(),
    )


def test_followup_formatter_includes_question_and_no_json_instruction() -> None:
    prompt = format_followup_messages_for_manual_ai(
        [
            {"role": "system", "content": "follow-up system"},
            {"role": "user", "content": "Should I move my stop loss?"},
        ]
    )

    assert MANUAL_FOLLOWUP_PROMPT_TITLE in prompt
    assert "Should I move my stop loss?" in prompt
    assert "No JSON is required" in prompt
    assert "Do not return Stage 1 JSON" in prompt
    assert "Do not return Stage 2 JSON" in prompt


def test_followup_formatter_preserves_flattened_message_order() -> None:
    prompt = format_followup_messages_for_manual_ai(
        [
            {"role": "system", "content": "first"},
            {"role": "user", "content": "second"},
            {"role": "assistant", "content": "third"},
            {"role": "user", "content": "fourth"},
        ]
    )

    assert prompt.index("MESSAGE 1 - SYSTEM") < prompt.index("MESSAGE 2 - USER")
    assert prompt.index("MESSAGE 2 - USER") < prompt.index("MESSAGE 3 - ASSISTANT")
    assert prompt.index("MESSAGE 3 - ASSISTANT") < prompt.index("MESSAGE 4 - USER")
    assert prompt.index("first") < prompt.index("second") < prompt.index("third") < prompt.index("fourth")


def test_followup_import_treats_answer_as_plain_text_not_json() -> None:
    answer = '{"decision": {"order_type": "不下单"}}'

    assert import_followup_answer_text(answer) == answer


def test_followup_import_rejects_empty_and_prompt_clipboard() -> None:
    with pytest.raises(ValueError, match="empty"):
        import_followup_answer_text("   ")
    with pytest.raises(ValueError, match="prompt"):
        import_followup_answer_text(f"# {MANUAL_FOLLOWUP_PROMPT_TITLE}\n...")


def test_manual_followup_session_stores_question_prompt_and_answer() -> None:
    state = ManualFollowupSession(turn=1, question="Q?", prompt_markdown="P", messages=[])
    state.answer = "A"

    assert state.turn == 1
    assert state.question == "Q?"
    assert state.prompt_markdown == "P"
    assert state.answer == "A"


def test_free_chat_manual_followup_does_not_call_api_and_persists_turn() -> None:
    client = MagicMock()
    session = _session(client)

    pending = session.build_manual_followup_prompt("Can I keep holding?")
    assert "Can I keep holding?" in pending.prompt_markdown
    client.stream_chat.assert_not_called()

    turn = session.import_manual_followup_answer("You can keep holding only above support.")

    client.stream_chat.assert_not_called()
    assert turn.user == "Can I keep holding?"
    assert turn.ai_content == "You can keep holding only above support."
    assert turn.usage["manual"] is True
    session._pending_writer.append_followup.assert_called_once()


def test_stage2_manual_prompt_contains_final_output_contract() -> None:
    prompt = format_messages_for_manual_ai(
        "stage2",
        [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
    )

    assert "FINAL OUTPUT CONTRACT FOR PA_AGENT STAGE 2" in prompt
    assert "`decision`" in prompt
    assert "`decision_trace`" in prompt
    assert "`terminal`" in prompt


def test_stage1_manual_prompt_has_no_stage2_contract() -> None:
    prompt = format_messages_for_manual_ai(
        "stage1",
        [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
    )

    assert "FINAL OUTPUT CONTRACT FOR PA_AGENT STAGE 2" not in prompt
