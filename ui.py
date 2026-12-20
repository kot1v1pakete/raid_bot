"""Вспомогательные функции интерфейса."""

from aiogram.exceptions import TelegramBadRequest


async def safe_edit(message, text: str, reply_markup=None) -> None:
    """edit_text, который не падает, если текст/клавиатура не изменились."""
    try:
        await message.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest as exc:
        msg = str(exc).lower()
        if "message is not modified" in msg or "query is too old" in msg:
            return
        raise
