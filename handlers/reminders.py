from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from config import Settings
from database import Database
from keyboards import BTN_REMINDER, reminder_options_keyboard
from utils import format_display_date, now_in_timezone, reminder_label


router = Router(name="reminders")


@router.message(F.text == BTN_REMINDER)
async def handle_reminders_menu(message: Message, db: Database, settings: Settings) -> None:
    now_value = now_in_timezone(settings.timezone)
    appointment = db.get_user_upcoming_appointment(
        message.from_user.id,
        date_from=now_value.strftime("%Y-%m-%d"),
        time_from=now_value.strftime("%H:%M"),
    )
    if not appointment:
        await message.answer("У вас пока нет активной записи. Сначала выберите дату и время.")
        return

    await message.answer(
        "Выберите, когда напомнить о записи:\n\n"
        f"Ближайшая запись: {format_display_date(appointment['date'])} в {appointment['time']}\n"
        f"Текущее напоминание: {reminder_label(appointment['reminder_time'])}",
        reply_markup=reminder_options_keyboard(appointment["id"]).as_markup(),
    )


@router.callback_query(F.data.startswith("reminder:set:"))
async def handle_set_reminder(callback: CallbackQuery, db: Database) -> None:
    _, _, appointment_id_raw, reminder_raw = callback.data.split(":")
    appointment_id = int(appointment_id_raw)
    reminder_hours = None if reminder_raw == "none" else int(reminder_raw)

    appointment = db.get_appointment_by_id(appointment_id)
    if not appointment or appointment["appointment_status"] == "cancelled":
        await callback.answer("Запись не найдена.", show_alert=True)
        return
    if appointment["user_telegram_id"] != callback.from_user.id:
        await callback.answer("Вы не можете менять напоминание для этой записи.", show_alert=True)
        return

    db.set_reminder(appointment_id, reminder_hours)
    await callback.message.answer(
        "Напоминание обновлено.\n\n"
        f"Дата: {format_display_date(appointment['date'])}\n"
        f"Время: {appointment['time']}\n"
        f"Новый режим: {reminder_label(reminder_hours)}"
    )
    await callback.answer("Напоминание сохранено.")
