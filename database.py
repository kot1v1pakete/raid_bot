"""Слой работы с базой данных SQLite (aiosqlite).

Все данные хранятся в файле data/bot.db и не пропадают при перезапуске бота.
"""

import json
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

DB_PATH = Path(__file__).resolve().parent / "data" / "bot.db"

# Стандартный состав, создаётся при первом запуске
DEFAULT_COMPOSITION = {
    "name": "Стандарт",
    "slots": [
        {"class": "мистик", "count": 4, "allowed": ["мистик"]},
        {"class": "саппорт", "count": 3, "allowed": ["саппорт"]},
        {"class": "танк", "count": 2, "allowed": ["танк", "вариор", "лук"]},
        {"class": "вариор", "count": 6, "allowed": ["вариор", "лук"]},
    ],
}


@asynccontextmanager
async def connect():
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
    finally:
        await db.close()


async def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with connect() as db:
        await db.executescript(
            """
            CREATE TABLE IF NOT EXISTS players (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nickname TEXT NOT NULL,
                nick_key TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS characters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
                class TEXT NOT NULL,
                level INTEGER NOT NULL,
                raid TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS compositions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                name_key TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS composition_slots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                composition_id INTEGER NOT NULL REFERENCES compositions(id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                class TEXT NOT NULL,
                count INTEGER NOT NULL,
                allowed TEXT NOT NULL
            );
            """
        )
        await db.commit()
        # миграция: старым базам добавляем колонку raid
        cur = await db.execute("PRAGMA table_info(characters)")
        columns = [r["name"] for r in await cur.fetchall()]
        if "raid" not in columns:
            await db.execute("ALTER TABLE characters ADD COLUMN raid TEXT NOT NULL DEFAULT ''")
            await db.commit()
        cur = await db.execute("SELECT COUNT(*) AS n FROM compositions")
        row = await cur.fetchone()
        if row["n"] == 0:
            await _insert_composition(db, DEFAULT_COMPOSITION["name"], DEFAULT_COMPOSITION["slots"])
            await db.commit()


# ---------------------------------------------------------------- игроки

async def get_or_create_player(nickname: str) -> dict:
    """Возвращает игрока по никнейму (без учёта регистра); если нет — создаёт."""
    key = nickname.lower()
    async with connect() as db:
        cur = await db.execute("SELECT * FROM players WHERE nick_key = ?", (key,))
        row = await cur.fetchone()
        if row is not None:
            return {"id": row["id"], "nickname": row["nickname"], "created": False}
        cur = await db.execute(
            "INSERT INTO players (nickname, nick_key) VALUES (?, ?)", (nickname, key)
        )
        await db.commit()
        return {"id": cur.lastrowid, "nickname": nickname, "created": True}


async def list_players() -> list[dict]:
    async with connect() as db:
        cur = await db.execute("SELECT * FROM players ORDER BY nick_key")
        rows = await cur.fetchall()
        result = []
        for r in rows:
            result.append(
                {"id": r["id"], "nickname": r["nickname"], "chars": await _get_chars(db, r["id"])}
            )
        return result


async def get_player(player_id: int) -> dict | None:
    async with connect() as db:
        cur = await db.execute("SELECT * FROM players WHERE id = ?", (player_id,))
        row = await cur.fetchone()
        if row is None:
            return None
        return {"id": row["id"], "nickname": row["nickname"], "chars": await _get_chars(db, player_id)}


async def rename_player(player_id: int, nickname: str) -> bool:
    """Возвращает False, если такой никнейм уже занят."""
    async with connect() as db:
        try:
            cur = await db.execute(
                "UPDATE players SET nickname = ?, nick_key = ? WHERE id = ?",
                (nickname, nickname.lower(), player_id),
            )
            await db.commit()
            return cur.rowcount > 0
        except aiosqlite.IntegrityError:
            return False


async def delete_player(player_id: int) -> None:
    async with connect() as db:
        await db.execute("DELETE FROM players WHERE id = ?", (player_id,))
        await db.commit()


async def _get_chars(db, player_id: int) -> list[dict]:
    cur = await db.execute(
        "SELECT id, class, level, raid FROM characters WHERE player_id = ? "
        "ORDER BY CASE class WHEN 'мистик' THEN 0 WHEN 'саппорт' THEN 1 "
        "WHEN 'танк' THEN 2 WHEN 'вариор' THEN 3 ELSE 4 END, level DESC, id",
        (player_id,),
    )
    rows = await cur.fetchall()
    return [
        {"id": r["id"], "class": r["class"], "level": r["level"], "raid": r["raid"]}
        for r in rows
    ]


