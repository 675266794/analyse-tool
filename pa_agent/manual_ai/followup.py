"""Manual AI clipboard workflow helpers for post-analysis follow-up chat."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

MANUAL_FOLLOWUP_PROMPT_TITLE = "PA Agent Manual Follow-up Prompt"


@dataclass
class ManualFollowupSession:
    """State for one pending manual follow-up turn."""

    turn: int
    question: str
    prompt_markdown: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    answer: str | None = None


def _role_label(role: object) -> str:
    text = str(role or "message").strip().upper()
    if text == "SYSTEM":
        return "SYSTEM / DEVELOPER"
    if text == "ASSISTANT":
        return "ASSISTANT"
    if text == "USER":
        return "USER"
    return text or "MESSAGE"


def _message_content(message: dict[str, Any]) -> str:
    content = message.get("content", "")
    if content is None:
        return ""
    return str(content)


def format_followup_messages_for_manual_ai(messages: list[dict[str, Any]]) -> str:
    """Flatten API-style follow-up messages into paste-ready Markdown.

    Follow-up chat is not a Stage 1 or Stage 2 schema task, so the wrapper
    explicitly asks the manual model for a natural-language answer instead of
    JSON.
    """
    lines: list[str] = [
        f"# {MANUAL_FOLLOWUP_PROMPT_TITLE}",
        "",
        "## How to follow this prompt",
        "",
        "You are receiving a flattened version of PA_Agent's follow-up chat API messages.",
        "",
        "Treat SYSTEM / DEVELOPER messages as the highest priority instructions.",
        "",
        "Treat USER messages as the user's post-analysis follow-up question and market context.",
        "",
        "This is a follow-up/free-chat task, not a new Stage 1 or Stage 2 analysis.",
        "",
        "Do not return Stage 1 JSON.",
        "Do not return Stage 2 JSON.",
        "No JSON is required unless the user explicitly asks for JSON.",
        "",
        "Answer the user's latest question directly.",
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
            "Return a normal follow-up answer in natural language.",
            "Do not wrap the answer in a JSON schema.",
            "Do not output Stage 1 or Stage 2 JSON unless the user explicitly asked for JSON.",
            "Do not use a Markdown code fence unless it is necessary for a code snippet.",
            "",
        ]
    )
    return "\n".join(lines)


def import_followup_answer_text(text: str) -> str:
    """Accept a manual follow-up answer as plain text.

    Unlike Stage 1/Stage 2 imports, follow-up answers are not JSON-validated.
    """
    answer = (text or "").strip()
    if not answer:
        raise ValueError("Clipboard is empty; copy ChatGPT's follow-up answer first.")
    if MANUAL_FOLLOWUP_PROMPT_TITLE in answer:
        raise ValueError("Clipboard still contains the manual follow-up prompt, not the answer.")
    return answer
