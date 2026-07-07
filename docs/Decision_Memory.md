# Decision Memory and Favorites

The `决策记忆` tab combines favorite symbols, local K-line cache information, and prior decisions.

- Click `☆ 收藏` to star the current symbol.
- Click a favorite entry to switch back to that symbol.
- Each symbol shows cached counts and date ranges by timeframe, plus possible gaps.
- Saved decisions remain selectable newest-first; activating one restores its decision and decision tree.
- Unstarring a symbol only hides it from Favorites. It does not delete cached bars, analysis JSON, or follow-up history.

PA_Agent currently caches all successfully fetched symbols. Favorites are the convenient index for important symbols, not a prerequisite for preserving history. This protects a fetch from being lost if the user forgets to star the symbol first.

See [Market History Cache](Market_History_Cache.md) for storage, merge, and backfill details.

## Historical Record Follow-up

Historical analysis records can be reused as follow-up chat contexts. Select a saved record in `决策记忆`, then click `继续追问这次分析`.

PA_Agent restores the saved K-line snapshot, Stage 1 diagnosis, Stage 2 decision, strategy files, experience entries, and existing `.followups.jsonl` history. You can keep asking questions about that old analysis without rerunning Stage 1 or Stage 2.

The follow-up panel shows the current context and the save target. Switching the symbol selector does not change a historical follow-up context; only a new completed analysis, opening another historical record, or clearing the context will replace it.

Records in the history list show `followups: N` so you can see which analyses already have follow-up conversations.
