from collections import Counter

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

from config import RAID_KEYS, RAIDS, raid_label
from database import list_compositions, list_players
from keyboards import single_back_kb
from raid_solver import build_lineups
from states import RaidFlow
from ui import safe_edit

from .compositions import render_comps_screen

router = Router(name="raid")


def _get_raid(data: dict) -> str:
    raid = data.get("raid", "")
    return raid if raid in RAID_KEYS else ""


def _cb_raid(query_data: str) -> str:
    """Достаёт ключ рейда из callback-данных («raid:build:alpha» -> «alpha»)."""
    parts = query_data.split(":")
    raid = parts[2] if len(parts) > 2 else ""
    return raid if raid in RAID_KEYS else ""


async def show_raid_list(target) -> None:
    b = InlineKeyboardBuilder()
    for r in RAIDS:
        b.button(text=f"🎯 {r['label']}", callback_data=f"raid:{r['key']}")
    b.adjust(1)
    b.button(text="⬅️ Назад в главное меню", callback_data="back:main")
    await safe_edit(target, "🎯 Выберите рейд:", b.as_markup())


async def stale_session(query: CallbackQuery, state: FSMContext) -> None:
    """Сессия подбора потерялась (например, после перезапуска бота)."""
    await state.clear()
    await query.answer(
        "⚠️ Подбор устарел после перезапуска бота — выберите рейд заново.", show_alert=True
    )
    await show_raid_list(query.message)


# ------------------------------------------------------------ выбор рейда

