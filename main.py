import asyncio
import logging

from aiogram import Bot, Dispatcher

from config import BOT_TOKEN
from database import DB_PATH, init_db
from handlers import router
from storage import SQLiteStorage


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    if not BOT_TOKEN:
        print(
            "❌ Токен не найден.\n"
            "Откройте файл .env в папке бота и впишите токен от @BotFather:\n"
            "BOT_TOKEN=123456789:AA...\n"
            "После этого запустите бота снова."
        )
        return
    await init_db()
    bot = Bot(token=BOT_TOKEN)
    # состояния сессий хранятся в базе — подбор переживает перезапуск бота
    dp = Dispatcher(storage=SQLiteStorage(str(DB_PATH)))
    dp.include_router(router)
    logging.info("Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
