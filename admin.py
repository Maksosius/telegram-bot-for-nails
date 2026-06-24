from __future__ import annotations

from datetime import timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import Settings
from database import Database
from keyboards import admin_menu_keyboard, release_slots_keyboard, success_actions_keyboard, waiting_payment_keyboard
from payments import build_success_text
from states import AdminBlockSlotStates
from utils import (
    APPOINTMENT_STATUS_LABELS,
    PAYMENT_STATUS_LABELS,
    chunk_text,
    format_display_date,
    format_storage_date,
    parse_user_date,
    safe_telegram_username,
    today_in_timezone,
)


router = Router(name="admin")


def is_master(user_id: int, settings: Settings) -> bool:
    return user_id == settings.master_telegram_id


async def deny_if_not_master(callback: CallbackQuery, settings: Settings) -> bool:
    if is_master(callback.from_user.id, settings):
        return False
    await callback.answer("У вас нет доступа к админ-панели.", show_alert=True)
    return True


def format_appointment_for_admin(appointment: dict) -> str:
    return (
        f"Дата: {format_display_date(appointment['date'])}\n"
        f"Время: {appointment['time']}\n"
        f"ФИО: {appointment['full_name']}\n"
        f"Телефон: {appointment['phone']}\n"
        f"Telegram: {safe_telegram_username(appointment.get('telegram_username'))}\n"
        f"Оплата: {PAYMENT_STATUS_LABELS.get(appointment['payment_status'], appointment['payment_status'])}\n"
        f"Статус: {APPOINTMENT_STATUS_LABELS.get(appointment['appointment_status'], appointment['appointment_status'])}"
    )


async def send_admin_appointments(message: Message, appointments: list[dict], empty_text: str) -> None:
    if not appointments:
        await message.answer(empty_text)
        return

    chunks = chunk_text([format_appointment_for_admin(appointment) for appointment in appointments])
    for chunk in chunks:
        await message.answer(chunk)


@router.message(Command("admin"))
async def handle_admin_command(message: Message, settings: Settings) -> None:
    if not is_master(message.from_user.id, settings):
        await message.answer("У вас нет доступа к админ-панели.")
        return

    await message.answer("Админ-панель мастера:", reply_markup=admin_menu_keyboard().as_markup())


