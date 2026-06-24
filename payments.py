from __future__ import annotations

import logging
from datetime import datetime
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from config import Settings
from database import Database
from keyboards import manual_payment_keyboard, success_actions_keyboard
from utils import (
    APPOINTMENT_STATUS_LABELS,
    PAYMENT_STATUS_LABELS,
    format_display_date,
    safe_telegram_username,
)


router = Router(name="payments")


def build_booking_summary(data: dict) -> str:
    telegram_username = data.get("telegram_username") or data.get("username")
    return (
        "Проверьте данные записи:\n\n"
        f"Дата: {format_display_date(data['date'])}\n"
        f"Время: {data['time']}\n"
        f"ФИО: {escape(data['full_name'])}\n"
        f"Телефон: {escape(data['phone'])}\n"
        f"Telegram: {safe_telegram_username(telegram_username)}\n\n"
        "Для подтверждения записи необходимо внести предоплату."
    )


def build_success_text(appointment: dict, settings: Settings) -> str:
    return (
        "✅ Вы успешно записаны к мастеру маникюра!\n\n"
        f"Дата: {format_display_date(appointment['date'])}\n"
        f"Время: {appointment['time']}\n"
        f"Мастер: {escape(settings.master_name)}\n"
        f"Контакт мастера: {escape(settings.master_contact)}\n\n"
        "Спасибо за запись! Не забудьте прийти вовремя."
    )


def build_master_notification_text(appointment: dict) -> str:
    return (
        "💅 Новая запись!\n\n"
        f"Дата: {format_display_date(appointment['date'])}\n"
        f"Время: {appointment['time']}\n"
        f"ФИО клиента: {escape(appointment['full_name'])}\n"
        f"Телефон: {escape(appointment['phone'])}\n"
        f"Telegram: {safe_telegram_username(appointment.get('telegram_username'))}\n"
        f"Статус оплаты: {PAYMENT_STATUS_LABELS.get(appointment['payment_status'], appointment['payment_status'])}\n"
        f"Статус записи: {APPOINTMENT_STATUS_LABELS.get(appointment['appointment_status'], appointment['appointment_status'])}"
    )


async def send_payment_instructions(
    callback: CallbackQuery,
    appointment: dict,
    settings: Settings,
) -> None:
    if settings.telegram_payments_enabled:
        await callback.message.answer_invoice(
            title="Предоплата за запись к мастеру маникюра",
            description=(
                f"Предоплата {settings.prepayment_amount} ₽ за запись на "
                f"{format_display_date(appointment['date'])} в {appointment['time']}"
            ),
            payload=f"appointment:{appointment['id']}",
            provider_token=settings.payment_provider_token,
            currency=settings.payment_currency,
            prices=[LabeledPrice(label="Предоплата", amount=settings.prepayment_amount_minor_units)],
            need_name=False,
            need_phone_number=False,
            need_email=False,
            is_flexible=False,
        )
        await callback.message.answer(
            "Счет отправлен. После успешной оплаты бот автоматически подтвердит запись."
        )
        return

    await callback.message.answer(
        "Telegram Payments не настроены.\n\n"
        f"Для подтверждения записи переведите предоплату: {settings.prepayment_amount} ₽\n"
        f"Реквизиты: {escape(settings.payment_details)}\n\n"
        "После перевода нажмите кнопку ниже.",
        reply_markup=manual_payment_keyboard(appointment["id"]).as_markup(),
    )


async def notify_master_about_appointment(bot, appointment: dict, settings: Settings, reply_markup) -> None:
    try:
        await bot.send_message(
            chat_id=settings.master_telegram_id,
            text=build_master_notification_text(appointment),
            reply_markup=reply_markup,
        )
    except Exception:
        logging.exception("Не удалось отправить уведомление мастеру")


async def send_success_confirmation(target: Message | CallbackQuery, appointment: dict, settings: Settings) -> None:
    message = target.message if isinstance(target, CallbackQuery) else target
    await message.answer(
        build_success_text(appointment, settings),
        reply_markup=success_actions_keyboard(appointment["id"]).as_markup(),
    )


