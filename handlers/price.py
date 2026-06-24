from __future__ import annotations

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from config import PRICE_LIST
from keyboards import BTN_PRICE, price_actions_keyboard


router = Router(name="price")


def build_price_text() -> str:
    lines = ["💅 Прайс:\n"]
    for service_name, price in PRICE_LIST:
        suffix = "от " if service_name == "Дизайн одного ногтя" else ""
        lines.append(f"• {service_name} — {suffix}{price} ₽")
    return "\n".join(lines)


async def send_price(message: Message) -> None:
    await message.answer(build_price_text(), reply_markup=price_actions_keyboard().as_markup())


@router.message(F.text == BTN_PRICE)
async def handle_price_from_menu(message: Message) -> None:
    await send_price(message)


@router.callback_query(F.data == "menu:price")
async def handle_price_callback(callback: CallbackQuery) -> None:
    await send_price(callback.message)
    await callback.answer()
