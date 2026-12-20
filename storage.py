"""Хранилище состояний FSM в SQLite.

Состояния и данные сессий сохраняются в базе, поэтому подбор рейда
не сбрасывается при перезапуске бота.
"""

import json
from typing import Any, Mapping

import aiosqlite
from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StorageKey

_StateType = str | State | None


class SQLiteStorage(BaseStorage):
    def __init__(self, path: str):
        self._path = path
        self._db: aiosqlite.Connection | None = None

    async def _conn(self) -> aiosqlite.Connection:
        if self._db is None:
            self._db = await aiosqlite.connect(self._path)
            self._db.row_factory = aiosqlite.Row
            await self._db.execute(
                "CREATE TABLE IF NOT EXISTS fsm_storage ("
                "key TEXT PRIMARY KEY, state TEXT, data TEXT)"
            )
            await self._db.commit()
        return self._db

    @staticmethod
    def _key(key: StorageKey) -> str:
        thread_id = getattr(key, "thread_id", None)
        is_guest = int(getattr(key, "is_guest", False))
        return f"{key.bot_id}:{key.chat_id}:{key.user_id}:{thread_id}:{key.destiny}:{is_guest}"

    async def set_state(self, key: StorageKey, state: _StateType = None) -> None:
        db = await self._conn()
        if isinstance(state, State):
            state = state.state
        await db.execute(
            "INSERT INTO fsm_storage (key, state, data) VALUES (?, ?, '{}') "
            "ON CONFLICT(key) DO UPDATE SET state = excluded.state",
            (self._key(key), state),
        )
        await db.commit()

    async def get_state(self, key: StorageKey) -> str | None:
        db = await self._conn()
        cur = await db.execute("SELECT state FROM fsm_storage WHERE key = ?", (self._key(key),))
        row = await cur.fetchone()
        return row["state"] if row is not None else None

    async def set_data(self, key: StorageKey, data: Mapping[str, Any]) -> None:
        db = await self._conn()
        await db.execute(
            "INSERT INTO fsm_storage (key, state, data) VALUES (?, NULL, ?) "
            "ON CONFLICT(key) DO UPDATE SET data = excluded.data",
            (self._key(key), json.dumps(dict(data), ensure_ascii=False)),
        )
        await db.commit()

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        db = await self._conn()
        cur = await db.execute("SELECT data FROM fsm_storage WHERE key = ?", (self._key(key),))
        row = await cur.fetchone()
        if row is None or not row["data"]:
            return {}
        return json.loads(row["data"])

    async def close(self) -> None:
        if self._db is not None:
            await self._db.close()
            self._db = None
