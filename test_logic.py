"""Проверка логики без запуска бота: миграция БД, парсер, подбор с фильтром по рейду."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import aiosqlite

from aiogram.fsm.storage.base import StorageKey

import database
from composition import format_slots, parse_slots
from raid_solver import build_lineups
from storage import SQLiteStorage

ROOT = Path(__file__).resolve().parent
TMP = ROOT / "test_tmp.db"
OLD_TMP = ROOT / "test_old.db"


async def test_migration() -> None:
    """Старая БД без колонки raid -> после init_db колонка появляется."""
    if OLD_TMP.exists():
        OLD_TMP.unlink()
    async with aiosqlite.connect(OLD_TMP) as db:
        await db.executescript(
            """
            CREATE TABLE characters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                player_id INTEGER NOT NULL,
                class TEXT NOT NULL,
                level INTEGER NOT NULL
            );
            """
        )
        await db.execute("INSERT INTO characters (player_id, class, level) VALUES (1, 'мистик', 5)")
        await db.commit()
    database.DB_PATH = OLD_TMP
    await database.init_db()
    async with aiosqlite.connect(OLD_TMP) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("PRAGMA table_info(characters)")
        cols = [r["name"] for r in await cur.fetchall()]
        assert "raid" in cols, "колонка raid не добавлена при миграции"
        cur = await db.execute("SELECT raid FROM characters WHERE id = 1")
        row = await cur.fetchone()
        assert row["raid"] == ""
    OLD_TMP.unlink()
    print("0. Миграция старой БД OK")


async def main() -> None:
    await test_migration()

    database.DB_PATH = TMP
    if TMP.exists():
        TMP.unlink()
    await database.init_db()

    # --- БД: стандартный состав создаётся автоматически
    comps = await database.list_compositions()
    assert len(comps) == 1 and comps[0]["name"] == "Стандарт"
    assert format_slots(comps[0]["slots"]) == "4 мистик 3 саппорт 2 танк/вариор/лук 6 вариор/лук"
    print("1. Стандартный состав OK:", format_slots(comps[0]["slots"]))

    # --- Парсер
    s = parse_slots("4 мистик 3 сап 2 танк/вариор/лук 6 вариор/лук")
    assert s[2]["allowed"] == ["танк", "вариор", "лук"]
    assert s[3]["allowed"] == ["вариор", "лук"]
    s = parse_slots("5мистов 5варов")
    assert s[0] == {"class": "мистик", "count": 5, "allowed": ["мистик"]}
    assert s[1]["class"] == "вариор" and s[1]["count"] == 5
    s = parse_slots("2шт танка, 3шт сапа; 6 вариор")
    assert s[0]["count"] == 2 and s[0]["class"] == "танк"
    assert s[1]["count"] == 3 and s[1]["class"] == "саппорт"
    try:
        parse_slots("4 друид 3")
        assert False, "должна быть ошибка"
    except ValueError:
        pass
    print("2. Парсер составов OK")

    # --- БД: игроки и персонажи (с рейдом)
    names = ["Альфа", "Браво", "Чарли", "Дельта", "Эхо", "Фокстрот", "Гольф",
             "Хотел", "Индия", "Джульетта", "Кило", "Лима", "Майк", "Ноябрь", "Оскар"]
    for n in names:
        await database.get_or_create_player(n)
    # никнеймы без учёта регистра
    same = await database.get_or_create_player("альфа")
    assert same["created"] is False
    await database.rename_player(same["id"], "Альфа2")
    assert await database.rename_player(same["id"], "Браво") is False  # занято
    await database.rename_player(same["id"], "Альфа")

    players = await database.list_players()
    assert len(players) == 15

    def find(nick):
        return next(p for p in players if p["nickname"] == nick)

    chars = [
        ("Альфа", "мистик", 10, "eternity"), ("Браво", "мистик", 9, "eternity"),
        ("Чарли", "мистик", 8, "eternity"), ("Дельта", "мистик", 7, "eternity"),
        ("Эхо", "саппорт", 10, "eternity"), ("Фокстрот", "саппорт", 9, "eternity"),
        ("Гольф", "саппорт", 8, "eternity"),
        ("Хотел", "танк", 5, "eternity"),
        ("Индия", "вариор", 10, "eternity"), ("Индия", "лук", 10, "eternity"),
        ("Джульетта", "вариор", 9, "eternity"), ("Кило", "вариор", 8, "eternity"),
        ("Лима", "лук", 7, "eternity"), ("Майк", "вариор", 10, "eternity"),
        ("Ноябрь", "вариор", 1, "eternity"), ("Ноябрь", "лук", 10, "eternity"),
        # Оскар — герои только для альфы
        ("Оскар", "мистик", 10, "alpha"), ("Оскар", "лук", 9, "alpha"),
    ]
    for nick, cls, lvl, raid in chars:
        await database.add_character(find(nick)["id"], cls, lvl, raid)

    # персонажи игрока Индия
    india = await database.get_player(find("Индия")["id"])
    assert len(india["chars"]) == 2

    # удаление игрока удаляет персонажей (каскад)
    tmp = await database.get_or_create_player("Временный")
    await database.add_character(tmp["id"], "лук", 3, "elite")
    await database.delete_player(tmp["id"])
    assert await database.get_player(tmp["id"]) is None
    print("3. БД игроков/персонажей (с рейдом) OK")

    # --- Составы в БД
    assert await database.add_composition(
        "Фарм", [{"class": "мистик", "count": 3, "allowed": ["мистик"]}]
    ) is True
    assert await database.add_composition("Стандарт", []) is False  # занятое имя
    farm = await database.get_composition((await database.list_compositions())[1]["id"])
    assert farm["name"] == "Фарм"
    await database.rename_composition(farm["id"], "Фарм2")
    await database.update_composition_slots(
        farm["id"], [{"class": "лук", "count": 4, "allowed": ["лук"]}]
    )
    farm = await database.get_composition(farm["id"])
    assert farm["slots"][0]["count"] == 4
    await database.delete_composition(farm["id"])
    assert len(await database.list_compositions()) == 1
    print("4. БД составов OK")

    # --- Подбор: рейд этернити (Оскар не учитывается)
    players = await database.list_players()
    selected = [{"name": "Стандарт", "slots": comps[0]["slots"]}]
    lineups = build_lineups(players, selected, "eternity")
    lu = lineups[0]
    groups = {g["label"]: g for g in lu["groups"]}
    assert [t["nickname"] for t in groups["мистик"]["taken"]] == ["Альфа", "Браво", "Чарли", "Дельта"]
    assert [t["nickname"] for t in groups["саппорт"]["taken"]] == ["Эхо", "Фокстрот", "Гольф"]
    tank_taken = groups["танк"]["taken"]
    # класс влияет: сначала танк (даже 5 уровня), затем лучший вариор
    assert tank_taken[0] == {"nickname": "Хотел", "class": "танк", "level": 5}
    assert tank_taken[1]["class"] == "вариор" and tank_taken[1]["level"] == 10
    tank_var = tank_taken[1]["nickname"]
    assert tank_var in ("Индия", "Майк")
    # вариор/лук: вариор в приоритете (даже 1 уровня выше лука 10),
    # внутри класса — по уровню, меньшие уровни берутся при нехватке
    var_taken = groups["вариор"]["taken"]
    assert len(var_taken) == 5
    assert var_taken[0]["nickname"] in ("Индия", "Майк") and var_taken[0]["nickname"] != tank_var
    assert var_taken[1] == {"nickname": "Джульетта", "class": "вариор", "level": 9}
    assert var_taken[2] == {"nickname": "Кило", "class": "вариор", "level": 8}
    assert var_taken[3] == {"nickname": "Ноябрь", "class": "вариор", "level": 1}
    assert var_taken[4] == {"nickname": "Лима", "class": "лук", "level": 7}
    assert len(lu["missing"]) == 1, lu["missing"]
    assert lu["total"] == 14
    assert [l["nickname"] for l in lu["leftover"]] == ["Индия", "Ноябрь"]
    all_taken = {t["nickname"] for g in lu["groups"] for t in g["taken"]}
    assert "Оскар" not in all_taken
    print("5. Подбор для этернити OK: приоритет класса, внутри класса — по уровню")
    print("   Танк-слоты:", tank_taken)
    print("   Вариор/лук:", var_taken, "| не хватило:", lu["missing"])

    # --- Подбор для альфы: Оскар занимает один слот (в одном составе игрок один раз)
    lineups = build_lineups(players, selected, "alpha")
    lu = lineups[0]
    groups = {g["label"]: g for g in lu["groups"]}
    assert groups["мистик"]["taken"] == [{"nickname": "Оскар", "class": "мистик", "level": 10}]
    assert groups["танк"]["taken"] == []
    assert len(lu["missing"]) == 14, lu["missing"]  # 3 мистик + 3 сап + 2 танк + 6 вариор
    print("6. Фильтр по рейду OK: в одном составе игрок занимает максимум один слот")

    # --- Два состава сразу: игрок попадает в разные составы разными персонажами
    lineups = build_lineups(players, selected * 2, "eternity")
    seen = set()
    for lu in lineups:
        for g in lu["groups"]:
            for t in g["taken"]:
                key = (t["nickname"], t["class"], t["level"])
                assert key not in seen, f"{key} использован дважды"
                seen.add(key)
    assert lineups[0]["total"] == 14
    assert lineups[0]["missing"] == ["вариор"]
    lu2 = lineups[1]
    assert lu2["total"] == 2
    # Индия и Ноябрь вторыми персонажами (луки 10) закрывают танк-слоты второго
    # состава (группа танка раньше вариора — заполняется первой)
    assert lu2["groups"][2]["taken"] == [
        {"nickname": "Индия", "class": "лук", "level": 10},
        {"nickname": "Ноябрь", "class": "лук", "level": 10},
    ]
    assert lu2["groups"][3]["taken"] == []
    print("7. Несколько пати: игроки попадают в разные составы разными персонажами, героев:", len(seen))

    # --- 8. Перестановка игроков по классам (случай пользователя):
    # Д1 имеет танка 10 и вариора 10; чистых танков хватает, а вариоров не хватает.
    # Бот должен поставить чистых танков в танк-слоты, а вариора Д1 — в вариор-слот.
    DB8 = ROOT / "test_flow.db"
    if DB8.exists():
        DB8.unlink()
    database.DB_PATH = DB8
    await database.init_db()
    for n in ["А1", "Б1", "В1", "Г1", "Д1", "Е1", "Ж1", "З1", "И1", "К1"]:
        await database.get_or_create_player(n)
    players8 = await database.list_players()

    def find8(nick):
        return next(p for p in players8 if p["nickname"] == nick)

    for nick, cls, lvl in [
        ("А1", "мистик", 10), ("Б1", "мистик", 10),
        ("В1", "саппорт", 10), ("Г1", "саппорт", 10),
        ("Д1", "танк", 10), ("Д1", "вариор", 10),
        ("Е1", "танк", 10), ("Ж1", "танк", 10), ("З1", "танк", 10),
        ("И1", "вариор", 6), ("К1", "лук", 5),
    ]:
        await database.add_character(find8(nick)["id"], cls, lvl, "alpha")
    players8 = await database.list_players()
    comp8 = [{
        "name": "Элит",
        "slots": [
            {"class": "мистик", "count": 2, "allowed": ["мистик"]},
            {"class": "саппорт", "count": 2, "allowed": ["саппорт"]},
            {"class": "танк", "count": 3, "allowed": ["танк", "вариор", "лук"]},
            {"class": "вариор", "count": 3, "allowed": ["вариор", "лук"]},
        ],
    }]
    lu8 = build_lineups(players8, comp8, "alpha")[0]
    g8 = {g["label"]: g for g in lu8["groups"]}
    assert lu8["total"] == 10, lu8["missing"]
    assert set(t["nickname"] for t in g8["танк"]["taken"]) == {"Е1", "Ж1", "З1"}
    assert g8["вариор"]["taken"][0] == {"nickname": "Д1", "class": "вариор", "level": 10}
    DB8.unlink()
    print("8. Оптимальная перестановка OK: состав заполнен полностью (10/10)")

    # --- 9. Хранилище состояний: сессия переживает «перезапуск» бота
    fsm_path = ROOT / "test_fsm.db"
    if fsm_path.exists():
        fsm_path.unlink()
    st = SQLiteStorage(str(fsm_path))
    k = StorageKey(bot_id=1, chat_id=2, user_id=3)
    await st.set_state(k, "RaidFlow:players")
    await st.set_data(k, {"raid": "alpha", "counts": {"1": 2}})
    assert await st.get_state(k) == "RaidFlow:players"
    assert (await st.get_data(k))["raid"] == "alpha"
    await st.close()
    # «перезапуск»: новое хранилище на том же файле видит старые данные
    st2 = SQLiteStorage(str(fsm_path))
    assert await st2.get_state(k) == "RaidFlow:players"
    assert (await st2.get_data(k))["raid"] == "alpha"
    await st2.close()
    fsm_path.unlink()
    print("9. Хранилище состояний переживает перезапуск OK")

    TMP.unlink()
    print("\nВсе проверки пройдены ✔")


if __name__ == "__main__":
    asyncio.run(main())