# ------------------------------------------------------------- персонажи

async def add_character(player_id: int, cls: str, level: int, raid: str) -> None:
    async with connect() as db:
        await db.execute(
            "INSERT INTO characters (player_id, class, level, raid) VALUES (?, ?, ?, ?)",
            (player_id, cls, level, raid),
        )
        await db.commit()


async def get_character(char_id: int) -> dict | None:
    async with connect() as db:
        cur = await db.execute(
            "SELECT c.id, c.class, c.level, c.raid, c.player_id, p.nickname "
            "FROM characters c JOIN players p ON p.id = c.player_id WHERE c.id = ?",
            (char_id,),
        )
        row = await cur.fetchone()
        return dict(row) if row is not None else None


async def update_character_class(char_id: int, cls: str) -> None:
    async with connect() as db:
        await db.execute("UPDATE characters SET class = ? WHERE id = ?", (cls, char_id))
        await db.commit()


async def update_character_raid(char_id: int, raid: str) -> None:
    async with connect() as db:
        await db.execute("UPDATE characters SET raid = ? WHERE id = ?", (raid, char_id))
        await db.commit()


async def update_character_level(char_id: int, level: int) -> None:
    async with connect() as db:
        await db.execute("UPDATE characters SET level = ? WHERE id = ?", (level, char_id))
        await db.commit()


async def delete_character(char_id: int) -> None:
    async with connect() as db:
        await db.execute("DELETE FROM characters WHERE id = ?", (char_id,))
        await db.commit()


# ---------------------------------------------------------------- составы

async def _insert_composition(db, name: str, slots: list[dict]) -> None:
    cur = await db.execute(
        "INSERT INTO compositions (name, name_key) VALUES (?, ?)", (name, name.lower())
    )
    comp_id = cur.lastrowid
    for pos, s in enumerate(slots):
        await db.execute(
            "INSERT INTO composition_slots (composition_id, position, class, count, allowed) "
            "VALUES (?, ?, ?, ?, ?)",
            (comp_id, pos, s["class"], s["count"], json.dumps(s["allowed"], ensure_ascii=False)),
        )


async def list_compositions() -> list[dict]:
    async with connect() as db:
        cur = await db.execute("SELECT * FROM compositions ORDER BY id")
        rows = await cur.fetchall()
        result = []
        for r in rows:
            result.append(await _get_composition(db, r["id"], r["name"]))
        return result


async def get_composition(comp_id: int) -> dict | None:
    async with connect() as db:
        cur = await db.execute("SELECT * FROM compositions WHERE id = ?", (comp_id,))
        row = await cur.fetchone()
        if row is None:
            return None
        return await _get_composition(db, row["id"], row["name"])


async def _get_composition(db, comp_id: int, name: str) -> dict:
    cur = await db.execute(
        "SELECT * FROM composition_slots WHERE composition_id = ? ORDER BY position",
        (comp_id,),
    )
    slots = [
        {"class": s["class"], "count": s["count"], "allowed": json.loads(s["allowed"])}
        for s in await cur.fetchall()
    ]
    return {"id": comp_id, "name": name, "slots": slots}


async def add_composition(name: str, slots: list[dict]) -> bool:
    """Возвращает False, если название уже занято."""
    async with connect() as db:
        try:
            await _insert_composition(db, name, slots)
            await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False


async def rename_composition(comp_id: int, name: str) -> bool:
    async with connect() as db:
        try:
            cur = await db.execute(
                "UPDATE compositions SET name = ?, name_key = ? WHERE id = ?",
                (name, name.lower(), comp_id),
            )
            await db.commit()
            return cur.rowcount > 0
        except aiosqlite.IntegrityError:
            return False


async def update_composition_slots(comp_id: int, slots: list[dict]) -> None:
    async with connect() as db:
        await db.execute("DELETE FROM composition_slots WHERE composition_id = ?", (comp_id,))
        for pos, s in enumerate(slots):
            await db.execute(
                "INSERT INTO composition_slots (composition_id, position, class, count, allowed) "
                "VALUES (?, ?, ?, ?, ?)",
                (comp_id, pos, s["class"], s["count"], json.dumps(s["allowed"], ensure_ascii=False)),
            )
        await db.commit()


async def delete_composition(comp_id: int) -> None:
    async with connect() as db:
        await db.execute("DELETE FROM compositions WHERE id = ?", (comp_id,))
        await db.commit()
