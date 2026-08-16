from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

ALCOHOL_LABELS = {"beer": "Beer", "wine": "Wine", "spirits": "Spirits"}


def get_main_menu(active_tasks: list[dict] | None = None) -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text="🍳 What to eat now", callback_data="action:coach")],
        [InlineKeyboardButton(text="👤 My data", callback_data="action:profile")],
        [InlineKeyboardButton(text="📊 Today's remaining", callback_data="action:remaining")],
    ]
    for task in active_tasks or []:
        keyboard.append(
            [InlineKeyboardButton(text=f"🏃 {task['title']}", callback_data=f"task:{task['code']}")]
        )
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_menu_button() -> InlineKeyboardMarkup:
    keyboard = [[InlineKeyboardButton(text="🏠 Menu", callback_data="action:menu")]]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_sex_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [
            InlineKeyboardButton(text="Male", callback_data="profile_sex:male"),
            InlineKeyboardButton(text="Female", callback_data="profile_sex:female"),
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_activity_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text="Low", callback_data="profile_activity:low")],
        [InlineKeyboardButton(text="Medium", callback_data="profile_activity:medium")],
        [InlineKeyboardButton(text="High", callback_data="profile_activity:high")],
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
        [InlineKeyboardButton(text="🚫 I don't drink", callback_data="alcohol_type:none")],
    ]
    if selected:
        keyboard.append([InlineKeyboardButton(text="✅ Save choice", callback_data="alcohol_type:done")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_deficit_options_keyboard(labels: list[str]) -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text=label, callback_data=f"deficit_plan:{index}")]
        for index, label in enumerate(labels)
    ]
    keyboard.append(
        [InlineKeyboardButton(text="✏️ Set my own deficit", callback_data="deficit_plan:custom")]
    )
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_profile_menu(weight_overdue: bool) -> InlineKeyboardMarkup:
    keyboard = []
    if weight_overdue:
        keyboard.append([InlineKeyboardButton(text="⚖️ Update weight", callback_data="action:update_weight")])
    keyboard.append(
        [InlineKeyboardButton(text="✏️ Redo the questionnaire", callback_data="action:profile_edit")]
    )
    keyboard.append([InlineKeyboardButton(text="🏠 Back", callback_data="action:menu")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_overrun_choice_keyboard(
    can_add_task: bool, can_skip_alcohol: bool = False
) -> InlineKeyboardMarkup:
    keyboard = []
    if can_add_task:
        keyboard.append(
            [InlineKeyboardButton(text="🏃 Burn it off with some activity", callback_data="overrun:activity")]
        )
    keyboard.append(
        [InlineKeyboardButton(text="📉 Spread it out as a deficit", callback_data="overrun:deficit")]
    )
    if can_skip_alcohol:
        keyboard.append(
            [
                InlineKeyboardButton(
                    text="🍻 Skipping the drink — count those calories", callback_data="overrun:skip_alcohol"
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
        [InlineKeyboardButton(text="✅ Done", callback_data=f"task_done:{code}")],
        [InlineKeyboardButton(text="🏠 Back", callback_data="action:menu")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_fix_food_keyboard(entry_id: str) -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text="✏️ Fix it", callback_data=f"fix_food:{entry_id}")],
        [InlineKeyboardButton(text="🏠 Menu", callback_data="action:menu")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_remaining_menu() -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(text="📊 Weekly analysis", callback_data="action:weekly_analysis")],
        [InlineKeyboardButton(text="🏠 Menu", callback_data="action:menu")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)
