"""Persistent local K-line history and favorite-symbol storage."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Any

from pa_agent.data.base import KlineBar, normalize_kline_bar
from pa_agent.data.datetime_ts import ts_open_to_ms


@dataclass(frozen=True)
class CacheStats:
    symbol: str
    exchange: str
    data_source: str
    timeframe: str
    bar_count: int
    first_ts_ms: int
    last_ts_ms: int
    possible_gap_count: int = 0

    @property
    def first_date(self) -> str:
        return datetime.fromtimestamp(self.first_ts_ms / 1000, tz=UTC).date().isoformat()

    @property
    def last_date(self) -> str:
        return datetime.fromtimestamp(self.last_ts_ms / 1000, tz=UTC).date().isoformat()


_TIMEFRAME_MS = {
    "1m": 60_000,
    "5m": 5 * 60_000,
    "15m": 15 * 60_000,
    "30m": 30 * 60_000,
    "1h": 60 * 60_000,
    "4h": 4 * 60 * 60_000,
    "1d": 24 * 60 * 60_000,
}


def _symbol(value: str) -> str:
    return (value or "").strip().upper()


def _scope(exchange: str, data_source: str, timeframe: str) -> tuple[str, str, str]:
    return (
        (exchange or "").strip().upper(),
        (data_source or "unknown").strip().lower(),
        (timeframe or "").strip().lower(),
    )


def _bar_value(bar: Any, name: str, default: Any = None) -> Any:
    if isinstance(bar, dict):
        return bar.get(name, default)
    return getattr(bar, name, default)


def _canonical_bar(bar: Any, *, seq: int = 1) -> KlineBar:
    volume = _bar_value(bar, "volume", 0.0)
    amount = _bar_value(bar, "amount", 0.0)
    pct_chg = _bar_value(bar, "pct_chg", None)
    return normalize_kline_bar(
        KlineBar(
            seq=seq,
            ts_open=ts_open_to_ms(_bar_value(bar, "ts_open", _bar_value(bar, "ts"))),
            open=float(_bar_value(bar, "open")),
            high=float(_bar_value(bar, "high")),
            low=float(_bar_value(bar, "low")),
            close=float(_bar_value(bar, "close")),
            volume=float(volume) if volume is not None else 0.0,
            amount=float(amount) if amount is not None else 0.0,
            pct_chg=float(pct_chg) if pct_chg is not None else None,
            closed=bool(_bar_value(bar, "closed", True)),
        )
    )


def detect_possible_gaps(bars: Sequence[Any], timeframe: str) -> list[tuple[int, int]]:
    """Return adjacent timestamp pairs whose interval exceeds 3x the timeframe."""
    expected = _TIMEFRAME_MS.get((timeframe or "").strip().lower())
    if expected is None:
        return []
    timestamps = sorted(
        {int(ts_open_to_ms(_bar_value(bar, "ts_open", _bar_value(bar, "ts")))) for bar in bars}
    )
    return [(left, right) for left, right in pairwise(timestamps) if right - left > expected * 3]


def merge_fetched_bars_newest_first(
    cache: MarketHistoryCache,
    *,
    symbol: str,
    exchange: str,
    data_source: str,
    timeframe: str,
    fetched_bars: Sequence[Any],
    has_forming_head: bool,
    limit: int | None = None,
) -> list[KlineBar]:
    """Shared application boundary: persist closed bars and return newest-first bars."""
    fetched = list(fetched_bars)
    forming = _canonical_bar(fetched[0], seq=0) if fetched and has_forming_head else None
    closed_fetched = fetched[1:] if forming is not None else fetched
    merged_asc = cache.merge_cached_with_fetched(
        symbol,
        exchange,
        data_source,
        timeframe,
        closed_fetched,
        limit=limit,
    )
    newest = [
        KlineBar(**{**bar.__dict__, "seq": index + 1, "closed": True})
        for index, bar in enumerate(reversed(merged_asc))
    ]
    if forming is not None:
        forming = KlineBar(**{**forming.__dict__, "seq": 0, "closed": False})
        return [forming, *newest]
    return newest


class MarketHistoryCache:
    """SQLite-backed cache keyed by market identity and bar-open timestamp."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")
        return conn

    def _initialize(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS market_bars (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    exchange TEXT NOT NULL DEFAULT '',
                    data_source TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    ts TEXT NOT NULL,
                    open REAL NOT NULL,
                    high REAL NOT NULL,
                    low REAL NOT NULL,
                    close REAL NOT NULL,
                    volume REAL,
                    amount REAL DEFAULT 0,
                    pct_chg REAL,
                    closed INTEGER NOT NULL DEFAULT 1,
                    fetched_at TEXT NOT NULL,
                    source TEXT,
                    UNIQUE(symbol, exchange, data_source, timeframe, ts)
                );
                CREATE INDEX IF NOT EXISTS idx_market_bars_lookup
                    ON market_bars(symbol, exchange, data_source, timeframe, ts);
                CREATE TABLE IF NOT EXISTS favorite_symbols (
                    symbol TEXT PRIMARY KEY,
                    active INTEGER NOT NULL DEFAULT 1,
                    starred_at TEXT NOT NULL
                );
                """)

    def upsert_bars(
        self,
        symbol: str,
        exchange: str,
        data_source: str,
        timeframe: str,
        bars: Iterable[Any],
        *,
        source: str = "fetch",
    ) -> int:
        """Persist closed bars and return the number of previously unseen timestamps."""
        symbol_key = _symbol(symbol)
        exchange_key, source_key, timeframe_key = _scope(exchange, data_source, timeframe)
        now = datetime.now(tz=UTC).isoformat()
        canonical_by_ts: dict[int, KlineBar] = {}
        for raw_bar in bars:
            if not bool(_bar_value(raw_bar, "closed", True)):
                continue
            bar = _canonical_bar(raw_bar)
            canonical_by_ts[int(bar.ts_open)] = bar
        canonical = list(canonical_by_ts.values())
        if not symbol_key or not timeframe_key or not canonical:
            return 0
        rows = [
            (
                symbol_key,
                exchange_key,
                source_key,
                timeframe_key,
                str(int(bar.ts_open)),
                bar.open,
                bar.high,
                bar.low,
                bar.close,
                bar.volume,
                bar.amount,
                bar.pct_chg,
                1,
                now,
                source,
            )
            for bar in canonical
        ]
        with self._connect() as conn:
            fetched_ts = {row[4] for row in rows}
            existing = {
                row[0]
                for row in conn.execute(
                    """
                    SELECT ts FROM market_bars
                    WHERE symbol=? AND exchange=? AND data_source=? AND timeframe=?
                    """,
                    (symbol_key, exchange_key, source_key, timeframe_key),
                )
                if row[0] in fetched_ts
            }
            conn.executemany(
                """
                INSERT INTO market_bars (
                    symbol, exchange, data_source, timeframe, ts,
                    open, high, low, close, volume, amount, pct_chg,
                    closed, fetched_at, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(symbol, exchange, data_source, timeframe, ts) DO UPDATE SET
                    open=excluded.open, high=excluded.high, low=excluded.low,
                    close=excluded.close, volume=excluded.volume,
                    amount=excluded.amount, pct_chg=excluded.pct_chg,
                    closed=excluded.closed, fetched_at=excluded.fetched_at,
                    source=excluded.source
                WHERE market_bars.open IS NOT excluded.open
                   OR market_bars.high IS NOT excluded.high
                   OR market_bars.low IS NOT excluded.low
                   OR market_bars.close IS NOT excluded.close
                   OR market_bars.volume IS NOT excluded.volume
                   OR market_bars.amount IS NOT excluded.amount
                   OR market_bars.pct_chg IS NOT excluded.pct_chg
                   OR market_bars.closed IS NOT excluded.closed
                """,
                rows,
            )
        return sum(1 for row in rows if row[4] not in existing)

    def load_bars(
        self,
        symbol: str,
        exchange: str,
        data_source: str,
        timeframe: str,
        *,
        start: int | float | None = None,
        end: int | float | None = None,
        limit: int | None = None,
    ) -> list[KlineBar]:
        """Load closed bars oldest-first; ``limit`` selects the newest N bars."""
        symbol_key = _symbol(symbol)
        exchange_key, source_key, timeframe_key = _scope(exchange, data_source, timeframe)
        clauses = ["symbol=?", "exchange=?", "data_source=?", "timeframe=?", "closed=1"]
        params: list[Any] = [symbol_key, exchange_key, source_key, timeframe_key]
        if start is not None:
            clauses.append("CAST(ts AS INTEGER) >= ?")
            params.append(int(ts_open_to_ms(start)))
        if end is not None:
            clauses.append("CAST(ts AS INTEGER) <= ?")
            params.append(int(ts_open_to_ms(end)))
        sql = "SELECT * FROM market_bars WHERE " + " AND ".join(clauses)
        sql += " ORDER BY CAST(ts AS INTEGER) DESC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(max(0, int(limit)))
        with self._connect() as conn:
            rows = list(conn.execute(sql, params))
        bars = [
            KlineBar(
                seq=1,
                ts_open=float(row["ts"]),
                open=row["open"],
                high=row["high"],
                low=row["low"],
                close=row["close"],
                volume=row["volume"] or 0.0,
                amount=row["amount"] or 0.0,
                pct_chg=row["pct_chg"],
                closed=True,
            )
            for row in reversed(rows)
        ]
        return [KlineBar(**{**bar.__dict__, "seq": index + 1}) for index, bar in enumerate(bars)]

    def merge_cached_with_fetched(
        self,
        symbol: str,
        exchange: str,
        data_source: str,
        timeframe: str,
        fetched_bars: Iterable[Any],
        *,
        limit: int | None = None,
    ) -> list[KlineBar]:
        """Persist fetched closed bars, then return deduplicated bars oldest-first."""
        self.upsert_bars(symbol, exchange, data_source, timeframe, fetched_bars)
        return self.load_bars(
            symbol,
            exchange,
            data_source,
            timeframe,
            limit=limit,
        )

    def set_favorite(self, symbol: str, active: bool = True) -> None:
        symbol_key = _symbol(symbol)
        if not symbol_key:
            return
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO favorite_symbols(symbol, active, starred_at) VALUES (?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET active=excluded.active
                """,
                (symbol_key, int(active), datetime.now(tz=UTC).isoformat()),
            )

    def is_favorite(self, symbol: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT active FROM favorite_symbols WHERE symbol=?", (_symbol(symbol),)
            ).fetchone()
        return bool(row and row["active"])

    def list_favorites(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT symbol FROM favorite_symbols WHERE active=1 ORDER BY symbol"
            ).fetchall()
        return [str(row["symbol"]) for row in rows]

    def stats_for_symbol(self, symbol: str) -> list[CacheStats]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT symbol, exchange, data_source, timeframe, COUNT(*) AS bar_count,
                       MIN(CAST(ts AS INTEGER)) AS first_ts,
                       MAX(CAST(ts AS INTEGER)) AS last_ts
                FROM market_bars WHERE symbol=? AND closed=1
                GROUP BY symbol, exchange, data_source, timeframe
                ORDER BY timeframe, data_source, exchange
                """,
                (_symbol(symbol),),
            ).fetchall()
        result: list[CacheStats] = []
        for row in rows:
            bars = self.load_bars(
                row["symbol"], row["exchange"], row["data_source"], row["timeframe"]
            )
            result.append(
                CacheStats(
                    symbol=row["symbol"],
                    exchange=row["exchange"],
                    data_source=row["data_source"],
                    timeframe=row["timeframe"],
                    bar_count=row["bar_count"],
                    first_ts_ms=row["first_ts"],
                    last_ts_ms=row["last_ts"],
                    possible_gap_count=len(detect_possible_gaps(bars, row["timeframe"])),
                )
            )
        return result

    def backfill_records(
        self,
        records: Iterable[Any],
        *,
        exchange: str = "",
        data_source: str = "record",
    ) -> int:
        """Insert K-line snapshots from AnalysisRecord objects without modifying them."""
        inserted = 0
        for record in records:
            meta = getattr(record, "meta", None)
            bars = getattr(record, "kline_data", None) or []
            if meta is None or not bars:
                continue
            inserted += self.upsert_bars(
                meta.symbol,
                exchange,
                data_source,
                meta.timeframe,
                bars,
                source="analysis_record",
            )
        return inserted
