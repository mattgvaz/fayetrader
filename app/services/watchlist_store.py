from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path


class WatchlistStore:
    def __init__(self, db_path: str = "app/data/runtime_watchlist.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS watchlist (
                    symbol TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    note TEXT NOT NULL,
                    added_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def list_items(self) -> list[dict[str, str]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT symbol, source, note, added_at
                FROM watchlist
                ORDER BY added_at ASC, symbol ASC
                """
            ).fetchall()
        return [
            {
                "symbol": str(row["symbol"]),
                "source": str(row["source"]),
                "note": str(row["note"]),
                "added_at": str(row["added_at"]),
            }
            for row in rows
        ]

    def upsert(self, *, symbol: str, source: str, note: str, added_at: str) -> dict[str, str]:
        ticker = symbol.upper().strip()
        if not ticker:
            return {}
        with closing(self._connect()) as conn:
            existing = conn.execute(
                "SELECT symbol, source, note, added_at FROM watchlist WHERE symbol = ?",
                (ticker,),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO watchlist (symbol, source, note, added_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (ticker, source.strip() or "manual", note.strip(), added_at),
                )
                conn.commit()
            else:
                current_source = str(existing["source"])
                current_note = str(existing["note"])
                next_source = source.strip() or current_source
                next_note = note.strip() or current_note
                if self._priority(next_source) >= self._priority(current_source):
                    conn.execute(
                        """
                        UPDATE watchlist
                        SET source = ?, note = ?
                        WHERE symbol = ?
                        """,
                        (next_source, next_note, ticker),
                    )
                    conn.commit()
        item = next((row for row in self.list_items() if row["symbol"] == ticker), {})
        return item

    def remove(self, symbol: str) -> bool:
        ticker = symbol.upper().strip()
        if not ticker:
            return False
        with closing(self._connect()) as conn:
            cursor = conn.execute("DELETE FROM watchlist WHERE symbol = ?", (ticker,))
            conn.commit()
        return int(cursor.rowcount or 0) > 0

    def ensure_seeded(self, *, symbols: list[str], added_at: str) -> list[dict[str, str]]:
        if self.list_items():
            return self.list_items()
        for symbol in symbols:
            self.upsert(symbol=symbol, source="default", note="Default monitored symbol.", added_at=added_at)
        return self.list_items()

    def _priority(self, source: str) -> int:
        ranking = {
            "default": 0,
            "auto_research": 1,
            "auto_catalyst": 2,
            "manual": 3,
            "manual_research": 4,
        }
        return ranking.get(source, 1)
