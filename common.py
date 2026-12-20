from aiogram import Router, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from keyboards import main_menu_kb

router = Router(name="common")


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("🏠 Главное меню\nВыберите действие:", reply_markup=main_menu_kb())


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("🏠 Главное меню\nВыберите действие:", reply_markup=main_menu_kb())


@router.callback_query(F.data == "back:main")
async def back_main(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await query.message.edit_text("🏠 Главное меню\nВыберите действие:", reply_markup=main_menu_kb())
    await query.answer()
