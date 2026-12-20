from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from config import raid_label
from composition import format_slots, parse_slots
from database import (
    add_composition,
    delete_composition,
    get_composition,
    list_compositions,
    rename_composition,
    update_composition_slots,
)
from keyboards import single_back_kb
from states import AddComposition, CompEdit, RaidFlow
from ui import safe_edit

router = Router(name="compositions")

EXAMPLE = "4 мистик 3 сап 2 танк/вариор/лук 6 вариор/лук"
HINT = (
    "Формат: «количество класс» через пробел. Через «/» — классы-замены "
    "в порядке приоритета (основной класс — первый).\n"
    "Порядок в тексте = порядок заполнения слотов при подборе.\n\n"
    f"Пример:\n{EXAMPLE}"
)


async def next_auto_name() -> str:
    comps = await list_compositions()
    names = {c["name"].lower() for c in comps}
    i = 1
    while f"состав {i}" in names:
        i += 1
    return f"Состав {i}"


# ------------------------------------------------------------ экран составов рейда

async def comps_screen_payload(state: FSMContext):
    data = await state.get_data()
    raid = raid_label(data.get("raid", ""))
    raid_key = data.get("raid", "")
    counts = data.get("counts", {})
    comps = await list_compositions()
    b = InlineKeyboardBuilder()
    if comps:
        for c in comps:
            n = counts.get(str(c["id"]), 0)
            label = f"{c['name']} ×{n}" if n else f"✖ {c['name']}"
            b.button(text=label, callback_data=f"tc:{c['id']}")
        b.adjust(1)
    b.button(text="➕ Добавить состав", callback_data="comp:add")
    b.button(text="✏️ Изменить составы", callback_data="comp:editmenu")
    b.button(text="✅ Собрать", callback_data=f"raid:build:{raid_key}")
    b.button(text="⬅️ Назад", callback_data=f"back:raidplayers:{raid_key}")
    b.adjust(2)
    total = sum(counts.values())
    text = (
        f"🎯 Рейд: {raid}\n\n"
        "Нажимайте на состав, чтобы добавить ещё одну пати (×1 → ×2 → ×3 → выкл).\n"
        f"Выбрано пати: {total}\n\n"
        "💡 Новый состав можно просто прислать сообщением, например:\n"
        f"{EXAMPLE}"
    )
    return text, b.as_markup()


async def render_comps_screen(target, state: FSMContext) -> None:
    text, mk = await comps_screen_payload(state)
    await safe_edit(target, text, mk)
    await state.update_data(comps_msg_id=target.message_id)


async def refresh_comps_screen(message: Message, state: FSMContext) -> None:
    """Обновляет экран составов, правя только сообщения самого бота."""
    text, mk = await comps_screen_payload(state)
    mid = (await state.get_data()).get("comps_msg_id")
    if mid is not None:
        try:
            await message.bot.edit_message_text(
                text, chat_id=message.chat.id, message_id=mid, reply_markup=mk
            )
            return
        except TelegramBadRequest:
            pass
    sent = await message.answer(text, reply_markup=mk)
    await state.update_data(comps_msg_id=sent.message_id)