@router.callback_query(F.data == "menu:raid")
async def menu_raid(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_raid_list(query.message)
    await query.answer()


# ------------------------------------------------------------ выбор игроков

async def render_players(target, state: FSMContext) -> None:
    data = await state.get_data()
    raid = _get_raid(data)
    if not raid:
        await show_raid_list(target)
        return
    label = raid_label(raid)
    players = await list_players()
    existing_ids = {p["id"] for p in players}
    excluded = set(data.get("excluded", [])) & existing_ids
    if not players:
        await safe_edit(
            target,
            "😕 В базе нет игроков. Сначала добавьте их через меню «➕ Добавить игрока».",
            single_back_kb("back:main", "⬅️ Назад в главное меню"),
        )
        return
    b = InlineKeyboardBuilder()
    untagged = 0
    for p in players:
        mark = "❌" if p["id"] in excluded else "✅"
        n = sum(1 for c in p["chars"] if c["raid"] == raid)
        m = len(p["chars"])
        untagged += sum(1 for c in p["chars"] if not c["raid"])
        label = f"{mark} {p['nickname']} ({n}/{m})" if m else f"{mark} {p['nickname']}"
        b.button(text=label, callback_data=f"tp:{p['id']}")
    b.adjust(1)
    b.button(text="Выбрать всех", callback_data="tall")
    b.button(text="Снять всех", callback_data="tnone")
    b.button(text="➡️ Продолжить", callback_data=f"raid:next:{raid}")
    b.button(text="⬅️ Назад", callback_data="back:main")
    b.adjust(2)
    included = len(players) - len(excluded)
    warn = ""
    if untagged:
        warn = (
            f"\n⚠️ У {untagged} персонаж(ей) не указан рейд — они не участвуют в подборе. "
            "Укажите рейд в «🛠 Редактировать игроков»."
        )
    text = (
        f"🎯 Рейд: {label}\n"
        f"Участники: {included} из {len(players)}\n"
        "✅ — участвует, ❌ — не участвует. Нажимайте на ник для переключения.\n"
        "В скобках: героев для этого рейда / всего у игрока."
        + warn
    )
    await safe_edit(target, text, b.as_markup())


@router.callback_query(F.data.startswith("tp:"))
async def toggle_player(query: CallbackQuery, state: FSMContext) -> None:
    pid = int(query.data.split(":", 1)[1])
    data = await state.get_data()
    excluded = set(data.get("excluded", []))
    excluded ^= {pid}
    await state.update_data(excluded=list(excluded))
    await render_players(query.message, state)
    await query.answer()


@router.callback_query(F.data == "tall")
async def select_all(query: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(excluded=[])
    await render_players(query.message, state)
    await query.answer()


@router.callback_query(F.data == "tnone")
async def select_none(query: CallbackQuery, state: FSMContext) -> None:
    players = await list_players()
    await state.update_data(excluded=[p["id"] for p in players])
    await render_players(query.message, state)
    await query.answer()


@router.callback_query(F.data.startswith("back:raidplayers"))
async def back_raid_players(query: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    raid = _get_raid(data) or _cb_raid(query.data)
    if not raid:
        await stale_session(query, state)
        return
    if raid != data.get("raid"):
        await state.update_data(raid=raid)
    await state.set_state(RaidFlow.players)
    await render_players(query.message, state)
    await query.answer()


# ------------------------------------------------------------ шаги и сборка

@router.callback_query(F.data.startswith("raid:next"))
async def raid_next(query: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    raid = _get_raid(data) or _cb_raid(query.data)
    if not raid:
        await stale_session(query, state)
        return
    if raid != data.get("raid"):
        await state.update_data(raid=raid)
    await state.set_state(RaidFlow.compositions)
    await render_comps_screen(query.message, state)
    await query.answer()


@router.callback_query(F.data.in_([f"raid:{k}" for k in RAID_KEYS]))
async def raid_chosen(query: CallbackQuery, state: FSMContext) -> None:
    name = query.data.split(":", 1)[1]
    await state.set_state(RaidFlow.players)
    await state.update_data(raid=name, excluded=[], counts={})
    await render_players(query.message, state)
    await query.answer()


def format_lineup(raid_name: str, index: int, total: int, lu: dict, extra: str | None = None) -> str:
    lines = [f"🎯 Рейд: {raid_name}", f"⚔️ Состав {index} из {total} — «{lu['name']}»", ""]
    for g in lu["groups"]:
        header = "/".join(g["allowed"]).capitalize()
        lines.append(f"{header} — {len(g['taken'])}/{g['count']}:")
        for t in g["taken"]:
            lines.append(f"• {t['nickname']}")
            lines.append(f"    {t['class']} lvl {t['level']}")
        lines.append("")
    if lu["missing"]:
        counter = Counter(lu["missing"])
        parts = ", ".join(f"{cls} ×{n}" for cls, n in counter.items())
        lines.append(f"❌ Не хватило: {parts}")
        if lu["leftover"]:
            shown = lu["leftover"][:15]
            more = f" (+{len(lu['leftover']) - 15})" if len(lu["leftover"]) > 15 else ""
            detail = ", ".join(f"{l['nickname']} ({l['class']} {l['level']})" for l in shown)
            lines.append(f"📋 Остались незадействованные герои этого рейда{more}: {detail}")
    if extra:
        lines.append("")
        lines.append(extra)
    return "\n".join(lines).rstrip()


@router.callback_query(F.data.startswith("raid:build"))
async def raid_build(query: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    raid = _get_raid(data) or _cb_raid(query.data)
    if not raid:
        await stale_session(query, state)
        return
    await state.update_data(raid=raid)
    counts = data.get("counts", {})
    excluded = set(data.get("excluded", []))

    comps = await list_compositions()
    selected = []
    for c in comps:
        for _ in range(counts.get(str(c["id"]), 0)):
            selected.append({"name": c["name"], "slots": c["slots"]})
    if not selected:
        await state.set_state(RaidFlow.compositions)
        await query.answer(
            "Сначала выберите хотя бы один состав — нажмите на его название", show_alert=True
        )
        await render_comps_screen(query.message, state)
        return

    pool = [p for p in await list_players() if p["id"] not in excluded]
    if not pool:
        await state.set_state(RaidFlow.players)
        await query.answer("Нет участников — вернитесь назад и отметьте игроков", show_alert=True)
        await render_players(query.message, state)
        return

    if not any(c["raid"] == raid for p in pool for c in p["chars"]):
        await query.answer(
            "У выбранных игроков нет героев для этого рейда.\n"
            "Проверьте рейд персонажей в «🛠 Редактировать игроков».",
            show_alert=True,
        )
        return

    lineups = build_lineups(pool, selected, raid)
    await state.clear()

    # если каких-то героев не хватило — подскажем, что подходящее есть в других рейдах
    needed = {cls for lu in lineups for cls in lu["missing"]}
    other = []
    if needed:
        for p in pool:
            for c in p["chars"]:
                if c["raid"] != raid and c["class"] in needed:
                    other.append(
                        f"{p['nickname']} ({c['class']} {c['level']}, {raid_label(c['raid'])})"
                    )
    extra = None
    if other:
        extra = "💡 В других рейдах есть подходящие герои: " + ", ".join(other[:15])
        if len(other) > 15:
            extra += f" (+{len(other) - 15})"

    for i, lu in enumerate(lineups, 1):
        await query.message.answer(
            format_lineup(raid_label(raid), i, len(lineups), lu, extra if i == 1 else None)
        )

    b = InlineKeyboardBuilder()
    b.button(text="🔄 Новый подбор", callback_data="menu:raid")
    b.button(text="🏠 Главное меню", callback_data="back:main")
    b.adjust(2)
    await query.message.answer("🏁 Подбор завершён (v4). Что дальше?", reply_markup=b.as_markup())
