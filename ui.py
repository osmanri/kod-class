"""Общие помощники: оформление экранов, кнопки, состояния ввода."""
import html

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    Message,
)

import db
from config import ADMIN_IDS, BANNERS_DIR
from content import LESSON_TRACK, is_passed, track_for_grade

_photo_cache: dict[str, str] = {}  # file_id загруженных баннеров

# Ожидание текстового ввода: user_id -> ("join" | "ask" | "newclass" | "classmsg" | "reply", аргумент)
awaiting: dict[int, tuple[str, str | None]] = {}


def esc(s) -> str:
    return html.escape(str(s), quote=False)


def bar(done: int, total: int, width: int = 10) -> str:
    filled = round(width * done / total) if total else 0
    return "▰" * filled + "▱" * (width - filled)


def btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[r for r in rows if r])


def code_block(code: str, lid: str) -> str:
    from content import LESSON_BY_ID
    lang = ' class="language-python"' if LESSON_BY_ID[lid].get("lang") == "python" else ""
    return f"<pre><code{lang}>{esc(code)}</code></pre>"


def photo(name: str):
    return _photo_cache.get(name) or FSInputFile(BANNERS_DIR / f"{name}.png")


def _remember(name: str | None, msg) -> None:
    if name and isinstance(msg, Message) and msg.photo:
        _photo_cache[name] = msg.photo[-1].file_id


async def show(event: Message | CallbackQuery, text: str, markup: InlineKeyboardMarkup,
               banner: str | None = None) -> Message | None:
    """Показывает экран. Для кнопок редактирует текущее сообщение — чат не засоряется."""
    if isinstance(event, Message):
        sent = (await event.answer_photo(photo(banner), caption=text, reply_markup=markup) if banner
                else await event.answer(text, reply_markup=markup))
        _remember(banner, sent)
        return sent

    msg, sent = event.message, None
    try:
        if banner and msg.photo:
            sent = await msg.edit_media(InputMediaPhoto(media=photo(banner), caption=text), reply_markup=markup)
            _remember(banner, sent)
        elif not banner and not msg.photo:
            sent = await msg.edit_text(text, reply_markup=markup)
        else:  # картинка ↔ текст: отправляем новое сообщение, старое удаляем
            sent = (await msg.answer_photo(photo(banner), caption=text, reply_markup=markup) if banner
                    else await msg.answer(text, reply_markup=markup))
            _remember(banner, sent)
            try:
                await msg.delete()
            except TelegramBadRequest:
                pass
    except TelegramBadRequest as e:
        if "message is not modified" not in str(e):
            raise
    try:
        await event.answer()
    except TelegramBadRequest:
        pass
    return sent if isinstance(sent, Message) else msg


def ensure_user(tg_user):
    db.upsert_user(tg_user.id, tg_user.full_name or tg_user.first_name or "Ученик")
    return db.get_user(tg_user.id)


def is_teacher(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def user_track(user_id: int) -> dict:
    u = db.get_user(user_id)
    return track_for_grade(u["grade"] if u and u["grade"] else 1)


def passed_ids(user_id: int) -> set[str]:
    return {lid for lid, (best, total) in db.lesson_results(user_id).items() if is_passed(best, total)}


def is_unlocked(lid: str, passed: set[str]) -> bool:
    t = LESSON_TRACK[lid]
    ids = [l["id"] for l in t["lessons"]]
    idx = ids.index(lid)
    return idx == 0 or ids[idx - 1] in passed