@router.callback_query(F.data == "back:comps")
async def back_comps(query: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(RaidFlow.compositions)
    await render_comps_screen(query.message, state)
    await query.answer()


@router.callback_query(F.data.startswith("tc:"))
async def toggle_comp_count(query: CallbackQuery, state: FSMContext) -> None:
    cid = query.data.split(":", 1)[1]
    data = await state.get_data()
    counts = data.get("counts", {})
    counts[cid] = (int(counts.get(cid, 0)) + 1) % 4
    await state.update_data(counts=counts)
    await render_comps_screen(query.message, state)
    await query.answer()


# ------------------------------------------------------------ создание состава текстом

@router.message(RaidFlow.compositions, F.text)
async def comp_from_text(message: Message, state: FSMContext) -> None:
    try:
        slots = parse_slots(message.text)
    except ValueError as e:
        await message.answer(f"⚠️ {e}\n\n{HINT}")
        return
    name = await next_auto_name()
    if not await add_composition(name, slots):
        await message.answer("⚠️ Не удалось создать состав. Попробуйте ещё раз.")
        return
    await message.answer(f"✅ Создан состав «{name}»: {format_slots(slots)}")
    await refresh_comps_screen(message, state)


# ------------------------------------------------------------ добавление через меню

@router.callback_query(F.data == "comp:add")
async def comp_add(query: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddComposition.name)
    await query.message.edit_text(
        "➕ Новый состав\nВведите название (или сразу слоты — название создастся автоматически):",
        reply_markup=single_back_kb("back:comps", "⬅️ Назад"),
    )
    await query.answer()


@router.message(AddComposition.name, F.text)
async def comp_add_name(message: Message, state: FSMContext) -> None:
    text = message.text.strip()
    if not text:
        await message.answer("⚠️ Название не может быть пустым. Введите ещё раз:")
        return
    # если ввели сразу слоты — создаём состав с автоназванием
    try:
        slots = parse_slots(text)
    except ValueError:
        slots = None
    if slots is not None:
        name = await next_auto_name()
        if await add_composition(name, slots):
            await state.set_state(RaidFlow.compositions)
            await message.answer(f"✅ Создан состав «{name}»: {format_slots(slots)}")
            await refresh_comps_screen(message, state)
        else:
            await message.answer("⚠️ Не удалось создать состав. Попробуйте ещё раз.")
        return
    name = text[:32]
    await state.update_data(comp_name=name)
    await state.set_state(AddComposition.slots)
    await message.answer(
        f"Название: «{name}»\n\n{HINT}\n\nВведите слоты состава:",
        reply_markup=single_back_kb("back:comps", "⬅️ Назад"),
    )


@router.message(AddComposition.slots, F.text)
async def comp_add_slots(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    name = data["comp_name"]
    try:
        slots = parse_slots(message.text)
    except ValueError as e:
        await message.answer(f"⚠️ {e}\n\n{HINT}\nПопробуйте ещё раз:")
        return
    if not await add_composition(name, slots):
        await message.answer(
            f"⚠️ Состав с названием «{name}» уже существует. Введите другое название:",
            reply_markup=single_back_kb("back:comps", "⬅️ Назад"),
        )
        await state.set_state(AddComposition.name)
        return
    await state.set_state(RaidFlow.compositions)
    await message.answer(f"✅ Состав «{name}» добавлен: {format_slots(slots)}")
    await refresh_comps_screen(message, state)


# ------------------------------------------------------------ редактирование состава

@router.callback_query(F.data == "comp:editmenu")
async def comp_editmenu(query: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(RaidFlow.compositions)
    await render_editmenu(query.message)
    await query.answer()


async def render_editmenu(target, prefix: str = "") -> None:
    comps = await list_compositions()
    b = InlineKeyboardBuilder()
    for c in comps:
        b.button(text=f"✏️ {c['name']}", callback_data=f"comp:edit:{c['id']}")
    b.adjust(1)
    b.button(text="➕ Добавить состав", callback_data="comp:add")
    b.button(text="⬅️ Назад", callback_data="back:comps")
    b.adjust(2)
    body = "✏️ Выберите состав для изменения:" if comps else "Составов нет. Добавьте новый:"
    await safe_edit(target, f"{prefix}{body}", b.as_markup())


async def render_comp_one(target, cid: int, prefix: str = "") -> None:
    c = await get_composition(cid)
    if c is None:
        await safe_edit(target, "⚠️ Состав не найден")
        return
    b = InlineKeyboardBuilder()
    b.button(text="✏️ Переименовать", callback_data=f"comp:ren:{cid}")
    b.button(text="📝 Изменить слоты", callback_data=f"comp:slots:{cid}")
    b.button(text="🗑 Удалить состав", callback_data=f"comp:del:{cid}")
    b.button(text="⬅️ Назад", callback_data="comp:editmenu")
    b.adjust(1)
    await safe_edit(
        target,
        f"{prefix}⚙️ Состав «{c['name']}»\nСлоты: {format_slots(c['slots'])}",
        b.as_markup(),
    )


@router.callback_query(F.data.startswith("comp:edit:"))
async def comp_edit_one(query: CallbackQuery, state: FSMContext) -> None:
    cid = int(query.data.rsplit(":", 1)[1])
    await render_comp_one(query.message, cid)
    await query.answer()


@router.callback_query(F.data.startswith("comp:ren:"))
async def comp_ren(query: CallbackQuery, state: FSMContext) -> None:
    cid = int(query.data.rsplit(":", 1)[1])
    c = await get_composition(cid)
    if c is None:
        await query.answer("Состав не найден", show_alert=True)
        return
    await state.set_state(CompEdit.rename)
    await state.update_data(comp_id=cid)
    await query.message.edit_text(
        f"✏️ Новое название для «{c['name']}»:",
        reply_markup=single_back_kb(f"comp:edit:{cid}"),
    )
    await query.answer()


@router.message(CompEdit.rename, F.text)
async def comp_ren_save(message: Message, state: FSMContext) -> None:
    name = message.text.strip()[:32]
    if not name:
        await message.answer("⚠️ Название не может быть пустым. Введите ещё раз:")
        return
    data = await state.get_data()
    cid = data["comp_id"]
    if not await rename_composition(cid, name):
        await message.answer("⚠️ Состав с таким названием уже есть. Введите другое:")
        return
    await state.clear()
    sent = await message.answer("⏳")
    await render_comp_one(sent, cid, prefix=f"✅ Состав переименован в «{name}».\n\n")


@router.callback_query(F.data.startswith("comp:slots:"))
async def comp_slots(query: CallbackQuery, state: FSMContext) -> None:
    cid = int(query.data.rsplit(":", 1)[1])
    c = await get_composition(cid)
    if c is None:
        await query.answer("Состав не найден", show_alert=True)
        return
    await state.set_state(CompEdit.slots)
    await state.update_data(comp_id=cid)
    await query.message.edit_text(
        f"📝 Текущие слоты: {format_slots(c['slots'])}\n\n{HINT}\n\nВведите новый состав слотов:",
        reply_markup=single_back_kb(f"comp:edit:{cid}"),
    )
    await query.answer()


@router.message(CompEdit.slots, F.text)
async def comp_slots_save(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    cid = data["comp_id"]
    try:
        slots = parse_slots(message.text)
    except ValueError as e:
        await message.answer(f"⚠️ {e}\n\n{HINT}\nПопробуйте ещё раз:")
        return
    await update_composition_slots(cid, slots)
    await state.clear()
    sent = await message.answer("⏳")
    await render_comp_one(sent, cid, prefix="✅ Слоты обновлены.\n\n")


@router.callback_query(F.data.startswith("comp:del:"))
async def comp_del(query: CallbackQuery, state: FSMContext) -> None:
    cid = int(query.data.rsplit(":", 1)[1])
    c = await get_composition(cid)
    if c is None:
        await query.answer("Состав не найден", show_alert=True)
        return
    b = InlineKeyboardBuilder()
    b.button(text="Да, удалить", callback_data=f"comp:delok:{cid}")
    b.button(text="❌ Отмена", callback_data=f"comp:edit:{cid}")
    b.adjust(1)
    await query.message.edit_text(f"🗑 Точно удалить состав «{c['name']}»?", reply_markup=b.as_markup())
    await query.answer()


@router.callback_query(F.data.startswith("comp:delok:"))
async def comp_del_ok(query: CallbackQuery, state: FSMContext) -> None:
    cid = int(query.data.rsplit(":", 1)[1])
    c = await get_composition(cid)
    await delete_composition(cid)
    data = await state.get_data()
    counts = data.get("counts", {})
    counts.pop(str(cid), None)
    await state.update_data(counts=counts)
    name = c["name"] if c else "?"
    await render_editmenu(query.message, prefix=f"🗑 Состав «{name}» удалён.\n\n")
    await query.answer()


# ------------------------------------------------------------ команда составом откуда угодно

@router.message(F.text)
async def composition_command(message: Message) -> None:
    text = message.text.strip()
    if not any(ch.isdigit() for ch in text):
        return  # не похоже на состав — не мешаем
    try:
        slots = parse_slots(text)
    except ValueError:
        return
    name = await next_auto_name()
    if await add_composition(name, slots):
        await message.answer(f"✅ Создан состав «{name}»: {format_slots(slots)}")