@router.callback_query(F.data == "admin:all")
async def handle_all_appointments(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    if await deny_if_not_master(callback, settings):
        return
    today = format_storage_date(today_in_timezone(settings.timezone))
    appointments = db.get_future_appointments(date_from=today)
    await send_admin_appointments(callback.message, appointments, "Будущих записей пока нет.")
    await callback.answer()


@router.callback_query(F.data == "admin:today")
async def handle_today_appointments(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    if await deny_if_not_master(callback, settings):
        return
    today = format_storage_date(today_in_timezone(settings.timezone))
    appointments = db.get_future_appointments(date_from=today, date_to=today)
    await send_admin_appointments(callback.message, appointments, "На сегодня записей нет.")
    await callback.answer()


@router.callback_query(F.data == "admin:week")
async def handle_week_appointments(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    if await deny_if_not_master(callback, settings):
        return
    today = today_in_timezone(settings.timezone)
    end_of_week = today + timedelta(days=7)
    appointments = db.get_future_appointments(
        date_from=format_storage_date(today),
        date_to=format_storage_date(end_of_week),
    )
    await send_admin_appointments(callback.message, appointments, "На ближайшую неделю записей нет.")
    await callback.answer()


@router.callback_query(F.data == "admin:block_add")
async def handle_admin_add_block(callback: CallbackQuery, settings: Settings, state: FSMContext) -> None:
    if await deny_if_not_master(callback, settings):
        return
    await state.set_state(AdminBlockSlotStates.waiting_for_date)
    await callback.message.answer("Введите дату блокировки в формате ДД.ММ.ГГГГ или YYYY-MM-DD:")
    await callback.answer()


@router.message(AdminBlockSlotStates.waiting_for_date)
async def admin_block_date(message: Message, state: FSMContext, settings: Settings) -> None:
    if not message.text:
        await message.answer("Пожалуйста, отправьте дату текстом.")
        return

    booking_date = parse_user_date(message.text)
    if not booking_date:
        await message.answer("Не удалось распознать дату. Попробуйте снова.")
        return

    if booking_date < today_in_timezone(settings.timezone):
        await message.answer("Нельзя заблокировать дату в прошлом. Укажите другую дату.")
        return

    await state.update_data(block_date=format_storage_date(booking_date))
    await state.set_state(AdminBlockSlotStates.waiting_for_time)
    await message.answer("Введите время слота. Доступные варианты: 08:00, 10:00, 12:00, 14:00, 16:00, 18:00, 20:00.")


@router.message(AdminBlockSlotStates.waiting_for_time)
async def admin_block_time(message: Message, state: FSMContext, settings: Settings) -> None:
    if not message.text:
        await message.answer("Пожалуйста, отправьте время текстом.")
        return

    time_value = message.text.strip()
    if time_value not in settings.workday_slots:
        await message.answer("Такого слота нет в расписании. Введите одно из разрешенных значений.")
        return

    await state.update_data(block_time=time_value)
    await state.set_state(AdminBlockSlotStates.waiting_for_reason)
    await message.answer("Укажите причину блокировки или отправьте `-`, если причина не нужна.")


@router.message(AdminBlockSlotStates.waiting_for_reason)
async def admin_block_reason(message: Message, state: FSMContext, db: Database) -> None:
    if not message.text:
        await message.answer("Пожалуйста, отправьте причину текстом или символ `-`.")
        return

    data = await state.get_data()
    reason = None if message.text.strip() == "-" else message.text.strip()
    added = db.add_blocked_slot(data["block_date"], data["block_time"], reason)

    if not added:
        await message.answer("Не удалось заблокировать слот. Возможно, он уже занят или заблокирован.")
        return

    await state.clear()
    await message.answer(
        "Слот заблокирован.\n\n"
        f"Дата: {format_display_date(data['block_date'])}\n"
        f"Время: {data['block_time']}"
    )


@router.callback_query(F.data == "admin:release")
async def handle_admin_release_slots(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    if await deny_if_not_master(callback, settings):
        return
    blocked_slots = db.list_blocked_slots(format_storage_date(today_in_timezone(settings.timezone)))
    if not blocked_slots:
        await callback.message.answer("Активных заблокированных слотов нет.")
        await callback.answer()
        return

    await callback.message.answer(
        "Выберите слот, который нужно освободить:",
        reply_markup=release_slots_keyboard(blocked_slots).as_markup(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:release_slot:"))
async def handle_release_slot(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    if await deny_if_not_master(callback, settings):
        return
    slot_id = int(callback.data.rsplit(":", maxsplit=1)[1])
    if not db.remove_blocked_slot(slot_id):
        await callback.answer("Не удалось освободить слот.", show_alert=True)
        return

    await callback.message.answer("Слот освобожден и снова доступен для записи.")
    await callback.answer("Готово.")


@router.callback_query(F.data == "admin:payments")
async def handle_admin_payments(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    if await deny_if_not_master(callback, settings):
        return

    appointments = db.get_future_appointments(
        date_from=format_storage_date(today_in_timezone(settings.timezone)),
        payment_statuses=("waiting_payment_confirmation",),
    )
    if not appointments:
        await callback.message.answer("Нет записей, ожидающих подтверждения оплаты.")
        await callback.answer()
        return

    await callback.message.answer(
        "Записи, ожидающие подтверждения оплаты:",
        reply_markup=waiting_payment_keyboard(appointments).as_markup(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:pay_confirm:"))
async def handle_admin_payment_confirmation(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    if await deny_if_not_master(callback, settings):
        return

    appointment_id = int(callback.data.rsplit(":", maxsplit=1)[1])
    updated = db.confirm_appointment_payment(appointment_id)
    appointment = db.get_appointment_by_id(appointment_id)

    if not updated or not appointment:
        await callback.answer("Не удалось подтвердить оплату.", show_alert=True)
        return

    await callback.message.answer("Оплата подтверждена.")
    await callback.bot.send_message(
        appointment["user_telegram_id"],
        build_success_text(appointment, settings),
        reply_markup=success_actions_keyboard(appointment["id"]).as_markup(),
    )
    await callback.answer("Оплата подтверждена.")


@router.callback_query(F.data.startswith("master:confirm:"))
async def handle_master_confirm(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    if await deny_if_not_master(callback, settings):
        return

    appointment_id = int(callback.data.rsplit(":", maxsplit=1)[1])
    updated = db.confirm_appointment_by_master(appointment_id)
    appointment = db.get_appointment_by_id(appointment_id)

    if not updated or not appointment:
        await callback.answer("Запись уже неактуальна.", show_alert=True)
        return

    await callback.bot.send_message(
        appointment["user_telegram_id"],
        build_success_text(appointment, settings),
        reply_markup=success_actions_keyboard(appointment["id"]).as_markup(),
    )
    await callback.answer("Запись подтверждена.")


@router.callback_query(F.data.startswith("master:cancel:"))
async def handle_master_cancel(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    if await deny_if_not_master(callback, settings):
        return

    appointment_id = int(callback.data.rsplit(":", maxsplit=1)[1])
    appointment = db.get_appointment_by_id(appointment_id)
    if not appointment:
        await callback.answer("Запись не найдена.", show_alert=True)
        return

    db.cancel_appointment(appointment_id)
    await callback.bot.send_message(
        appointment["user_telegram_id"],
        "❌ К сожалению, запись была отменена мастером. Пожалуйста, выберите другой слот или свяжитесь с мастером.",
    )
    await callback.answer("Запись отменена.")


@router.callback_query(F.data.startswith("master:contact:"))
async def handle_master_contact(callback: CallbackQuery, db: Database, settings: Settings) -> None:
    if await deny_if_not_master(callback, settings):
        return

    appointment_id = int(callback.data.rsplit(":", maxsplit=1)[1])
    appointment = db.get_appointment_by_id(appointment_id)
    if not appointment:
        await callback.answer("Запись не найдена.", show_alert=True)
        return

    await callback.message.answer(
        "Контакты клиента:\n\n"
        f"ФИО: {appointment['full_name']}\n"
        f"Телефон: {appointment['phone']}\n"
        f"Telegram: {safe_telegram_username(appointment.get('telegram_username'))}"
    )
    await callback.answer()