@router.pre_checkout_query()
async def process_pre_checkout_query(pre_checkout_query: PreCheckoutQuery, db: Database) -> None:
    payload = pre_checkout_query.invoice_payload
    if not payload.startswith("appointment:"):
        await pre_checkout_query.answer(ok=False, error_message="Некорректный платежный запрос.")
        return

    appointment_id = int(payload.split(":", maxsplit=1)[1])
    appointment = db.get_appointment_by_id(appointment_id)

    if not appointment or appointment["appointment_status"] == "cancelled":
        await pre_checkout_query.answer(
            ok=False,
            error_message="Эта запись больше недоступна. Пожалуйста, выберите другой слот.",
        )
        return
    if appointment.get("expires_at") and datetime.fromisoformat(appointment["expires_at"]) <= datetime.now().astimezone():
        db.cancel_appointment(appointment_id)
        await pre_checkout_query.answer(
            ok=False,
            error_message="Время на оплату истекло. Пожалуйста, выберите слот заново.",
        )
        return

    await pre_checkout_query.answer(ok=True)


@router.message(F.successful_payment)
async def handle_successful_payment(message: Message, db: Database, settings: Settings, state: FSMContext) -> None:
    payload = message.successful_payment.invoice_payload
    if not payload.startswith("appointment:"):
        await message.answer("Платеж получен, но не удалось определить запись. Напишите мастеру для проверки.")
        return

    appointment_id = int(payload.split(":", maxsplit=1)[1])
    appointment = db.get_appointment_by_id(appointment_id)
    if not appointment:
        await message.answer("Платеж получен, но запись не найдена. Напишите мастеру для проверки.")
        return
    if appointment.get("expires_at") and datetime.fromisoformat(appointment["expires_at"]) <= datetime.now().astimezone():
        db.cancel_appointment(appointment_id)
        await message.answer("Оплата поступила после истечения времени брони. Пожалуйста, свяжитесь с мастером.")
        return

    updated = db.confirm_appointment_payment(
        appointment_id,
        payment_reference=message.successful_payment.telegram_payment_charge_id,
    )
    appointment = db.get_appointment_by_id(appointment_id)

    if not updated or not appointment:
        await message.answer(
            "Оплата прошла, но запись уже недоступна. Свяжитесь с мастером для ручной проверки."
        )
        return

    await state.clear()
    await send_success_confirmation(message, appointment, settings)

    from keyboards import master_notification_keyboard

    await notify_master_about_appointment(
        message.bot,
        appointment,
        settings,
        master_notification_keyboard(appointment["id"]).as_markup(),
    )


@router.callback_query(F.data.startswith("payment:manual_paid:"))
async def handle_manual_paid_callback(
    callback: CallbackQuery,
    db: Database,
    settings: Settings,
    state: FSMContext,
) -> None:
    appointment_id = int(callback.data.rsplit(":", maxsplit=1)[1])
    appointment = db.get_appointment_by_id(appointment_id)

    if not appointment or appointment["appointment_status"] == "cancelled":
        await callback.answer("Запись уже недоступна.", show_alert=True)
        return
    if appointment["user_telegram_id"] != callback.from_user.id:
        await callback.answer("Вы не можете подтвердить оплату для этой записи.", show_alert=True)
        return

    updated = db.set_appointment_waiting_payment_confirmation(appointment_id)
    appointment = db.get_appointment_by_id(appointment_id)

    if not updated or not appointment:
        await callback.answer("Не удалось обновить статус оплаты.", show_alert=True)
        return

    await state.clear()
    await callback.message.edit_reply_markup()
    await callback.message.answer(
        "Заявка на подтверждение оплаты отправлена мастеру. Как только предоплата будет подтверждена, "
        "вы получите сообщение."
    )

    from keyboards import master_notification_keyboard

    await notify_master_about_appointment(
        callback.bot,
        appointment,
        settings,
        master_notification_keyboard(appointment["id"]).as_markup(),
    )
    await callback.answer("Сообщение мастеру отправлено.")
