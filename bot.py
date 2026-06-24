from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand, ErrorEvent

import admin
from config import load_settings
from database import Database
from handlers import cancel, portfolio, price, reminders, schedule, start
from payments import router as payments_router
from scheduler import setup_scheduler


async def set_bot_commands(bot: Bot) -> None:
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Открыть главное меню"),
            BotCommand(command="admin", description="Админ-панель мастера"),
        ]
    )


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    settings = load_settings()
    db = Database(settings.database_path)
    db.init()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    dp.include_router(start.router)
    dp.include_router(schedule.router)
    dp.include_router(price.router)
    dp.include_router(portfolio.router)
    dp.include_router(reminders.router)
    dp.include_router(cancel.router)
    dp.include_router(payments_router)
    dp.include_router(admin.router)

    @dp.error()
    async def handle_errors(event: ErrorEvent) -> bool:
        logging.exception("Необработанная ошибка", exc_info=event.exception)
        update = event.update
        try:
            if update.message:
                await update.message.answer("Произошла ошибка. Попробуйте еще раз чуть позже.")
            elif update.callback_query:
                await update.callback_query.message.answer(
                    "Произошла ошибка. Попробуйте еще раз чуть позже."
                )
                await update.callback_query.answer()
        except Exception:
            logging.exception("Не удалось отправить сообщение об ошибке пользователю")
        return True

    scheduler = setup_scheduler(bot, db, settings)
    scheduler.start()

    await set_bot_commands(bot)
    try:
        await dp.start_polling(bot, settings=settings, db=db)
    finally:
        scheduler.shutdown(wait=False)
        db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
