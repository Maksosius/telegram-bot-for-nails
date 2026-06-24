from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SLOTS = ("08:00", "10:00", "12:00", "14:00", "16:00", "18:00", "20:00")
PRICE_LIST = (
    ("Маникюр без покрытия", 1000),
    ("Маникюр с покрытием гель-лак", 1800),
    ("Наращивание ногтей", 3000),
    ("Коррекция наращивания", 2500),
    ("Дизайн одного ногтя", 100),
    ("Снятие покрытия", 500),
)
PORTFOLIO = (
    {
        "image": BASE_DIR / "media" / "portfolio" / "work1.jpg",
        "caption": "Нежный нюдовый маникюр",
    },
    {
        "image": BASE_DIR / "media" / "portfolio" / "work2.jpg",
        "caption": "Френч с дизайном",
    },
    {
        "image": BASE_DIR / "media" / "portfolio" / "work3.jpg",
        "caption": "Яркий летний маникюр",
    },
)


@dataclass(slots=True)
class Settings:
    bot_token: str
    master_telegram_id: int
    master_contact: str
    master_name: str
    payment_provider_token: str | None
    prepayment_amount: int
    payment_details: str
    database_path: Path
    payment_currency: str = "RUB"
    booking_days_ahead: int = 14
    reservation_hold_minutes: int = 15
    timezone_name: str = "Europe/Samara"
    workday_slots: tuple[str, ...] = DEFAULT_SLOTS

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone_name)

    @property
    def telegram_payments_enabled(self) -> bool:
        token = (self.payment_provider_token or "").strip()
        return bool(token and not token.startswith("your_"))

    @property
    def prepayment_amount_minor_units(self) -> int:
        return self.prepayment_amount * 100


def load_settings() -> Settings:
    load_dotenv()

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    master_id_raw = os.getenv("MASTER_TELEGRAM_ID", "").strip()

    if not bot_token:
        raise ValueError("BOT_TOKEN не задан. Создайте .env на основе .env.example.")
    if not master_id_raw:
        raise ValueError("MASTER_TELEGRAM_ID не задан. Создайте .env на основе .env.example.")

    return Settings(
        bot_token=bot_token,
        master_telegram_id=int(master_id_raw),
        master_contact=os.getenv("MASTER_CONTACT", "@master_username").strip() or "@master_username",
        master_name=os.getenv("MASTER_NAME", "Мастер маникюра").strip() or "Мастер маникюра",
        payment_provider_token=os.getenv("PAYMENT_PROVIDER_TOKEN", "").strip() or None,
        prepayment_amount=int(os.getenv("PREPAYMENT_AMOUNT", "1000")),
        payment_details=os.getenv("PAYMENT_DETAILS", "Реквизиты для ручной оплаты").strip()
        or "Реквизиты для ручной оплаты",
        database_path=BASE_DIR / os.getenv("DATABASE_PATH", "database.sqlite3"),
        payment_currency=os.getenv("PAYMENT_CURRENCY", "RUB").strip() or "RUB",
        booking_days_ahead=int(os.getenv("BOOKING_DAYS_AHEAD", "14")),
        reservation_hold_minutes=int(os.getenv("RESERVATION_HOLD_MINUTES", "15")),
        timezone_name=os.getenv("TIMEZONE", "Europe/Samara").strip() or "Europe/Samara",
    )
