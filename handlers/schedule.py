from __future__ import annotations

from datetime import timedelta

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import Settings
from database import Database
from keyboards import (
    BTN_SCHEDULE,
    phone_request_keyboard,
    schedule_dates_keyboard,
    schedule_times_keyboard,
    summary_actions_keyboard,
)
from payments import build_booking_summary, send_payment_instructions
from states import BookingStates
from utils import (
    format_display_date,
    format_storage_date,
    now_in_timezone,
    parse_storage_date,
    today_in_timezone,
    validate_phone,
)


router = Router(name="schedule")


def get_available_dates(db: Database, settings: Settings) -> list[str]:
    dates: list[str] = []
    start_date = today_in_timezone(settings.timezone) + timedelta(days=1)

    for day_offset in range(settings.booking_days_ahead):
        current_date = start_date + timedelta(days=day_offset)
        storage_value = format_storage_date(current_date)
        available_slots = db.list_available_slots(storage_value, settings.workday_slots)
        if available_slots:
            dates.append(storage_value)

    return dates


async def show_schedule(message: Message, db: Database, settings: Settings) -> None:
    dates = get_available_dates(db, settings)

    if not dates:
        await message.answer("Свободных дат пока нет. Попробуйте позже или свяжитесь с мастером.")
        return

    await message.answer(
        "Выберите удобную дату для записи:",
        reply_markup=schedule_dates_keyboard(dates).as_markup(),
    )


@router.message(F.text == BTN_SCHEDULE)
async def handle_schedule_from_menu(message: Message, db: Database, settings: Settings, state: FSMContext) -> None:
    await state.clear()
    await show_schedule(message, db, settings)


@router.callback_query(F.data == "menu:book")
async def handle_book_callback(callback: CallbackQuery, db: Database, settings: Settings, state: FSMContext) -> None:
    await state.clear()
    await show_schedule(callback.message, db, settings)
    await callback.answer()


@router.callback_query(F.data.startswith("schedule:date:"))
async def handle_schedule_date(callback: CallbackQuery, db: Database, settings: Settings, state: FSMContext) -> None:
    date_value = callback.data.rsplit(":", maxsplit=1)[1]
    try:
        parsed_date = parse_storage_date(date_value)
    except ValueError:
        await callback.answer("Некорректная дата.", show_alert=True)
        return

    if parsed_date <= today_in_timezone(settings.timezone):
        await callback.answer("Можно выбрать только будущую дату.", show_alert=True)
        return

    slots = db.list_available_slots(date_value, settings.workday_slots)

    if not slots:
        await callback.message.answer(
            "На эту дату свободных мест нет. Пожалуйста, выберите другой день."
        )
        await callback.answer()
        return

    await state.update_data(selected_date=date_value)
    await callback.message.answer(
        f"Свободное время на {format_display_date(date_value)}:",
        reply_markup=schedule_times_keyboard(date_value, slots).as_markup(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("schedule:time:"))
async def handle_schedule_time(callback: CallbackQuery, db: Database, settings: Settings, state: FSMContext) -> None:
    _, _, date_value, slot_token = callback.data.split(":")
    time_value = slot_token.replace("-", ":")

    if time_value not in settings.workday_slots:
        await callback.answer("Некорректное время записи.", show_alert=True)
        return

    if time_value not in db.list_available_slots(date_value, settings.workday_slots):
        await callback.answer("Этот слот уже недоступен. Выберите другой.", show_alert=True)
        return

    await state.update_data(
        selected_date=date_value,
        selected_time=time_value,
        telegram_username=callback.from_user.username,
    )
    await state.set_state(BookingStates.waiting_for_full_name)
    await callback.message.answer("Введите, пожалуйста, ФИО клиента:")
    await callback.answer()


@router.message(BookingStates.waiting_for_full_name)
async def handle_full_name(message: Message, state: FSMContext) -> None:
    if not message.text:
        await message.answer("Пожалуйста, отправьте ФИО текстом.")
        return

    full_name = message.text.strip()
    if len(full_name.split()) < 2:
        await message.answer("Пожалуйста, укажите ФИО полностью.")
        return

    await state.update_data(full_name=full_name)
    await state.set_state(BookingStates.waiting_for_phone)
    await message.answer(
        "Отправьте номер телефона кнопкой ниже или введите его вручную в формате +79991234567.",
        reply_markup=phone_request_keyboard(),
    )


@router.message(BookingStates.waiting_for_phone, F.contact)
async def handle_phone_contact(message: Message, state: FSMContext) -> None:
    normalized_phone = validate_phone(message.contact.phone_number)
    if not normalized_phone:
        await message.answer("Не удалось распознать номер телефона. Попробуйте еще раз.")
        return

    await finalize_booking_preview(message, state, normalized_phone)


@router.message(BookingStates.waiting_for_phone)
async def handle_phone_text(message: Message, state: FSMContext) -> None:
    if not message.text:
        await message.answer("Пожалуйста, отправьте номер телефона текстом или кнопкой контакта.")
        return

    normalized_phone = validate_phone(message.text)
    if not normalized_phone:
        await message.answer("Некорректный номер телефона. Введите его еще раз, например: +79991234567.")
        return

    await finalize_booking_preview(message, state, normalized_phone)


async def finalize_booking_preview(message: Message, state: FSMContext, normalized_phone: str) -> None:
    await state.update_data(phone=normalized_phone, telegram_username=message.from_user.username)
    data = await state.get_data()

    preview_data = {
        "date": data["selected_date"],
        "time": data["selected_time"],
        "full_name": data["full_name"],
        "phone": normalized_phone,
        "telegram_username": data.get("telegram_username"),
    }
    await message.answer(
        build_booking_summary(preview_data),
        reply_markup=summary_actions_keyboard().as_markup(),
    )


@router.callback_query(F.data == "booking:edit")
async def handle_edit_booking_data(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    if "selected_date" not in data or "selected_time" not in data:
        await callback.answer("Сначала выберите дату и время.", show_alert=True)
        return

    await state.set_state(BookingStates.waiting_for_full_name)
    await callback.message.answer("Введите ФИО заново:")
    await callback.answer()


@router.callback_query(F.data == "booking:discard")
async def handle_discard_booking(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.answer("Оформление записи отменено. Вы можете выбрать другой слот в любое время.")
    await callback.answer()


@router.callback_query(F.data == "booking:prepay")
async def handle_booking_prepay(
    callback: CallbackQuery,
    state: FSMContext,
    db: Database,
    settings: Settings,
) -> None:
    data = await state.get_data()
    required_fields = {"selected_date", "selected_time", "full_name", "phone"}

    if not required_fields.issubset(data.keys()):
        await callback.answer("Сессия записи устарела. Пожалуйста, выберите дату и время заново.", show_alert=True)
        await state.clear()
        return

    expires_at = (now_in_timezone(settings.timezone) + timedelta(minutes=settings.reservation_hold_minutes)).isoformat()
    appointment = db.create_draft_appointment(
        telegram_id=callback.from_user.id,
        username=callback.from_user.username,
        full_name=data["full_name"],
        phone=data["phone"],
        date_value=data["selected_date"],
        time_value=data["selected_time"],
        expires_at=expires_at,
    )

    if not appointment:
        await callback.message.answer(
            "К сожалению, этот слот только что заняли. Пожалуйста, выберите другую дату или время."
        )
        await state.clear()
        await callback.answer()
        return

    await send_payment_instructions(callback, appointment, settings)
    await state.clear()
    await callback.answer()
