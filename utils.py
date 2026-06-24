from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from html import escape
from typing import Iterable
from zoneinfo import ZoneInfo


DATE_STORAGE_FORMAT = "%Y-%m-%d"
DATE_DISPLAY_FORMAT = "%d.%m.%Y"

PAYMENT_STATUS_LABELS = {
    "not_paid": "не оплачено",
    "paid": "оплачено",
    "waiting_payment_confirmation": "ожидает подтверждения",
}

APPOINTMENT_STATUS_LABELS = {
    "pending": "ожидает подтверждения",
    "confirmed": "подтверждена",
    "cancelled": "отменена",
}


def now_in_timezone(timezone: ZoneInfo) -> datetime:
    return datetime.now(timezone)


def today_in_timezone(timezone: ZoneInfo) -> date:
    return now_in_timezone(timezone).date()


def parse_storage_date(value: str) -> date:
    return datetime.strptime(value, DATE_STORAGE_FORMAT).date()


def format_storage_date(value: date) -> str:
    return value.strftime(DATE_STORAGE_FORMAT)


def format_display_date(value: str | date) -> str:
    if isinstance(value, date):
        parsed = value
    else:
        parsed = parse_storage_date(value)
    return parsed.strftime(DATE_DISPLAY_FORMAT)


def parse_user_date(value: str) -> date | None:
    candidate = value.strip()
    for fmt in (DATE_DISPLAY_FORMAT, DATE_STORAGE_FORMAT):
        try:
            return datetime.strptime(candidate, fmt).date()
        except ValueError:
            continue
    return None


def appointment_datetime(date_value: str, time_value: str, timezone: ZoneInfo) -> datetime:
    appointment_dt = datetime.strptime(f"{date_value} {time_value}", "%Y-%m-%d %H:%M")
    return appointment_dt.replace(tzinfo=timezone)


def validate_phone(value: str) -> str | None:
    raw = value.strip()
    digits = re.sub(r"\D", "", raw)

    if raw.startswith("+") and 11 <= len(digits) <= 15:
        return f"+{digits}"
    if len(digits) == 10:
        return f"+7{digits}"
    if len(digits) == 11 and digits.startswith("8"):
        return f"+7{digits[1:]}"
    if len(digits) == 11 and digits.startswith("7"):
        return f"+{digits}"
    return None


def chunk_text(lines: Iterable[str], max_length: int = 3500) -> list[str]:
    chunks: list[str] = []
    current = ""

    for line in lines:
        candidate = line if not current else f"{current}\n\n{line}"
        if len(candidate) <= max_length:
            current = candidate
            continue

        if current:
            chunks.append(current)
        current = line

    if current:
        chunks.append(current)
    return chunks


def reminder_label(hours: int | None) -> str:
    if hours == 24:
        return "за 24 часа"
    if hours == 12:
        return "за 12 часов"
    return "не выбрано"


def build_reminder_phrase(appointment_dt: datetime, now_value: datetime) -> str:
    if appointment_dt.date() == (now_value + timedelta(days=1)).date():
        return "завтра"
    return "сегодня"


def safe_telegram_username(username: str | None) -> str:
    if not username:
        return "не указан"
    cleaned = username if username.startswith("@") else f"@{username}"
    return escape(cleaned)


def safe_text(value: str | None, default: str = "не указано") -> str:
    return escape(value.strip()) if value and value.strip() else default
