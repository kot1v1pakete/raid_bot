from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from config import raid_label
from database import (
    add_character,
    delete_character,
    delete_player,
    get_character,
    get_player,
    list_players,
    rename_player,
    update_character_class,
    update_character_level,
    update_character_raid,
)
from keyboards import classes_kb, raids_kb, single_back_kb
from states import EditPlayer

router = Router(name="edit_player")


# ------------------------------------------------------------ построение меню

def players_menu(players: list[dict]):
    b = InlineKeyboardBuilder()
    for p in players:
        b.button(text=f"👤 {p['nickname']}", callback_data=f"pl:{p['id']}")
    b.adjust(1)
    b.button(text="⬅️ Назад в главное меню", callback_data="back:main")
    return "🛠 Выберите игрока:", b.as_markup()


def player_menu(p: dict):
    b = InlineKeyboardBuilder()
    for ch in p["chars"]:
        tag = " ⚠️" if not ch["raid"] else ""
        b.button(
            text=f"{ch['class']} ({raid_label(ch['raid'])}) — {ch['level']}{tag}",
            callback_data=f"ch:{ch['id']}",
        )
    b.adjust(1)
    b.button(text="➕ Добавить персонажа", callback_data=f"pladd:{p['id']}")
    b.button(text="🗑 Удалить игрока", callback_data=f"pldel:{p['id']}")
    b.button(text="✏️ Редактировать никнейм", callback_data=f"plren:{p['id']}")
    b.button(text="⬅️ Назад", callback_data="back:players")
    b.adjust(2)
    chars_text = (
        "\n".join(
            f"• {c['class']} ({raid_label(c['raid'])}) — lvl {c['level']}"
            + (" — ⚠️ рейд не указан" if not c["raid"] else "")
            for c in p["chars"]
        )
        or "— нет персонажей —"
    )
    return f"👤 {p['nickname']}\nПерсонажи:\n{chars_text}", b.as_markup()


def char_menu(ch: dict):
    b = InlineKeyboardBuilder()
    b.button(text="🔁 Изменить класс", callback_data=f"chcls:{ch['id']}")
    b.button(text="🎯 Изменить рейд", callback_data=f"chraid:{ch['id']}")
    b.button(text="🔢 Изменить уровень", callback_data=f"chlvl:{ch['id']}")
    b.button(text="🗑 Удалить персонажа", callback_data=f"chdel:{ch['id']}")
    b.button(text="⬅️ Назад", callback_data=f"back:player:{ch['player_id']}")
    b.adjust(1)
    return (
        f"⚙️ {ch['nickname']} — {ch['class']} ({raid_label(ch['raid'])}) lvl {ch['level']}\n"
        "Выберите действие:",
        b.as_markup(),
    )


# ------------------------------------------------------------ навигация

