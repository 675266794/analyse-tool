# Market History Cache

Some market-data providers return only a limited recent K-line window. PA_Agent now keeps closed bars in a local SQLite cache and merges them with every new fetch, allowing historical context to grow over multiple sessions.

## How it works

1. PA_Agent still fetches the latest bars from the selected provider every time.
2. Closed bars are stored in `data/decision_memory/market_cache.sqlite`.
3. Bars are deduplicated by symbol, exchange, data source, timeframe, and open timestamp.
4. Cached history and the latest fetch are merged and sorted by timestamp.
5. The chart and both API/Manual AI analysis paths use the merged source.
6. Only the newest configured `analysis_bar_count` closed bars are sent to AI. Older cached bars remain local and provide indicator warm-up/history for later runs.

Runtime SQLite files are ignored by Git. The cache never contains API keys.

## Gaps and provider identity

The Decision Memory tab reports cached ranges, counts, and simple possible-gap estimates. Gaps do not block analysis. Weekends, exchange closures, and provider outages can all appear as possible gaps.

Histories from different exchanges or data sources remain separate so bars from incompatible feeds are not silently mixed.

## Backfill existing records

Existing analysis snapshots can seed the cache without changing or deleting their JSON files:

```powershell
python -m pa_agent.tools.rebuild_market_cache
```

Legacy records do not store their original market-data provider. By default the command uses the currently configured provider/exchange; use `--data-source` and `--exchange` when another identity is required.

