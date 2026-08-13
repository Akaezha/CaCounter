from aiogram.fsm.state import State, StatesGroup


class WorkflowStates(StatesGroup):
    waiting_for_url = State()
    waiting_for_mgmt_key = State()
