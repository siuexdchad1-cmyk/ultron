"""Memory that survives a restart: facts the user approved, recent turns and tasks.

A local SQLite file is used by default (free, private, works offline). Supabase is used when its keys
are set. Both offer the same four functions, so the rest of the app does not care which one is in use.
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

import httpx

TABLES = {
    "facts": ("text", "outside"),
    "turns": ("session", "role", "text"),
    "tasks": ("text", "due", "done", "outside"),
    "habits": ("topic", "hour", "day"),
    "lessons": ("text",),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _check(table: str, row: dict = {}) -> None:
    if table not in TABLES or not set(row) <= set(TABLES[table]):
        raise ValueError(f"Unknown table or column: {table} {sorted(row)}")


class SqliteStore:
    def __init__(self, path: str | Path = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock, self.db:
            for table, columns in TABLES.items():
                self.db.execute(f"create table if not exists {table} (id integer primary key autoincrement, "
                                f"{', '.join(c + ' text' for c in columns)}, created_at text)")
                have = {row["name"] for row in self.db.execute(f"pragma table_info({table})")}
                for column in set(columns) - have:  # a file made by an older version
                    self.db.execute(f"alter table {table} add column {column} text")

    def add(self, table: str, **row) -> int:
        _check(table, row)
        row["created_at"] = _now()
        with self.lock, self.db:
            marks = ", ".join("?" for _ in row)
            return self.db.execute(f"insert into {table} ({', '.join(row)}) values ({marks})", list(row.values())).lastrowid

    def rows(self, table: str, limit: int = 200) -> list[dict]:
        _check(table)
        with self.lock:
            return [dict(r) for r in self.db.execute(f"select * from {table} order by id desc limit ?", (limit,))]

    def update(self, table: str, row_id: int, **row) -> bool:
        _check(table, row)
        with self.lock, self.db:
            sets = ", ".join(f"{c} = ?" for c in row)
            return self.db.execute(f"update {table} set {sets} where id = ?", [*row.values(), row_id]).rowcount > 0

    def delete(self, table: str, row_id: int) -> bool:
        _check(table)
        with self.lock, self.db:
            return self.db.execute(f"delete from {table} where id = ?", (row_id,)).rowcount > 0


class SupabaseStore:
    """The same functions over Supabase's web API. Create the tables first with docs/supabase.sql."""

    def __init__(self, url: str, key: str, transport: httpx.BaseTransport | None = None):
        self.http = httpx.Client(base_url=url.rstrip("/") + "/rest/v1", timeout=10, transport=transport,
                                 headers={"apikey": key, "Authorization": f"Bearer {key}", "Prefer": "return=representation"})

    def _call(self, method: str, table: str, **kwargs) -> list[dict]:
        reply = self.http.request(method, f"/{table}", **kwargs)
        reply.raise_for_status()
        return reply.json() if reply.content else []

    def add(self, table: str, **row) -> int:
        _check(table, row)
        return self._call("POST", table, json={**row, "created_at": _now()})[0]["id"]

    def rows(self, table: str, limit: int = 200) -> list[dict]:
        _check(table)
        return self._call("GET", table, params={"select": "*", "order": "id.desc", "limit": str(limit)})

    def update(self, table: str, row_id: int, **row) -> bool:
        _check(table, row)
        return bool(self._call("PATCH", table, params={"id": f"eq.{int(row_id)}"}, json=row))

    def delete(self, table: str, row_id: int) -> bool:
        _check(table)
        return bool(self._call("DELETE", table, params={"id": f"eq.{int(row_id)}"}))


def open_store(settings, path: Path):
    if settings.modes()["memory"] == "supabase":
        return SupabaseStore(settings.get("SUPABASE_URL"), settings.get("SUPABASE_API_KEY"))
    return SqliteStore(path)
