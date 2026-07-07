"""Follow-up context helpers for saved analysis records."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pa_agent.records.schema import AnalysisRecord, FollowupTurn

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FollowupContext:
    """A reusable follow-up context bound to one analysis record."""

    source: str
    record_path: Path | None
    followups_path: Path | None
    symbol: str
    exchange: str | None
    data_source: str | None
    timeframe: str
    analysis_time: str
    record: AnalysisRecord
    followup_history: list[FollowupTurn] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def record_id(self) -> str:
        if self.record_path is not None:
            return self.record_path.stem
        return derive_record_id(self.record)

    @property
    def context_label(self) -> str:
        suffix = "历史记录" if self.source == "historical" else "实时分析"
        if self.analysis_time:
            return f"当前上下文：{self.symbol} / {self.timeframe} / {self.analysis_time} / {suffix}"
        return f"当前上下文：{self.symbol} / {self.timeframe} / {suffix}"

    @property
    def save_target_label(self) -> str:
        if self.analysis_time:
            return f"追问保存目标：{self.symbol} / {self.timeframe} / {self.analysis_time}"
        return f"追问保存目标：{self.symbol} / {self.timeframe}"


@dataclass(frozen=True)
class AnalysisRecordEntry:
    """Saved record plus file-side metadata for list/detail UIs."""

    path: Path
    record: AnalysisRecord
    followup_count: int = 0


def derive_record_id(record: AnalysisRecord) -> str:
    """Derive the pending-record basename used by legacy follow-up storage."""
    from datetime import datetime, timezone

    ms = record.meta.timestamp_local_ms
    dt = datetime.fromtimestamp(ms / 1000, tz=timezone.utc).astimezone()
    return f"{dt.strftime('%Y-%m-%d_%H-%m-%S')}_{record.meta.symbol}_{record.meta.timeframe}"


def followups_path_for_record_path(record_path: str | Path) -> Path:
    """Return the ``.followups.jsonl`` sidecar path next to a record JSON file."""
    path = Path(record_path)
    return path.with_name(f"{path.stem}.followups.jsonl")


def load_followup_turns(path: str | Path | None) -> list[FollowupTurn]:
    """Load existing follow-up turns, skipping invalid legacy/corrupt lines."""
    if path is None:
        return []
    followups_path = Path(path)
    if not followups_path.is_file():
        return []

    turns: list[FollowupTurn] = []
    for line_no, line in enumerate(
        followups_path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        text = line.strip()
        if not text:
            continue
        try:
            raw = json.loads(text)
            turns.append(FollowupTurn.model_validate(raw))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skip invalid followup line %s:%d: %s", followups_path, line_no, exc)
    return turns


def followup_count_for_record_path(record_path: str | Path) -> int:
    """Count valid follow-up turns for one analysis record."""
    return len(load_followup_turns(followups_path_for_record_path(record_path)))


def load_analysis_record_from_path(record_path: str | Path) -> AnalysisRecord:
    """Load and validate one analysis record JSON file."""
    path = Path(record_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    return AnalysisRecord.model_validate(raw)


def load_historical_followup_context(record_path: str | Path) -> FollowupContext:
    """Load a saved record and its sidecar follow-up history as current context."""
    path = Path(record_path)
    record = load_analysis_record_from_path(path)
    followups_path = followups_path_for_record_path(path)
    followups = load_followup_turns(followups_path)
    return context_from_record(
        record,
        source="historical",
        record_path=path,
        followups_path=followups_path,
        followup_history=followups,
    )


def context_from_record(
    record: AnalysisRecord,
    *,
    source: str,
    record_path: str | Path | None = None,
    followups_path: str | Path | None = None,
    followup_history: list[FollowupTurn] | None = None,
) -> FollowupContext:
    """Build a follow-up context from an in-memory or historical record."""
    meta = getattr(record, "meta", None)
    provider = getattr(meta, "ai_provider", {}) if meta is not None else {}
    warnings: list[str] = []
    if not getattr(record, "stage2_decision", None):
        warnings.append("这条历史记录缺少阶段二决策字段，但仍可基于已保存内容追问。")

    return FollowupContext(
        source=source,
        record_path=Path(record_path) if record_path is not None else None,
        followups_path=Path(followups_path) if followups_path is not None else None,
        symbol=getattr(meta, "symbol", "") if meta is not None else "",
        exchange=(provider or {}).get("exchange") if isinstance(provider, dict) else None,
        data_source=(provider or {}).get("data_source") if isinstance(provider, dict) else None,
        timeframe=getattr(meta, "timeframe", "") if meta is not None else "",
        analysis_time=getattr(meta, "timestamp_local_iso", "") if meta is not None else "",
        record=record,
        followup_history=list(followup_history or []),
        warnings=warnings,
    )


def followup_turns_to_chat_history(turns: list[FollowupTurn]) -> list[dict[str, Any]]:
    """Convert persisted turns to API/UI chat history messages."""
    history: list[dict[str, Any]] = []
    for turn in sorted(turns, key=lambda item: (item.turn, item.ts_ms)):
        if turn.cancelled:
            continue
        history.append({"role": "user", "content": turn.user})
        history.append(
            {
                "role": "assistant",
                "content": turn.ai_content,
                "reasoning_content": turn.ai_reasoning,
            }
        )
    return history
