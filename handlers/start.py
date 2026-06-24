from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from config import Settings
from keyboards import (
    BTN_CONTACT,
    BTN_HOME,
    main_menu_keyboard,
)


router = Router(name="start")

WELCOME_TEXT = (
    "Здравствуйте! Добро пожаловать в бот записи к мастеру маникюра. "
    "Здесь вы можете выбрать удобную дату и время, посмотреть прайс, "
    "портфолио работ и записаться на услугу."
)


async def show_main_menu(target: Message | CallbackQuery) -> None:
    message = target.message if isinstance(target, CallbackQuery) else target
    await message.answer(WELCOME_TEXT, reply_markup=main_menu_keyboard())


@router.message(CommandStart())
async def handle_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await show_main_menu(message)


@router.message(F.text == BTN_HOME)
async def handle_home_text(message: Message, state: FSMContext) -> None:
    await state.clear()
    await show_main_menu(message)


@router.callback_query(F.data == "menu:home")
async def handle_home_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.answer(WELCOME_TEXT, reply_markup=main_menu_keyboard())
    await callback.answer()


@router.message(F.text == BTN_CONTACT)
async def handle_contact_master(message: Message, settings: Settings) -> None:
    await message.answer(
        f"Связаться с мастером можно здесь: {settings.master_contact}\n"
        f"Мастер: {settings.master_name}"
    )
