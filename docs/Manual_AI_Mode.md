# Manual AI Mode for Follow-up Chat

Manual AI Mode lets PA_Agent handle post-analysis follow-up chat without calling an external AI API.

It exists for users who want to ask ChatGPT manually after a PA_Agent analysis has already completed. The app still builds the same follow-up context it would normally send to the API, but it copies that context to the clipboard as Markdown instead of calling `client.chat` or `client.stream_chat`.

## What It Does

1. Complete a normal PA_Agent analysis.
2. Enable `手动 AI 模式`.
3. Type a follow-up question in the live chat input.
4. Click send. PA_Agent copies a follow-up Markdown prompt to the clipboard.
5. Paste the prompt into ChatGPT.
6. Copy ChatGPT's answer.
7. Click `导入追问回答`.
8. PA_Agent imports the clipboard answer, displays it in the follow-up chat panel, and saves it to the existing `.followups.jsonl` sidecar record.

## Historical Record Follow-up

Manual AI Mode also works after opening a historical record from Decision Memory. Click `继续追问这次分析`, type a follow-up question, and PA_Agent builds the manual prompt from the selected historical record instead of the current live chart session.

The prompt includes the historical record's symbol, timeframe, analysis time, saved K-line data, Stage 1 diagnosis, Stage 2 decision, strategy files, experience entries, existing follow-up history, and the latest question. Paste it into ChatGPT, copy the natural-language answer, then click `导入追问回答`. The answer is appended to that record's `.followups.jsonl` file.

## Important Notes

- Manual follow-up mode does not call an external AI API for follow-up chat.
- Manual follow-up mode does not require an API key for the follow-up answer import.
- The imported answer is plain text or Markdown. It is not Stage 1 JSON and not Stage 2 JSON.
- Normal API follow-up chat remains available when Manual AI Mode is off.
- Normal two-stage analysis remains API-based.

## Prompt Format

PA_Agent flattens the follow-up API messages into Markdown. System/developer messages are clearly labeled as highest-priority instructions, and user messages contain the completed-analysis context, latest chart snapshot when available, chat history, and the latest follow-up question.

The prompt explicitly tells ChatGPT:

- answer the latest follow-up question directly;
- do not return Stage 1 JSON;
- do not return Stage 2 JSON;
- no JSON is required unless the user explicitly asks for JSON.

## Error Handling

If the clipboard is empty, copy ChatGPT's follow-up answer and try `导入追问回答` again.

If the clipboard still contains the manual prompt, copy ChatGPT's actual answer instead.

If the record write fails, PA_Agent shows the import error and keeps the session visible so the answer is not silently lost.

## Limitations

- API role separation is flattened into Markdown for manual use.
- Different ChatGPT models may answer differently from the configured API model.
- Very long analysis context or chart snapshots may exceed ChatGPT message limits.
- Manual mode is slower than API mode because the user must copy and paste.
- Manual mode depends on the user copying the correct prompt and answer.
