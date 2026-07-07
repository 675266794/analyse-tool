"""Backfill the market-history cache from existing analysis records."""

from __future__ import annotations

import argparse

from pa_agent.config.paths import MARKET_CACHE_DB_PATH, RECORDS_PENDING_DIR
from pa_agent.config.settings import load_settings
from pa_agent.data.market_history_cache import MarketHistoryCache
from pa_agent.records.analysis_history import list_record_paths, load_record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-source", help="Source identity for legacy records")
    parser.add_argument("--exchange", help="Exchange identity for legacy records")
    args = parser.parse_args()

    settings = load_settings()
    data_source = args.data_source or settings.general.last_data_source
    exchange = args.exchange
    if exchange is None:
        exchange = (
            settings.general.last_tradingview_exchange if data_source == "tradingview" else ""
        )

    records = [
        record for path in list_record_paths(RECORDS_PENDING_DIR) if (record := load_record(path))
    ]
    cache = MarketHistoryCache(MARKET_CACHE_DB_PATH)
    inserted = cache.backfill_records(
        records,
        exchange=exchange,
        data_source=data_source,
    )
    print(
        f"Scanned {len(records)} records; inserted {inserted} new bars into "
        f"{MARKET_CACHE_DB_PATH} (source={data_source}, exchange={exchange or 'none'})."
    )


if __name__ == "__main__":
    main()
