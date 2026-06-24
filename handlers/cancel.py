from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery

from config import Settings
from database import Database
from keyboards import cancellation_confirmation_keyboard
from utils import format_display_date


router = Router(name="cancel")


@router.callback_query(F.data.startswith("cancel:request:"))
async def request_cancellation(callback: CallbackQuery, db: Database) -> None:
    appointment_id = int(callback.data.rsplit(":", maxsplit=1)[1])
    appointment = db.get_appointment_by_id(appointment_id)

    if not appointment or appointment["appointment_status"] == "cancelled":
        await callback.answer("Запись уже отменена или не найдена.", show_alert=True)
        return
    if appointment["user_telegram_id"] != callback.from_user.id:
        await callback.answer("Вы не можете отменить чужую запись.", show_alert=True)
        return

    await callback.message.answer(
        "Вы уверены, что хотите отменить запись?\n\n"
        f"Дата: {format_display_date(appointment['date'])}\n"
        f"Время: {appointment['time']}",
        reply_markup=cancellation_confirmation_keyboard(appointment_id).as_markup(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cancel:keep:"))
async def keep_appointment(callback: CallbackQuery) -> None:
    await callback.message.edit_reply_markup()
    await callback.message.answer("Запись сохранена.")
    await callback.answer()


@router.callback_query(F.data.startswith("cancel:confirm:"))
async def confirm_cancellation(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    appointment_id = int(callback.data.rsplit(":", maxsplit=1)[1])
    appointment = db.get_appointment_by_id(appointment_id)

    if not appointment:
        await callback.answer("Запись не найдена.", show_alert=True)
        return
    if appointment["user_telegram_id"] != callback.from_user.id:
        await callback.answer("Вы не можете отменить чужую запись.", show_alert=True)
        return

    db.cancel_appointment(appointment_id)
    await callback.message.edit_reply_markup()
    await callback.message.answer("Запись отменена. Слот снова доступен для бронирования.")

    try:
        await callback.bot.send_message(
            chat_id=settings.master_telegram_id,
            text=(
                "❌ Клиент отменил запись.\n\n"
                f"Дата: {format_display_date(appointment['date'])}\n"
                f"Время: {appointment['time']}\n"
                f"ФИО: {appointment['full_name']}\n"
                f"Телефон: {appointment['phone']}"
            ),
        )
    except Exception:
        pass

    await callback.answer("Запись отменена.")
