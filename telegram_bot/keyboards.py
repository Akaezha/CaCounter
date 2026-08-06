from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

ALCOHOL_LABELS = {"beer": "Пиво", "wine": "Вино", "spirits": "Крепкое"}


def get_main_menu(active_tasks: list[dict] | None = None) -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text="🍳 Что поесть сейчас", callback_data="action:coach")],
        [InlineKeyboardButton(text="👤 Мои данные", callback_data="action:profile")],
        [InlineKeyboardButton(text="📊 Остаток на сегодня", callback_data="action:remaining")],
    ]
    for task in active_tasks or []:
        keyboard.append(
            [InlineKeyboardButton(text=f"🏃 {task['title']}", callback_data=f"task:{task['code']}")]
        )
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_menu_button() -> InlineKeyboardMarkup:
    keyboard = [[InlineKeyboardButton(text="🏠 Меню", callback_data="action:menu")]]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_sex_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton(text="Мужской", callback_data="profile_sex:male"),
            InlineKeyboardButton(text="Женский", callback_data="profile_sex:female"),
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_activity_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text="Низкая", callback_data="profile_activity:low")],
        [InlineKeyboardButton(text="Средняя", callback_data="profile_activity:medium")],
        [InlineKeyboardButton(text="Высокая", callback_data="profile_activity:high")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_alcohol_type_keyboard(selected: list[str]) -> InlineKeyboardMarkup:
    def label(alcohol_type: str) -> str:
        checked = "✅ " if alcohol_type in selected else ""
        return f"{checked}{ALCOHOL_LABELS[alcohol_type]}"

    keyboard = [
        [InlineKeyboardButton(text=label("beer"), callback_data="alcohol_type:beer")],
        [InlineKeyboardButton(text=label("wine"), callback_data="alcohol_type:wine")],
        [InlineKeyboardButton(text=label("spirits"), callback_data="alcohol_type:spirits")],
        [InlineKeyboardButton(text="🚫 Не пью", callback_data="alcohol_type:none")],
    ]
    if selected:
        keyboard.append([InlineKeyboardButton(text="✅ Сохранить выбор", callback_data="alcohol_type:done")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_deficit_options_keyboard(labels: list[str]) -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text=label, callback_data=f"deficit_plan:{index}")]
        for index, label in enumerate(labels)
    ]
    keyboard.append(
        [InlineKeyboardButton(text="✏️ Свой вариант дефицита", callback_data="deficit_plan:custom")]
    )
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_profile_menu(weight_overdue: bool) -> InlineKeyboardMarkup:
    keyboard = []
    if weight_overdue:
        keyboard.append([InlineKeyboardButton(text="⚖️ Обновить вес", callback_data="action:update_weight")])
    keyboard.append(
        [InlineKeyboardButton(text="✏️ Пройти анкету заново", callback_data="action:profile_edit")]
    )
    keyboard.append([InlineKeyboardButton(text="🏠 Назад", callback_data="action:menu")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_overrun_choice_keyboard(
    can_add_task: bool, can_skip_alcohol: bool = False
) -> InlineKeyboardMarkup:
    keyboard = []
    if can_add_task:
        keyboard.append(
            [InlineKeyboardButton(text="🏃 Сжечь калории активностью", callback_data="overrun:activity")]
        )
    keyboard.append(
        [InlineKeyboardButton(text="📉 Растянуть на дефицит по дням", callback_data="overrun:deficit")]
    )
    if can_skip_alcohol:
        keyboard.append(
            [
                InlineKeyboardButton(
                    text="🍻 Не буду пить — засчитать калории", callback_data="overrun:skip_alcohol"
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_activity_options_keyboard(labels: list[str]) -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text=label, callback_data=f"activity_pick:{index}")]
        for index, label in enumerate(labels)
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_task_card_keyboard(code: str) -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text="✅ Готово", callback_data=f"task_done:{code}")],
        [InlineKeyboardButton(text="🏠 Назад", callback_data="action:menu")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_fix_food_keyboard(entry_id: str) -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text="✏️ Исправить", callback_data=f"fix_food:{entry_id}")],
        [InlineKeyboardButton(text="🏠 Меню", callback_data="action:menu")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_remaining_menu() -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text="📊 Анализ недели", callback_data="action:weekly_analysis")],
        [InlineKeyboardButton(text="🏠 Меню", callback_data="action:menu")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)