@router.callback_query(F.data == "menu:edit")
async def menu_edit(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_players(query)


async def show_players(query: CallbackQuery) -> None:
    players = await list_players()
    if not players:
        await query.message.edit_text(
            "😕 В базе пока нет игроков. Добавьте их через меню «➕ Добавить игрока».",
            reply_markup=single_back_kb("back:main", "⬅️ Назад в главное меню"),
        )
        return
    text, mk = players_menu(players)
    await query.message.edit_text(text, reply_markup=mk)


@router.callback_query(F.data == "back:players")
async def back_players(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await show_players(query)
    await query.answer()


@router.callback_query(F.data.startswith("pl:"))
async def player_view(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    pid = int(query.data.split(":", 1)[1])
    p = await get_player(pid)
    if p is None:
        await query.answer("Игрок не найден", show_alert=True)
        return
    text, mk = player_menu(p)
    await query.message.edit_text(text, reply_markup=mk)
    await query.answer()


@router.callback_query(F.data.startswith("back:player:"))
async def back_player(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    pid = int(query.data.rsplit(":", 1)[1])
    p = await get_player(pid)
    if p is None:
        await query.answer("Игрок не найден", show_alert=True)
        return
    text, mk = player_menu(p)
    await query.message.edit_text(text, reply_markup=mk)
    await query.answer()


# ------------------------------------------------------------ персонаж

@router.callback_query(F.data.startswith("ch:"))
async def char_view(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    cid = int(query.data.split(":", 1)[1])
    ch = await get_character(cid)
    if ch is None:
        await query.answer("Персонаж не найден", show_alert=True)
        return
    text, mk = char_menu(ch)
    await query.message.edit_text(text, reply_markup=mk)
    await query.answer()


@router.callback_query(F.data.startswith("chcls:"))
async def ch_cls_menu(query: CallbackQuery) -> None:
    cid = int(query.data.split(":", 1)[1])
    await query.message.edit_text(
        "🔁 Выберите новый класс:",
        reply_markup=classes_kb(f"chcls2:{cid}", f"ch:{cid}", "⬅️ Отмена"),
    )
    await query.answer()


@router.callback_query(F.data.startswith("chcls2:"))
async def ch_cls_save(query: CallbackQuery) -> None:
    _, cid, cls = query.data.split(":")
    cid = int(cid)
    await update_character_class(cid, cls)
    ch = await get_character(cid)
    if ch is None:
        await query.answer("Персонаж не найден", show_alert=True)
        return
    text, mk = char_menu(ch)
    await query.message.edit_text(f"✅ Класс изменён.\n\n{text}", reply_markup=mk)
    await query.answer()


@router.callback_query(F.data.startswith("chraid:"))
async def ch_raid_menu(query: CallbackQuery) -> None:
    cid = int(query.data.split(":", 1)[1])
    await query.message.edit_text(
        "🎯 Для какого рейда этот персонаж?",
        reply_markup=raids_kb(f"chraid2:{cid}", f"ch:{cid}", "⬅️ Отмена"),
    )
    await query.answer()


@router.callback_query(F.data.startswith("chraid2:"))
async def ch_raid_save(query: CallbackQuery) -> None:
    _, cid, raid = query.data.split(":")
    cid = int(cid)
    await update_character_raid(cid, raid)
    ch = await get_character(cid)
    if ch is None:
        await query.answer("Персонаж не найден", show_alert=True)
        return
    text, mk = char_menu(ch)
    await query.message.edit_text(f"✅ Рейд изменён.\n\n{text}", reply_markup=mk)
    await query.answer()


@router.callback_query(F.data.startswith("chlvl:"))
async def ch_lvl(query: CallbackQuery, state: FSMContext) -> None:
    cid = int(query.data.split(":", 1)[1])
    await state.set_state(EditPlayer.char_level)
    await state.update_data(char_id=cid)
    await query.message.edit_text(
        "🔢 Введите новый уровень цифрами:",
        reply_markup=single_back_kb(f"ch:{cid}"),
    )
    await query.answer()


@router.message(EditPlayer.char_level, F.text)
async def ch_lvl_save(message: Message, state: FSMContext) -> None:
    text = message.text.strip()
    if not text.isdigit() or not 1 <= int(text) <= 99:
        await message.answer("⚠️ Уровень — это число от 1 до 99. Введите ещё раз:")
        return
    data = await state.get_data()
    cid = data["char_id"]
    await update_character_level(cid, int(text))
    await state.clear()
    ch = await get_character(cid)
    if ch is None:
        await message.answer("⚠️ Персонаж не найден")
        return
    menu_text, mk = char_menu(ch)
    await message.answer(f"✅ Уровень обновлён: {ch['class']} lvl {ch['level']}\n\n{menu_text}", reply_markup=mk)


@router.callback_query(F.data.startswith("chdel:"))
async def ch_delete(query: CallbackQuery) -> None:
    cid = int(query.data.split(":", 1)[1])
    ch = await get_character(cid)
    if ch is None:
        await query.answer("Персонаж не найден", show_alert=True)
        return
    pid = ch["player_id"]
    await delete_character(cid)
    p = await get_player(pid)
    if p is None:
        await query.answer("Игрок не найден", show_alert=True)
        return
    text, mk = player_menu(p)
    await query.message.edit_text(
        f"🗑 Персонаж {ch['class']} lvl {ch['level']} удалён.\n\n{text}", reply_markup=mk
    )
    await query.answer()


# ------------------------------------------------------------ игрок

@router.callback_query(F.data.startswith("pladd:"))
async def pl_add(query: CallbackQuery) -> None:
    pid = int(query.data.split(":", 1)[1])
    await query.message.edit_text(
        "Выберите класс нового персонажа:",
        reply_markup=classes_kb(f"pladd2:{pid}", f"back:player:{pid}", "⬅️ Отмена"),
    )
    await query.answer()


@router.callback_query(F.data.startswith("pladd2:"))
async def pl_add_cls(query: CallbackQuery, state: FSMContext) -> None:
    _, pid, cls = query.data.split(":")
    pid = int(pid)
    await state.set_state(EditPlayer.pladd_raid)
    await state.update_data(player_id=pid, cls=cls)
    await query.message.edit_text(
        f"🎯 Для какого рейда персонаж ({cls})?",
        reply_markup=raids_kb(f"pladd3:{pid}", f"back:player:{pid}", "⬅️ Отмена"),
    )
    await query.answer()


@router.callback_query(F.data.startswith("pladd3:"))
async def pl_add_raid(query: CallbackQuery, state: FSMContext) -> None:
    _, pid, raid = query.data.split(":")
    pid = int(pid)
    await state.set_state(EditPlayer.pladd_level)
    await state.update_data(player_id=pid, raid=raid)
    await query.message.edit_text(
        f"🔢 Введите уровень персонажа ({raid_label(raid)}) цифрами:",
        reply_markup=single_back_kb(f"back:player:{pid}"),
    )
    await query.answer()


@router.message(EditPlayer.pladd_level, F.text)
async def pl_add_lvl_save(message: Message, state: FSMContext) -> None:
    text = message.text.strip()
    if not text.isdigit() or not 1 <= int(text) <= 99:
        await message.answer("⚠️ Уровень — это число от 1 до 99. Введите ещё раз:")
        return
    data = await state.get_data()
    pid = data["player_id"]
    cls = data["cls"]
    raid = data["raid"]
    await add_character(pid, cls, int(text), raid)
    await state.clear()
    p = await get_player(pid)
    if p is None:
        await message.answer("⚠️ Игрок не найден")
        return
    menu_text, mk = player_menu(p)
    await message.answer(
        f"✅ Персонаж {cls} ({raid_label(raid)}) lvl {int(text)} добавлен игроку {p['nickname']}.\n\n{menu_text}",
        reply_markup=mk,
    )


@router.callback_query(F.data.startswith("plren:"))
async def pl_rename(query: CallbackQuery, state: FSMContext) -> None:
    pid = int(query.data.split(":", 1)[1])
    await state.set_state(EditPlayer.rename)
    await state.update_data(player_id=pid)
    await query.message.edit_text(
        "✏️ Введите новый никнейм:", reply_markup=single_back_kb(f"back:player:{pid}")
    )
    await query.answer()


@router.message(EditPlayer.rename, F.text)
async def pl_rename_save(message: Message, state: FSMContext) -> None:
    new_nick = message.text.strip()[:32]
    if not new_nick:
        await message.answer("⚠️ Никнейм не может быть пустым. Введите ещё раз:")
        return
    data = await state.get_data()
    pid = data["player_id"]
    if not await rename_player(pid, new_nick):
        await message.answer("⚠️ Такой никнейм уже есть в базе. Введите другой:")
        return
    await state.clear()
    p = await get_player(pid)
    if p is None:
        await message.answer("⚠️ Игрок не найден")
        return
    menu_text, mk = player_menu(p)
    await message.answer(f"✅ Никнейм изменён на «{p['nickname']}».\n\n{menu_text}", reply_markup=mk)


@router.callback_query(F.data.startswith("pldel:"))
async def pl_delete(query: CallbackQuery, state: FSMContext) -> None:
    pid = int(query.data.split(":", 1)[1])
    p = await get_player(pid)
    await delete_player(pid)
    await state.clear()
    nick = p["nickname"] if p else "?"
    players = await list_players()
    if not players:
        await query.message.edit_text(
            f"🗑 Игрок «{nick}» удалён вместе со всеми персонажами.\nБаза пуста.",
            reply_markup=single_back_kb("back:main", "⬅️ Назад в главное меню"),
        )
    else:
        text, mk = players_menu(players)
        await query.message.edit_text(
            f"🗑 Игрок «{nick}» удалён вместе со всеми персонажами.\n\n{text}", reply_markup=mk
        )
    await query.answer()
