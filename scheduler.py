from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import Settings
from database import Database
from utils import appointment_datetime, build_reminder_phrase, format_display_date, now_in_timezone


def setup_scheduler(bot, db: Database, settings: Settings) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=settings.timezone_name)

    async def send_due_reminders() -> None:
        now_value = now_in_timezone(settings.timezone)
        due_appointments = db.list_due_reminders(now_value, settings.timezone)

        for appointment in due_appointments:
            appointment_dt = appointment_datetime(appointment["date"], appointment["time"], settings.timezone)
            phrase = build_reminder_phrase(appointment_dt, now_value)
            try:
                await bot.send_message(
                    chat_id=appointment["user_telegram_id"],
                    text=(
                        "⏰ Напоминание о записи!\n\n"
                        f"Вы записаны к мастеру маникюра {phrase}:\n\n"
                        f"Дата: {format_display_date(appointment['date'])}\n"
                        f"Время: {appointment['time']}\n"
                        f"Контакт мастера: {settings.master_contact}"
                    ),
                )
                db.mark_reminder_sent(appointment["id"])
            except Exception:
                logging.exception("Не удалось отправить напоминание по записи %s", appointment["id"])

    async def cleanup_expired_drafts() -> None:
        try:
            cancelled_count = db.cleanup_expired_pending_appointments(now_in_timezone(settings.timezone).isoformat())
            if cancelled_count:
                logging.info("Очистка просроченных черновиков записей: %s", cancelled_count)
        except Exception:
            logging.exception("Ошибка при очистке просроченных записей")

    scheduler.add_job(send_due_reminders, "interval", minutes=1, id="send_due_reminders", replace_existing=True)
    scheduler.add_job(cleanup_expired_drafts, "interval", minutes=1, id="cleanup_expired_drafts", replace_existing=True)
    return scheduler
