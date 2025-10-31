from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def create_class_keyboard(classes=None) -> InlineKeyboardMarkup:
    # Default to classes 1..11
    if classes is None:
        classes = list(range(1, 12))
    # default label uses Kazakh wording; caller can pass localized text instead by passing classes as tuples
    buttons = []
    for c in classes:
        if isinstance(c, tuple):
            # (num, lang)
            num, lang = c
            text = f"{num}-класс" if lang == 'rus' else f"{num}-сынып"
            cb = f"class:{num}"
        else:
            text = f"{c}-сынып"
            cb = f"class:{c}"
        buttons.append(InlineKeyboardButton(text=text, callback_data=cb))
    rows = [buttons[i:i+3] for i in range(0, len(buttons), 3)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def create_language_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text="🇰🇿 Қазақ сыныптары", callback_data="lang:kaz"),
        InlineKeyboardButton(text="🇷🇺 Русские классы", callback_data="lang:rus"),
    ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons])


def create_subject_keyboard(subjects: list, class_num: int, show_all_button: bool = False, language: str = 'kaz') -> InlineKeyboardMarkup:
    # Use index-based callback_data to avoid long/invalid callback_data values.
    # For Russian language, show subject titles as-is but prompts will be in Russian
    buttons = [InlineKeyboardButton(text=s.title(), callback_data=f"subject:{class_num}:{i}") for i, s in enumerate(subjects)]
    rows = [buttons[i:i+2] for i in range(0, len(buttons), 2)]
    # Optionally add a fallback button to show all subjects from config if DB has none for this class
    if show_all_button:
        rows.append([InlineKeyboardButton(text=("Барлық пәндер" if language != 'rus' else "Все предметы"), callback_data=f"subject_all:{class_num}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def create_quarter_keyboard(class_num: int, subject: str, language: str = 'kaz') -> InlineKeyboardMarkup:
    # subject is not encoded into callback_data to avoid long values; session will hold selected subject
    if language == 'rus':
        buttons = [
            InlineKeyboardButton(text="1 четверть", callback_data=f"quarter:{class_num}:1"),
            InlineKeyboardButton(text="2 четверть", callback_data=f"quarter:{class_num}:2"),
            InlineKeyboardButton(text="3 четверть", callback_data=f"quarter:{class_num}:3"),
            InlineKeyboardButton(text="4 четверть", callback_data=f"quarter:{class_num}:4"),
        ]
    else:
        buttons = [
            InlineKeyboardButton(text="1-тоқсан", callback_data=f"quarter:{class_num}:1"),
            InlineKeyboardButton(text="2-тоқсан", callback_data=f"quarter:{class_num}:2"),
            InlineKeyboardButton(text="3-тоқсан", callback_data=f"quarter:{class_num}:3"),
            InlineKeyboardButton(text="4-тоқсан", callback_data=f"quarter:{class_num}:4"),
        ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons])


def create_stream_keyboard(class_num: int, subject: str, quarter: int, language: str = 'kaz') -> InlineKeyboardMarkup:
    # subject is stored in session; do not include it in callback_data
    if language == 'rus':
        buttons = [
            InlineKeyboardButton(text="ЖМБ", callback_data=f"stream:{class_num}:{quarter}:жмб"),
            InlineKeyboardButton(text="ҚГБ", callback_data=f"stream:{class_num}:{quarter}:қгб"),
            InlineKeyboardButton(text="Все", callback_data=f"stream:{class_num}:{quarter}:ортақ"),
        ]
    else:
        buttons = [
            InlineKeyboardButton(text="ЖМБ", callback_data=f"stream:{class_num}:{quarter}:жмб"),
            InlineKeyboardButton(text="ҚГБ", callback_data=f"stream:{class_num}:{quarter}:қгб"),
            InlineKeyboardButton(text="Барлығы", callback_data=f"stream:{class_num}:{quarter}:ортақ"),
        ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons])


def create_type_keyboard(class_num: int, subject: str, quarter: int, stream: str, language: str = 'kaz') -> InlineKeyboardMarkup:
    # subject is stored in session; do not include it in callback_data
    if language == 'rus':
        buttons = [
            InlineKeyboardButton(text="БЖБ", callback_data=f"type:{class_num}:{quarter}:{stream}:бжб"),
            InlineKeyboardButton(text="ТЖБ", callback_data=f"type:{class_num}:{quarter}:{stream}:тжб"),
            InlineKeyboardButton(text="Все", callback_data=f"type:{class_num}:{quarter}:{stream}:барлығы"),
        ]
    else:
        buttons = [
            InlineKeyboardButton(text="БЖБ", callback_data=f"type:{class_num}:{quarter}:{stream}:бжб"),
            InlineKeyboardButton(text="ТЖБ", callback_data=f"type:{class_num}:{quarter}:{stream}:тжб"),
            InlineKeyboardButton(text="Барлығы", callback_data=f"type:{class_num}:{quarter}:{stream}:барлығы"),
        ]
    return InlineKeyboardMarkup(inline_keyboard=[buttons])
