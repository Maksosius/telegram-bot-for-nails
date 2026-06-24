from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from config import DEFAULT_SLOTS
from utils import format_display_date


BTN_SCHEDULE = "📅 Расписание"
BTN_PRICE = "💅 Прайс"
BTN_PORTFOLIO = "🖼 Портфолио"
BTN_REMINDER = "⏰ Напоминание"
BTN_CONTACT = "📞 Контакт мастера"
BTN_HOME = "🏠 Главное меню"


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_SCHEDULE), KeyboardButton(text=BTN_PRICE)],
            [KeyboardButton(text=BTN_PORTFOLIO), KeyboardButton(text=BTN_REMINDER)],
            [KeyboardButton(text=BTN_CONTACT)],
        ],
        resize_keyboard=True,
    )


def phone_request_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Отправить номер телефона", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def summary_actions_keyboard() -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Перейти к предоплате", callback_data="booking:prepay")
    builder.button(text="✏️ Изменить данные", callback_data="booking:edit")
    builder.button(text="❌ Отменить запись", callback_data="booking:discard")
    builder.adjust(1)
    return builder


def price_actions_keyboard() -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="📅 Записаться", callback_data="menu:book")
    builder.button(text=BTN_HOME, callback_data="menu:home")
    builder.adjust(1)
    return builder


def reminder_options_keyboard(appointment_id: int) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="Напомнить за 24 часа", callback_data=f"reminder:set:{appointment_id}:24")
    builder.button(text="Напомнить за 12 часов", callback_data=f"reminder:set:{appointment_id}:12")
    builder.button(text="Не напоминать", callback_data=f"reminder:set:{appointment_id}:none")
    builder.adjust(1)
    return builder


def success_actions_keyboard(appointment_id: int) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text=BTN_HOME, callback_data="menu:home")
    builder.button(text="❌ Отменить запись", callback_data=f"cancel:request:{appointment_id}")
    builder.adjust(1)
    return builder


def cancellation_confirmation_keyboard(appointment_id: int) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="Да, отменить", callback_data=f"cancel:confirm:{appointment_id}")
    builder.button(text="Нет, оставить запись", callback_data=f"cancel:keep:{appointment_id}")
    builder.adjust(1)
    return builder


def manual_payment_keyboard(appointment_id: int) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Я оплатил", callback_data=f"payment:manual_paid:{appointment_id}")
    builder.button(text="❌ Отменить запись", callback_data=f"cancel:request:{appointment_id}")
    builder.adjust(1)
    return builder


def admin_menu_keyboard() -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="📋 Все записи", callback_data="admin:all")
    builder.button(text="📅 Записи на сегодня", callback_data="admin:today")
    builder.button(text="📆 Записи на неделю", callback_data="admin:week")
    builder.button(text="➕ Добавить занятый слот", callback_data="admin:block_add")
    builder.button(text="❌ Освободить слот", callback_data="admin:release")
    builder.button(text="💰 Подтвердить оплату", callback_data="admin:payments")
    builder.adjust(1)
    return builder


def schedule_dates_keyboard(date_values: list[str]) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    for date_value in date_values:
        builder.button(
            text=format_display_date(date_value),
            callback_data=f"schedule:date:{date_value}",
        )
    builder.button(text=BTN_HOME, callback_data="menu:home")
    builder.adjust(2, repeat=True)
    return builder


def schedule_times_keyboard(date_value: str, slots: list[str]) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    for slot in slots:
        safe_slot = slot.replace(":", "-")
        builder.button(text=slot, callback_data=f"schedule:time:{date_value}:{safe_slot}")
    builder.button(text="⬅️ Выбрать другую дату", callback_data="menu:book")
    builder.adjust(3, repeat=True)
    return builder


def portfolio_navigation_keyboard(index: int, total: int) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    if total > 1:
        builder.row(
            InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data=f"portfolio:show:{(index - 1) % total}",
            ),
            InlineKeyboardButton(
                text="Вперед ➡️",
                callback_data=f"portfolio:show:{(index + 1) % total}",
            ),
        )
    builder.button(text="📅 Записаться", callback_data="menu:book")
    builder.button(text=BTN_HOME, callback_data="menu:home")
    builder.adjust(2)
    return builder


def master_notification_keyboard(appointment_id: int) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Подтвердить запись", callback_data=f"master:confirm:{appointment_id}")
    builder.button(text="❌ Отменить запись", callback_data=f"master:cancel:{appointment_id}")
    builder.button(text="📞 Связаться с клиентом", callback_data=f"master:contact:{appointment_id}")
    builder.adjust(1)
    return builder


def release_slots_keyboard(blocked_slots: list[dict]) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    for slot in blocked_slots:
        builder.button(
            text=f"{format_display_date(slot['date'])} {slot['time']}",
            callback_data=f"admin:release_slot:{slot['id']}",
        )
    builder.adjust(1)
    return builder


def waiting_payment_keyboard(appointments: list[dict]) -> InlineKeyboardBuilder:
    builder = InlineKeyboardBuilder()
    for appointment in appointments:
        builder.button(
            text=f"{format_display_date(appointment['date'])} {appointment['time']} - {appointment['full_name']}",
            callback_data=f"admin:pay_confirm:{appointment['id']}",
        )
    builder.adjust(1)
    return builder
