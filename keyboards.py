from aiogram.utils.keyboard import InlineKeyboardBuilder

from config import CLASSES, RAIDS


def main_menu_kb():
    b = InlineKeyboardBuilder()
    b.button(text="⚔️ Рейд", callback_data="menu:raid")
    b.button(text="🛠 Редактировать игроков", callback_data="menu:edit")
    b.button(text="➕ Добавить игрока", callback_data="menu:add")
    b.adjust(1)
    return b.as_markup()


def classes_kb(prefix: str, back_data: str, back_text: str = "⬅️ Назад"):
    b = InlineKeyboardBuilder()
    for cls in CLASSES:
        b.button(text=cls.capitalize(), callback_data=f"{prefix}:{cls}")
    b.adjust(2)
    b.button(text=back_text, callback_data=back_data)
    return b.as_markup()


def raids_kb(prefix: str, back_data: str, back_text: str = "⬅️ Назад"):
    b = InlineKeyboardBuilder()
    for r in RAIDS:
        b.button(text=f"🎯 {r['label']}", callback_data=f"{prefix}:{r['key']}")
    b.adjust(2)
    b.button(text=back_text, callback_data=back_data)
    return b.as_markup()


def single_back_kb(callback_data: str, text: str = "⬅️ Отмена"):
    b = InlineKeyboardBuilder()
    b.button(text=text, callback_data=callback_data)
    b.adjust(1)
    return b.as_markup()
