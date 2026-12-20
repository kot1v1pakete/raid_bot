from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import raid_label
from database import add_character, get_or_create_player
from keyboards import classes_kb, raids_kb, single_back_kb
from states import AddPlayer

router = Router(name="add_player")


@router.callback_query(F.data == "menu:add")
async def menu_add(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AddPlayer.nickname)
    await query.message.edit_text(
        "✍️ Введите никнейм игрока:",
        reply_markup=single_back_kb("back:main", "⬅️ Назад в главное меню"),
    )
    await query.answer()


@router.message(AddPlayer.nickname, F.text)
async def got_nickname(message: Message, state: FSMContext) -> None:
    nick = message.text.strip()[:32]
    if not nick:
        await message.answer("⚠️ Никнейм не может быть пустым. Введите ещё раз:")
        return
    await state.update_data(nickname=nick)
    await state.set_state(AddPlayer.waiting_class)
    await message.answer(
        f"👤 Игрок: {nick}\nВыберите класс персонажа:",
        reply_markup=classes_kb("addp:cls", "back:main", "⬅️ Назад в главное меню"),
    )


@router.callback_query(AddPlayer.waiting_class, F.data.startswith("addp:cls:"))
async def got_class(query: CallbackQuery, state: FSMContext) -> None:
    cls = query.data.split(":", 2)[2]
    await state.update_data(cls=cls)
    await state.set_state(AddPlayer.waiting_raid)
    data = await state.get_data()
    await query.message.edit_text(
        f"👤 {data['nickname']} — {cls}\nДля какого рейда этот персонаж?",
        reply_markup=raids_kb("addp:raid", "back:main", "⬅️ Назад в главное меню"),
    )
    await query.answer()


@router.callback_query(AddPlayer.waiting_raid, F.data.startswith("addp:raid:"))
async def got_raid(query: CallbackQuery, state: FSMContext) -> None:
    raid = query.data.split(":", 2)[2]
    await state.update_data(raid=raid)
    await state.set_state(AddPlayer.waiting_level)
    data = await state.get_data()
    await query.message.edit_text(
        f"🔢 Введите уровень персонажа «{data['nickname']} — {data['cls']} "
        f"({raid_label(raid)})» цифрами:",
        reply_markup=single_back_kb("back:main", "⬅️ Назад в главное меню"),
    )
    await query.answer()


@router.message(AddPlayer.waiting_level, F.text)
async def got_level(message: Message, state: FSMContext) -> None:
    text = message.text.strip()
    if not text.isdigit() or not 1 <= int(text) <= 99:
        await message.answer("⚠️ Уровень — это число от 1 до 99. Введите ещё раз:")
        return
    level = int(text)
    data = await state.get_data()
    nick = data["nickname"]
    cls = data["cls"]
    raid = data["raid"]
    player = await get_or_create_player(nick)
    await add_character(player["id"], cls, level, raid)
    await state.set_state(AddPlayer.waiting_class)
    note = " (новый игрок)" if player["created"] else ""
    await message.answer(
        f"✅ Сохранено: {player['nickname']} — {cls} ({raid_label(raid)}) lvl {level}{note}\n\n"
        f"Можно сразу добавить ещё одного персонажа игрока «{player['nickname']}».\n"
        "Выберите класс:",
        reply_markup=classes_kb("addp:cls", "back:main", "⬅️ Назад в главное меню"),
    )


@router.message(AddPlayer.waiting_class, F.text)
async def wrong_input_class(message: Message) -> None:
    await message.answer("Пожалуйста, выберите класс кнопкой ниже.")


@router.message(AddPlayer.waiting_raid, F.text)
async def wrong_input_raid(message: Message) -> None:
    await message.answer("Пожалуйста, выберите рейд кнопкой ниже.")
