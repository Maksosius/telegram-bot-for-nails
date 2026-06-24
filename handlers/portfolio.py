from __future__ import annotations

from pathlib import Path

from aiogram import F, Router
from aiogram.types import CallbackQuery, FSInputFile, InputMediaPhoto, Message

from config import PORTFOLIO
from keyboards import BTN_PORTFOLIO, portfolio_navigation_keyboard


router = Router(name="portfolio")


def get_available_portfolio_items() -> list[dict]:
    return [item for item in PORTFOLIO if Path(item["image"]).exists()]


async def show_portfolio_item(target: Message | CallbackQuery, index: int = 0) -> None:
    items = get_available_portfolio_items()
    message = target.message if isinstance(target, CallbackQuery) else target

    if not items:
        await message.answer("Портфолио пока не загружено.")
        return

    safe_index = index % len(items)
    item = items[safe_index]
    photo = FSInputFile(item["image"])
    reply_markup = portfolio_navigation_keyboard(safe_index, len(items)).as_markup()

    if isinstance(target, CallbackQuery) and target.message.photo:
        await target.message.edit_media(
            media=InputMediaPhoto(media=photo, caption=item["caption"]),
            reply_markup=reply_markup,
        )
        return

    await message.answer_photo(photo=photo, caption=item["caption"], reply_markup=reply_markup)


@router.message(F.text == BTN_PORTFOLIO)
async def handle_portfolio_from_menu(message: Message) -> None:
    await show_portfolio_item(message, 0)


@router.callback_query(F.data.startswith("portfolio:show:"))
async def handle_portfolio_navigation(callback: CallbackQuery) -> None:
    index = int(callback.data.rsplit(":", maxsplit=1)[1])
    await show_portfolio_item(callback, index)
    await callback.answer()
