from aiogram.fsm.state import State, StatesGroup


class BookingStates(StatesGroup):
    waiting_for_full_name = State()
    waiting_for_phone = State()


class AdminBlockSlotStates(StatesGroup):
    waiting_for_date = State()
    waiting_for_time = State()
    waiting_for_reason = State()
