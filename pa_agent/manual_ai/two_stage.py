"""Manual AI helpers for the two-stage clipboard workflow."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ManualTwoStageSession:
    """State for a pending manual two-stage analysis."""

    frame: Any
    record: Any
    previous_record: Any | None = None
    incremental_new_bar_count: int | None = None
    stage1_messages: list[dict[str, Any]] = field(default_factory=list)
    stage1_prompt_markdown: str = ""
    stage1_clipboard_text: str | None = None
    stage1_json: dict[str, Any] | None = None
    strategy_files: list[str] = field(default_factory=list)
    experience_entries: list[Any] = field(default_factory=list)
    stage2_messages: list[dict[str, Any]] = field(default_factory=list)
    stage2_prompt_markdown: str = ""
    stage2_clipboard_text: str | None = None
    stage2_json: dict[str, Any] | None = None
    step: str = "idle"
    last_prompt: str = ""
    last_error: str = ""


def manual_usage() -> dict[str, Any]:
    return {
        "prompt_tokens": 0,
        "cached_prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "manual": True,
    }


def build_manual_response(raw_text: str, parsed_json: dict[str, Any]) -> dict[str, Any]:
    return {
        "manual_mode": True,
        "content": raw_text,
        "parsed_json": parsed_json,
        "reasoning_content": None,
        "usage": manual_usage(),
    }


def _role_label(role: object) -> str:
    text = str(role or "message").strip().upper()
    if text == "SYSTEM":
        return "SYSTEM"
    if text == "USER":
        return "USER"
    if text == "ASSISTANT":
        return "ASSISTANT"
    return text or "MESSAGE"


def _message_content(message: dict[str, Any]) -> str:
    content = message.get("content", "")
    return "" if content is None else str(content)


def _stage2_contract() -> str:
    return """---

# FINAL OUTPUT CONTRACT FOR PA_AGENT STAGE 2

You must return exactly one raw JSON object.

The top-level JSON object MUST include these required fields:

- `decision`
- `decision_trace`
- `terminal`

Do not return Stage 1 schema.
Do not return only `diagnosis_summary`.
Do not return only `bar_analysis`.
Do not return explanation text.
Do not wrap JSON in Markdown.
Do not use a code fence.

The response must start with `{` and end with `}`.

Minimum required top-level structure:

{
  "decision": {
    "order_direction": null,
    "order_type": "不下单",
    "entry_price": null,
    "stop_loss_price": null,
    "take_profit_price": null,
    "reasoning": "",
    "trade_confidence": 0,
    "estimated_win_rate": 0
  },
  "decision_trace": [],
  "terminal": {
    "outcome": "reject",
    "reason": ""
  }
}
"""


def format_messages_for_manual_ai(stage: str, messages: list[dict[str, Any]]) -> str:
    """Flatten API messages into Markdown suitable for manual ChatGPT use."""
    stage_norm = stage.lower().strip()
    title = "Stage 1" if stage_norm == "stage1" else "Stage 2"

    if len(messages) == 2 and messages[0].get("role") == "system" and messages[1].get("role") == "user":
        user_desc = (
            "the actual market data and task"
            if stage_norm == "stage1"
            else "the actual market data, Stage 1 diagnosis, selected strategy files, and trading decision task"
        )
        lines = [
            f"# PA Agent Manual AI Prompt - {title}",
            "",
            "## How to follow this prompt",
            "",
            "You are receiving a flattened version of PA_Agent's API messages.",
            "",
            'Treat the section called "SYSTEM / DEVELOPER INSTRUCTIONS" as the highest priority instructions.',
            "",
            f'Treat the section called "USER INPUT" as {user_desc}.',
            "",
            "You must follow the output schema exactly.",
            "",
            "Do not output Markdown.",
            "Do not wrap the JSON in a code block.",
            "Only output raw JSON.",
            "",
            "---",
            "",
            "## SYSTEM / DEVELOPER INSTRUCTIONS",
            "",
            _message_content(messages[0]),
            "",
            "---",
            "",
            "## USER INPUT",
            "",
            _message_content(messages[1]),
            "",
            "---",
            "",
            "## OUTPUT REQUIREMENT",
            "",
            "Return only valid raw JSON.",
            "No explanation outside JSON.",
            "No Markdown code fence.",
        ]
    else:
        lines = [
            f"# PA Agent Manual AI Prompt - {title}",
            "",
            "## How to follow this prompt",
            "",
            "You are receiving a flattened version of PA_Agent's API messages.",
            "",
            "Treat SYSTEM / DEVELOPER messages as the highest priority instructions.",
            "",
            "Treat USER messages as market data and task input.",
            "",
            "Return only valid raw JSON.",
            "",
            "---",
        ]
        for idx, message in enumerate(messages, start=1):
            lines.extend(
                [
                    "",
                    f"## MESSAGE {idx} - {_role_label(message.get('role'))}",
                    "",
                    _message_content(message),
                    "",
                    "---",
                ]
            )
        lines.extend(
            [
                "",
                "## OUTPUT REQUIREMENT",
                "",
                "Return only valid raw JSON.",
                "No explanation outside JSON.",
                "No Markdown code fence.",
            ]
        )

    text = "\n".join(lines).rstrip() + "\n"
    if stage_norm == "stage2":
        text += "\n" + _stage2_contract()
    return text
