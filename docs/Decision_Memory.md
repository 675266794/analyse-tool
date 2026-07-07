# Decision Memory and Favorites

The `决策记忆` tab combines favorite symbols, local K-line cache information, and prior decisions.

- Click `☆ 收藏` to star the current symbol.
- Click a favorite entry to switch back to that symbol.
- Each symbol shows cached counts and date ranges by timeframe, plus possible gaps.
- Saved decisions remain selectable newest-first; activating one restores its decision and decision tree.
- Unstarring a symbol only hides it from Favorites. It does not delete cached bars, analysis JSON, or follow-up history.

PA_Agent currently caches all successfully fetched symbols. Favorites are the convenient index for important symbols, not a prerequisite for preserving history. This protects a fetch from being lost if the user forgets to star the symbol first.

See [Market History Cache](Market_History_Cache.md) for storage, merge, and backfill details.

