from aiogram.fsm.state import State, StatesGroup


class AddPlayer(StatesGroup):
    nickname = State()
    waiting_class = State()
    waiting_raid = State()
    waiting_level = State()


class EditPlayer(StatesGroup):
    rename = State()
    char_level = State()
    pladd_raid = State()
    pladd_level = State()


class AddComposition(StatesGroup):
    name = State()
    slots = State()


class CompEdit(StatesGroup):
    rename = State()
    slots = State()


class RaidFlow(StatesGroup):
    players = State()
    compositions = State()
