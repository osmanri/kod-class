"""Выдача достижений. Вызывается после любого учебного действия."""
from aiogram import Bot

import db
from content import ACHIEVEMENTS, TRACKS
from ui import esc, passed_ids


def _check(user_id: int) -> list[str]:
    u = db.get_user(user_id)
    passed = passed_ids(user_id)
    results = db.lesson_results(user_id)
    exams = db.exams(user_id)
    cond = {
        "first_lesson": len(passed) >= 1,
        "perfect": any(b == t for b, t in results.values()),
        "five_lessons": len(passed) >= 5,
        "ten_lessons": len(passed) >= 10,
        "track_done": any(all(l["id"] in passed for l in t["lessons"]) for t in TRACKS),
        "streak3": db.current_streak(user_id) >= 3,
        "streak7": db.current_streak(user_id) >= 7,
        "stars25": u["stars"] >= 25,
        "stars50": u["stars"] >= 50,
        "daily5": db.daily_count(user_id) >= 5,
        "exam": any(b * 10 >= t * 7 for b, t in exams.values()),
        "exam_top": any(b * 10 >= t * 9 for b, t in exams.values()),
        "class_join": db.user_class(user_id) is not None,
    }
    return [code for code, ok in cond.items() if ok and db.grant_achievement(user_id, code)]


async def grant(bot: Bot, user_id: int, extra: list[str] | None = None) -> None:
    """Проверяет условия и поздравляет с новыми достижениями отдельным сообщением."""
    new = _check(user_id)
    for code in extra or []:
        if db.grant_achievement(user_id, code):
            new.append(code)
    for code in new:
        emoji, title, desc = ACHIEVEMENTS[code]
        await bot.send_message(
            user_id,
            f"🎖 <b>Новое достижение!</b>\n\n{emoji} <b>{esc(title)}</b>\n<i>{esc(desc)}</i>\n\n"
            "Все значки — в разделе «🏆 Прогресс».",
        )
