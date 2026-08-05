from aiogram.fsm.state import State, StatesGroup


class ProfileSurvey(StatesGroup):
    waiting_for_sex = State()
    waiting_for_height = State()
    waiting_for_weight = State()
    waiting_for_age = State()
    waiting_for_activity = State()
    waiting_for_target_weight = State()
    waiting_for_alcohol_type = State()
    waiting_for_alcohol_frequency = State()
    waiting_for_alcohol_volume = State()
    waiting_for_deficit_choice = State()
    waiting_for_custom_deficit = State()


class WeightUpdate(StatesGroup):
    waiting_for_weight = State()


class FoodCorrection(StatesGroup):
    waiting_for_correction = State()


class CoachDialog(StatesGroup):
    waiting_for_ingredients = State()
