import sqlite3
import json
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional


class KlineCache:
    """SQLite 缓存每日K线，避免重复拉取。当天已拉则直接返回。"""

    def __init__(self, db_path: str = "ashare_scanner/store/kline_cache.db"):
        self.db_path = db_path
        self._init_db()

    def _conn(self):
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        with self._conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS kline_cache (
                    ts_code   TEXT NOT NULL,
                    fetch_date TEXT NOT NULL,
                    data      TEXT NOT NULL,
                    PRIMARY KEY (ts_code, fetch_date)
                )
            """)

    def get(self, ts_code: str) -> Optional[pd.DataFrame]:
        today = datetime.today().strftime('%Y%m%d')
        with self._conn() as conn:
            row = conn.execute(
                "SELECT data FROM kline_cache WHERE ts_code=? AND fetch_date=?",
                (ts_code, today),
            ).fetchone()
        if row:
            return pd.read_json(row[0], orient='records')
        return None

    def set(self, ts_code: str, df: pd.DataFrame):
        today = datetime.today().strftime('%Y%m%d')
        data = df.to_json(orient='records', date_format='iso')
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO kline_cache (ts_code, fetch_date, data) VALUES (?,?,?)",
                (ts_code, today, data),
            )

    def cleanup(self, keep_days: int = 3):
        """保留最近 keep_days 天的缓存，清除更早的记录。"""
        cutoff = (datetime.today() - timedelta(days=keep_days)).strftime('%Y%m%d')
        with self._conn() as conn:
            deleted = conn.execute(
                "DELETE FROM kline_cache WHERE fetch_date < ?", (cutoff,)
            ).rowcount
        if deleted:
            print(f"  K线缓存清理：删除 {deleted} 条旧记录")
