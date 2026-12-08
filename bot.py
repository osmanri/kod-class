"""Школьный Telegram-бот «Код-класс»: уроки программирования по классам.

Методика и функции по образцу лучших платформ:
  Учи.ру      — вторая попытка с подсказкой, путь уроков по порядку, кабинет учителя
  Khan Academy— микро-шаги «теория → пример → практика», освоение (mastery)
  Stepik      — задачи с вводом ответа, сертификаты
  Duolingo    — серия дней 🔥, напоминания, недельный рейтинг, достижения
  ЯКласс      — работа над ошибками, домашние задания со сроком, справочник

Запуск:  python bot.py   (токен берётся из .env → BOT_TOKEN)
"""
import asyncio
import os
import hashlib
import logging
import random
from datetime import date, datetime

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BotCommand,
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)

import awards
import classroom
import db
import assistant
import webapp_server
from certificate import make_certificate
from config import ADMIN_IDS, BOT_TOKEN, REMIND_HOUR, SCHOOL_NAME, WEB_PORT, WEBAPP_URL
from content import (
    ACHIEVEMENTS,
    GLOSSARY,
    LESSON_BY_ID,
    LESSON_TRACK,
    TRACK_BY_ID,
    TRACKS,
    grades_label,
    video_url,
    is_passed,
    rank_for,
    track_for_grade,
)
from ui import (
    awaiting,
    bar,
    btn,
    code_block,
    ensure_user,
    esc,
    is_teacher,
    is_unlocked,
    kb,
    passed_ids,
    show,
    user_track,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
dp = Dispatcher()
dp.include_router(classroom.router)

# Активная сессия заданий ученика:
# {"mode": "lesson"|"review"|"exam", "items": [(lid, qi)], "pos", "correct", "tries",
#  "excluded": set, "msg": (chat_id, message_id), "lid", "track", "revealed"}
_sessions: dict[int, dict] = {}

LETTERS = "ABCD"
PRAISE = ["Верно! 🎉", "Отлично! 💪", "Супер! ⭐", "В точку! 🎯", "Так держать! 🚀"]
GENERIC_HINT = "Перечитай теорию урока — ответ там 😉"
EXAM_SIZE, EXAM_PASS = 10, 0.7


# ───────────────────────────── экраны ─────────────────────────────

def grade_screen():
    rows, row = [], []
    for g in range(1, 12):
        row.append(btn(f"{g} класс", f"grade:{g}"))
        if len(row) == 4 or g in (8, 11):
            rows.append(row)
            row = []
    text = (
        "🏫 <b>В каком ты классе?</b>\n\n"
        "Я подберу курс программирования под твой возраст:\n"
        "🤖 1–2 · алгоритмы и роботы\n"
        "🐱 3–4 · Scratch\n"
        "🐍 5–6 · Python: старт\n"
        "🔀 7–8 · условия, циклы, списки\n"
        "🧩 9 · функции и ОГЭ\n"
        "🚀 10–11 · алгоритмы и ЕГЭ"
    )
    return text, kb(*rows)


def menu_screen(user_id: int):
    u = db.get_user(user_id)
    track = track_for_grade(u["grade"])
    passed = passed_ids(user_id)
    done = sum(1 for l in track["lessons"] if l["id"] in passed)
    total = len(track["lessons"])
    rank, _ = rank_for(u["stars"])
    streak = db.current_streak(user_id)
    n_mist = len(db.mistakes(user_id))
    hw_todo = [l for _, l, d in classroom.student_homework(user_id) if not d]
    nxt = next((l for l in track["lessons"] if l["id"] not in passed), None)

    text = (
        f"👋 Привет, <b>{esc(u['name'])}</b>!\n\n"
        f"🎒 {u['grade']} класс · {track['emoji']} <b>{track['title']}</b>\n"
        f"⭐ {u['stars']} · {rank} · 🔥 {streak} дн.\n\n"
        f"Курс: {bar(done, total)} {done}/{total}\n"
        + (f"👉 Дальше: <b>{nxt['emoji']} {esc(nxt['title'])}</b>" if nxt else "🎉 Все уроки пройдены — сдай контрольную!")
        + (f"\n📌 Домашних заданий: <b>{len(hw_todo)}</b>" if hw_todo else "")
        + ("\n\n🔥 Позанимайся сегодня, чтобы не потерять серию!"
           if streak and u["last_day"] != date.today().isoformat() else "")
    )
    rows = [
        [btn(f"▶️ Продолжить: {nxt['title']}", f"lesson:{nxt['id']}")] if nxt
        else [btn("📝 Контрольная по курсу", f"exam:{track['id']}")],
        [btn("📚 Уроки курса", f"track:{track['id']}")],
        [InlineKeyboardButton(text="📱 Открыть приложение", web_app=WebAppInfo(url=WEBAPP_URL))] if WEBAPP_URL else [],
        [btn(f"📌 Домашка ({len(hw_todo)})", "myclass")] if hw_todo else [],
        [btn(f"🔁 Работа над ошибками ({n_mist})", "review")] if n_mist else [],
        [btn("🎯 Задача дня", "daily"), btn("🏆 Прогресс", "progress")],
        [btn("🥇 Рейтинг", "top:all"), btn("🏫 Мой класс", "myclass")],
        [btn("📖 Справочник", "glossary"), btn("🗂 Все курсы", "tracks")],
        [btn("⚙️ Настройки", "settings"), btn("ℹ️ Как учиться", "about")],
        [btn("👩‍🏫 Кабинет учителя", "teacher")] if is_teacher(user_id) else [],
    ]
    return text, kb(*rows)


def track_screen(user_id: int, track: dict):
    results = db.lesson_results(user_id)
    passed = passed_ids(user_id)
    hw = classroom.homework_lessons(user_id)
    lessons = track["lessons"]
    done = sum(1 for l in lessons if l["id"] in passed)

    rows = []
    for i, l in enumerate(lessons, 1):
        if l["id"] in passed:
            best, total = results[l["id"]]
            mark, tail = ("🏅" if best == total else "✅"), " " + "⭐" * best
        elif not is_unlocked(l["id"], passed):
            mark, tail = "🔒", ""
        elif l["id"] in results:
            mark, tail = "🔸", " · повторить"
        else:
            mark, tail = "👉", ""
        if l["id"] in hw and l["id"] not in passed:
            tail += " 📌"
        rows.append([btn(f"{mark} {i}. {l['title']}{tail}", f"lesson:{l['id']}")])

    exam = db.exams(user_id).get(track["id"])
    if done == len(lessons):
        label = f"📝 Контрольная · лучший {exam[0]}/{exam[1]}" if exam else "📝 Контрольная по курсу"
    else:
        label = "🔒 Контрольная (после всех уроков)"
    rows.append([btn(label, f"exam:{track['id']}")])
    rows.append([btn("🗂 Другие курсы", "tracks"), btn("🏠 Меню", "menu")])

    text = (
        f"{track['emoji']} <b>{track['title']}</b>\n"
        f"<i>{grades_label(track)} · {track['subtitle']}</i>\n\n"
        f"{bar(done, len(lessons))}  <b>{done}/{len(lessons)}</b> уроков\n\n"
        "✅ пройден · 🏅 без ошибок · 👉 следующий · 🔒 закрыт · 📌 ДЗ"
    )
    return text, kb(*rows)


def lesson_header(lid: str, step: int) -> str:
    l, t = LESSON_BY_ID[lid], LESSON_TRACK[lid]
    idx = t["lessons"].index(l) + 1
    steps = ["📖 Теория", "💻 Пример", "🧠 Практика"]
    path = "  ›  ".join(f"<b>{s}</b>" if i == step else s for i, s in enumerate(steps))
    return (f"{l['emoji']} <b>Урок {idx}. {esc(l['title'])}</b>\n"
            f"<i>{t['emoji']} {t['title']} · {grades_label(t)}</i>\n{path}\n\n")


def theory_screen(lid: str):
    l = LESSON_BY_ID[lid]
    video = InlineKeyboardButton(
        text="▶️ Видео-объяснение" if l.get("video") else "🔎 Найти видео на YouTube", url=video_url(l))
    return lesson_header(lid, 0) + l["theory"], kb(
        [btn("Понятно, дальше ➡️", f"ex:{lid}")],
        [video],
        [btn("🤖 Спросить Кодика", f"ait:{lid}")],
        [btn("📚 К урокам", f"track:{LESSON_TRACK[lid]['id']}")],
    )


def example_screen(lid: str):
    l = LESSON_BY_ID[lid]
    text = (lesson_header(lid, 1) + code_block(l["code"], lid)
            + f"\n\n💡 <i>{esc(l['tip'])}</i>\n\n"
            f"Дальше — {len(l['quiz'])} задания. Отвечай с первой попытки, чтобы получить ⭐")
    return text, kb([btn("🧠 К практике", f"start:{lid}")], [btn("⬅️ К теории", f"lesson:{lid}")])


# ───────────────────────── движок заданий ─────────────────────────

def current_q(s: dict):
    lid, qi = s["items"][s["pos"]]
    return lid, qi, LESSON_BY_ID[lid]["quiz"][qi]


def question_screen(s: dict, hint: str | None = None):
    lid, qi, q = current_q(s)
    n, pos = len(s["items"]), s["pos"]
    if s["mode"] == "lesson":
        head = lesson_header(lid, 2)
    elif s["mode"] == "exam":
        t = TRACK_BY_ID[s["track"]]
        head = f"📝 <b>Контрольная · {t['title']}</b>\n<i>без подсказок, одна попытка</i>\n\n"
    else:
        head = f"🔁 <b>Работа над ошибками</b>\n<i>тема: {esc(LESSON_BY_ID[lid]['title'])}</i>\n\n"
    text = head + f"Задание {pos + 1} из {n}  {bar(pos, n, min(n * 2, 20))}\n\n"
    if hint:
        text += f"❌ Не совсем. Попробуй ещё раз!\n💡 <i>{esc(hint)}</i>\n\n"
    text += f"❓ <b>{esc(q['q'])}</b>"
    if q.get("code"):
        text += "\n" + code_block(q["code"], lid)

    rows = []
    if q.get("input"):
        text += "\n\n✍️ <i>Напиши ответ сообщением в чат</i>"
    else:
        rows = [[btn(f"{LETTERS[i]}) {o}", f"o:{i}")]
                for i, o in enumerate(q["options"]) if i not in s["excluded"]]
    rows.append([btn("🤷 Не знаю — покажи ответ", "skip")])
    if s["mode"] != "exam":
        rows.append([btn("🤖 Спросить Кодика", "aiq")])
    rows.append([btn("✖️ Выйти", "menu")])
    return text, kb(*rows)


def start_session(user_id: int, mode: str, items: list, lid: str | None = None, track: str | None = None):
    awaiting.pop(user_id, None)
    s = {"mode": mode, "items": items, "pos": 0, "correct": 0, "tries": 0, "excluded": set(),
         "msg": None, "lid": lid, "track": track, "revealed": False}
    _sessions[user_id] = s
    return s


async def ask(event, s: dict, hint: str | None = None):
    text, markup = question_screen(s, hint)
    sent = await show(event, text, markup)
    if sent:
        s["msg"] = (sent.chat.id, sent.message_id)


async def _drop_old_buttons(bot: Bot, s: dict):
    if s.get("msg"):
        try:
            await bot.edit_message_reply_markup(chat_id=s["msg"][0], message_id=s["msg"][1], reply_markup=None)
        except TelegramBadRequest:
            pass


async def handle_answer(event: Message | CallbackQuery, user_id: int, correct: bool,
                        given: str | None, skipped: bool = False):
    """Ответ: подсказка и вторая попытка → разбор с объяснением → следующее задание."""
    s = _sessions[user_id]
    if s["revealed"]:
        return await event.answer("Нажми «Дальше» ➡️") if isinstance(event, CallbackQuery) else None
    lid, qi, q = current_q(s)
    db.touch_streak(user_id)

    if not correct and not skipped and s["tries"] == 0 and s["mode"] != "exam":
        s["tries"] = 1  # первая ошибка: не раскрываем ответ, даём подсказку
        if not q.get("input") and given is not None:
            s["excluded"].add(int(given))
        if isinstance(event, Message):
            await _drop_old_buttons(event.bot, s)
        return await ask(event, s, hint=q.get("hint") or GENERIC_HINT)

    s["revealed"] = True
    first_try = correct and s["tries"] == 0
    if first_try:
        s["correct"] += 1
    if correct:
        db.remove_mistake(user_id, lid, qi)
    else:
        db.add_mistake(user_id, lid, qi)

    right = q["answers"][0] if q.get("input") else q["options"][q["answer"]]
    if correct:
        verdict = f"✅ <b>{random.choice(PRAISE)}</b>" + (" (со второй попытки)" if not first_try else "")
    elif skipped:
        verdict = "📘 <b>Разбираемся вместе</b>"
    else:
        verdict = "❌ <b>Ошибка.</b> Задание попадёт в «Работу над ошибками»."
    text = (f"{verdict}\n\n❓ {esc(q['q'])}\n"
            + (code_block(q["code"], lid) + "\n" if q.get("code") else "")
            + f"Правильный ответ: <b>{esc(right)}</b>\n\n💬 {esc(q['explain'])}")
    last = s["pos"] + 1 >= len(s["items"])
    markup = kb([btn("🏁 Итоги" if last else "Дальше ➡️", "next")])

    if isinstance(event, Message):
        await _drop_old_buttons(event.bot, s)
        sent = await event.answer(text, reply_markup=markup)
        s["msg"] = (sent.chat.id, sent.message_id)
    else:
        await show(event, text, markup)


async def finish(cb: CallbackQuery, user_id: int):
    s = _sessions.pop(user_id)
    total, correct = len(s["items"]), s["correct"]
    if s["mode"] == "review":
        return await _finish_review(cb, user_id, correct, total)
    if s["mode"] == "exam":
        return await _finish_exam(cb, user_id, s["track"], correct, total)

    lid = s["lid"]
    l, t = LESSON_BY_ID[lid], LESSON_TRACK[lid]
    was_passed = lid in passed_ids(user_id)
    gained = db.save_result(user_id, lid, correct, total)
    u = db.get_user(user_id)
    rank, to_next = rank_for(u["stars"])
    ok = is_passed(correct, total)
    idx = t["lessons"].index(l)
    is_last = idx == len(t["lessons"]) - 1

    if correct == total:
        head = "🏅 <b>Идеально! Все задания с первой попытки!</b>"
    elif ok:
        head = "✅ <b>Урок пройден!</b>"
    else:
        head = "📖 <b>Почти!</b> Реши с первой попытки хотя бы половину заданий. Повтори теорию — у тебя получится 💪"
    text = (
        f"{head}\n\n"
        f"Результат: <b>{correct}/{total}</b>  {'⭐' * correct}{'☆' * (total - correct)}\n"
        + (f"Новые звёзды: <b>+{gained} ⭐</b>\n" if gained else "")
        + ("🔓 Открыт следующий урок!\n" if ok and not was_passed and not is_last else "")
        + ("📝 Открыта контрольная по курсу!\n" if ok and not was_passed and
           all(x["id"] in passed_ids(user_id) for x in t["lessons"]) else "")
        + f"\nВсего: <b>{u['stars']} ⭐</b> · {rank} · 🔥 {db.current_streak(user_id)} дн."
        + (f"\nДо следующего звания: {to_next} ⭐" if to_next else "")
    )
    rows = []
    if ok and not is_last:
        rows.append([btn("➡️ Следующий урок", f"lesson:{t['lessons'][idx + 1]['id']}")])
    elif ok:
        rows.append([btn("📝 Контрольная по курсу", f"exam:{t['id']}")])
    else:
        rows.append([btn("📖 Повторить теорию", f"lesson:{lid}")])
    rows.append([btn("🔁 Ещё раз", f"start:{lid}"), btn("📚 К урокам", f"track:{t['id']}")])
    await show(cb, text, kb(*rows))

    extra = ["homework"] if ok and lid in classroom.homework_lessons(user_id) else []
    await awards.grant(cb.bot, user_id, extra)


async def _finish_review(cb: CallbackQuery, user_id: int, correct: int, total: int):
    left = len(db.mistakes(user_id))
    text = (f"🔁 <b>Работа над ошибками завершена</b>\n\n"
            f"С первой попытки: <b>{correct}/{total}</b>\n"
            + ("🎉 Все ошибки исправлены!" if not left else f"Осталось на повторение: {left}"))
    await show(cb, text, kb([btn("🔁 Продолжить", "review")] if left else [], [btn("🏠 Меню", "menu")]))
    await awards.grant(cb.bot, user_id, [] if left else ["review_clean"])


async def _finish_exam(cb: CallbackQuery, user_id: int, tid: str, correct: int, total: int):
    t = TRACK_BY_ID[tid]
    prev = db.save_exam(user_id, tid, correct, total)
    ok = correct >= total * EXAM_PASS
    first_pass = ok and prev < total * EXAM_PASS
    if first_pass:
        db.add_stars(user_id, 5)
    pct = round(100 * correct / total)
    text = (
        ("🎓 <b>Контрольная сдана!</b>" if ok else "📖 <b>Пока не сдано.</b> Нужно 70% — повтори уроки и попробуй снова!")
        + f"\n\n{t['emoji']} {t['title']}\nРезультат: <b>{correct}/{total}</b> · {pct}%  {bar(correct, total)}"
        + ("\n\n🎁 Бонус: <b>+5 ⭐</b>" if first_pass else "")
        + ("\n📜 Держи сертификат 👇" if ok else "")
    )
    await show(cb, text, kb([btn("🔁 Пересдать", f"exstart:{tid}"), btn("🏠 Меню", "menu")]))
    if ok:
        u = db.get_user(user_id)
        png = make_certificate(u["name"], t["title"], grades_label(t), correct, total, t["color"])
        await cb.message.answer_document(BufferedInputFile(png, filename=f"Сертификат_{tid}.png"),
                                         caption=f"📜 Сертификат · {esc(t['title'])}")
    await awards.grant(cb.bot, user_id)


def _norm(s: str) -> str:
    return " ".join(s.strip().strip("\"'«»").lower().replace(",", ".").split())


# ───────────────────────────── команды ─────────────────────────────

@dp.message(CommandStart())
async def cmd_start(message: Message):
    u = ensure_user(message.from_user)
    if not u["grade"]:
        await show(
            message,
            f"🎓 <b>Добро пожаловать в Код-класс!</b>\n<i>{esc(SCHOOL_NAME)}</i>\n\n"
            "Научишься программировать — от первых алгоритмов до задач ЕГЭ.\n\n"
            "📖 короткие уроки · 🧠 практика · 🔁 работа над ошибками\n"
            "📝 контрольные и сертификаты · 🏫 классы и ДЗ\n"
            "⭐ звёзды · 🎖 значки · 🔥 серия дней · 🥇 рейтинг",
            kb(),
            banner="main",
        )
        text, markup = grade_screen()
        await show(message, text, markup, banner="grades")
    else:
        text, markup = menu_screen(message.from_user.id)
        await show(message, text, markup, banner="main")


@dp.message(Command("menu"))
async def cmd_menu(message: Message):
    _sessions.pop(message.from_user.id, None)
    awaiting.pop(message.from_user.id, None)
    if not ensure_user(message.from_user)["grade"]:
        return await cmd_start(message)
    text, markup = menu_screen(message.from_user.id)
    await show(message, text, markup, banner="main")


@dp.message(Command("lessons"))
async def cmd_lessons(message: Message):
    if not ensure_user(message.from_user)["grade"]:
        return await cmd_start(message)
    track = user_track(message.from_user.id)
    text, markup = track_screen(message.from_user.id, track)
    await show(message, text, markup, banner=f"track_{track['id']}")


@dp.message(Command("top"))
async def cmd_top(message: Message):
    ensure_user(message.from_user)
    text, markup = top_screen(message.from_user.id, "all")
    await show(message, text, markup, banner="top")


@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "ℹ️ <b>Команды</b>\n\n/start — начать\n/menu — главное меню\n"
        "/lessons — уроки моего класса\n/top — рейтинг\n/help — помощь"
        + ("\n\n👩‍🏫 <b>Учителю</b>\n/teacher — кабинет учителя\n/broadcast текст — объявление всем"
           if is_teacher(message.from_user.id) else "")
    )


# ───────────────────────────── навигация ─────────────────────────────

@dp.callback_query(F.data.startswith("grade:"))
async def cb_grade(cb: CallbackQuery):
    ensure_user(cb.from_user)
    db.set_grade(cb.from_user.id, int(cb.data.split(":")[1]))
    text, markup = menu_screen(cb.from_user.id)
    await show(cb, text, markup, banner="main")


@dp.callback_query(F.data == "chgrade")
async def cb_chgrade(cb: CallbackQuery):
    text, markup = grade_screen()
    await show(cb, text, markup, banner="grades")


@dp.callback_query(F.data == "menu")
async def cb_menu(cb: CallbackQuery):
    _sessions.pop(cb.from_user.id, None)
    awaiting.pop(cb.from_user.id, None)
    if not ensure_user(cb.from_user)["grade"]:
        return await cb_chgrade(cb)
    text, markup = menu_screen(cb.from_user.id)
    await show(cb, text, markup, banner="main")


@dp.callback_query(F.data == "tracks")
async def cb_tracks(cb: CallbackQuery):
    mine = user_track(cb.from_user.id)["id"]
    rows = [[btn(f"{t['emoji']} {t['title']} · {grades_label(t)}" + ("  ← твой" if t["id"] == mine else ""),
                 f"track:{t['id']}")] for t in TRACKS]
    rows.append([btn("🏠 Меню", "menu")])
    await show(cb, "🗂 <b>Все курсы школы</b>\n\nМожно повторить материал младших классов "
                   "или заглянуть вперёд 🚀", kb(*rows), banner="grades")


@dp.callback_query(F.data.startswith("track:"))
async def cb_track(cb: CallbackQuery):
    track = TRACK_BY_ID[cb.data.split(":")[1]]
    text, markup = track_screen(cb.from_user.id, track)
    await show(cb, text, markup, banner=f"track_{track['id']}")


@dp.callback_query(F.data.startswith("lesson:"))
async def cb_lesson(cb: CallbackQuery):
    lid = cb.data.split(":")[1]
    ensure_user(cb.from_user)
    _sessions.pop(cb.from_user.id, None)
    passed = passed_ids(cb.from_user.id)
    # домашнее задание учителя открывается сразу, даже если урок ещё «закрыт»
    if not is_unlocked(lid, passed) and lid not in classroom.homework_lessons(cb.from_user.id):
        return await cb.answer("🔒 Сначала пройди предыдущий урок!", show_alert=True)
    text, markup = theory_screen(lid)
    await show(cb, text, markup)


@dp.callback_query(F.data.startswith("ex:"))
async def cb_example(cb: CallbackQuery):
    text, markup = example_screen(cb.data.split(":")[1])
    await show(cb, text, markup)


# ───────────────────────────── помощник «Кодик» ─────────────────────────────
_ai_history: dict[int, list] = {}
AI_END = kb([btn("✅ Спасибо, закончить", "aiend")])


async def _ai_start(cb: CallbackQuery, lid: str, qi: str):
    awaiting[cb.from_user.id] = ("ai", f"{lid}:{qi}")
    _ai_history[cb.from_user.id] = []
    await cb.answer()
    await cb.message.answer(
        "🤖 <b>Кодик на связи!</b> Задай вопрос по уроку — я помогу подсказкой, но готовый ответ не скажу: "
        "ты справишься сам 💪\n\n<i>Напиши вопрос сообщением.</i>", reply_markup=AI_END)


@dp.callback_query(F.data == "aiq")
async def cb_ai_question(cb: CallbackQuery):
    s = _sessions.get(cb.from_user.id)
    if not s or s["mode"] == "exam":
        return await cb.answer("Сейчас помощник недоступен", show_alert=True)
    lid, qi, _ = current_q(s)
    await _ai_start(cb, lid, str(qi))


@dp.callback_query(F.data.startswith("ait:"))
async def cb_ai_theory(cb: CallbackQuery):
    await _ai_start(cb, cb.data.split(":")[1], "")


@dp.callback_query(F.data == "aiend")
async def cb_ai_end(cb: CallbackQuery):
    awaiting.pop(cb.from_user.id, None)
    _ai_history.pop(cb.from_user.id, None)
    await cb.answer("Кодик ждёт тебя снова!")
    s = _sessions.get(cb.from_user.id)
    if s:
        return await ask(cb.message, s)
    await cb.message.edit_reply_markup(reply_markup=None)


async def _ai_reply(message: Message, arg: str):
    uid = message.from_user.id
    lid, _, qi = arg.partition(":")
    hist = _ai_history.setdefault(uid, [])
    await message.bot.send_chat_action(message.chat.id, "typing")
    u = db.get_user(uid)
    answer = await assistant.ask(uid, u["grade"], message.text, lid, int(qi) if qi else None, hist)
    hist += [{"role": "user", "text": message.text}, {"role": "model", "text": answer}]
    del hist[:-8]
    awaiting[uid] = ("ai", arg)  # диалог продолжается, пока ученик не нажмёт «закончить»
    try:
        await message.answer(answer, parse_mode=None, reply_markup=AI_END)
    except TelegramBadRequest:
        await message.answer("Не получилось отправить ответ, спроси ещё раз 🙂", reply_markup=AI_END)


# ───────────────────────────── практика ─────────────────────────────

@dp.callback_query(F.data.startswith("start:"))
async def cb_start_quiz(cb: CallbackQuery):
    lid = cb.data.split(":")[1]
    items = [(lid, i) for i in range(len(LESSON_BY_ID[lid]["quiz"]))]
    await ask(cb, start_session(cb.from_user.id, "lesson", items, lid=lid))


@dp.callback_query(F.data == "review")
async def cb_review(cb: CallbackQuery):
    items = db.mistakes(cb.from_user.id)
    if not items:
        return await cb.answer("Ошибок нет — ты молодец! 🎉", show_alert=True)
    random.shuffle(items)
    await ask(cb, start_session(cb.from_user.id, "review", items[:5]))


@dp.callback_query(F.data.startswith("exam:"))
async def cb_exam(cb: CallbackQuery):
    t = TRACK_BY_ID[cb.data.split(":")[1]]
    passed = passed_ids(cb.from_user.id)
    if not all(l["id"] in passed for l in t["lessons"]):
        return await cb.answer("🔒 Контрольная откроется, когда пройдёшь все уроки курса", show_alert=True)
    best = db.exams(cb.from_user.id).get(t["id"])
    n = min(EXAM_SIZE, sum(len(l["quiz"]) for l in t["lessons"]))
    await show(cb,
               f"📝 <b>Контрольная · {t['title']}</b>\n\n"
               f"• {n} случайных заданий по всему курсу\n"
               "• без подсказок, одна попытка на задание\n"
               f"• чтобы сдать, нужно {int(EXAM_PASS * 100)}%\n"
               "• за первую сдачу — <b>+5 ⭐</b> и 📜 сертификат"
               + (f"\n\nТвой лучший результат: <b>{best[0]}/{best[1]}</b>" if best else ""),
               kb([btn("🚀 Начать", f"exstart:{t['id']}")], [btn("⬅️ Назад", f"track:{t['id']}")]),
               banner=f"track_{t['id']}")


@dp.callback_query(F.data.startswith("exstart:"))
async def cb_exstart(cb: CallbackQuery):
    t = TRACK_BY_ID[cb.data.split(":")[1]]
    pool = [(l["id"], i) for l in t["lessons"] for i in range(len(l["quiz"]))]
    items = random.sample(pool, min(EXAM_SIZE, len(pool)))
    await ask(cb, start_session(cb.from_user.id, "exam", items, track=t["id"]))


async def _expired(cb: CallbackQuery):
    await show(cb, "⌛ Задание устарело. Начни заново из меню 🙂", kb([btn("🏠 Меню", "menu")]))


@dp.callback_query(F.data.startswith("o:"))
async def cb_option(cb: CallbackQuery):
    s = _sessions.get(cb.from_user.id)
    if not s:
        return await _expired(cb)
    _, _, q = current_q(s)
    if q.get("input"):
        return await cb.answer("Напиши ответ сообщением ✍️")
    opt = cb.data.split(":")[1]
    await handle_answer(cb, cb.from_user.id, int(opt) == q["answer"], opt)


@dp.callback_query(F.data == "skip")
async def cb_skip(cb: CallbackQuery):
    if not _sessions.get(cb.from_user.id):
        return await _expired(cb)
    await handle_answer(cb, cb.from_user.id, False, None, skipped=True)


@dp.callback_query(F.data == "next")
async def cb_next(cb: CallbackQuery):
    s = _sessions.get(cb.from_user.id)
    if not s:
        return await _expired(cb)
    s["pos"] += 1
    s["tries"], s["excluded"], s["revealed"] = 0, set(), False
    if s["pos"] >= len(s["items"]):
        return await finish(cb, cb.from_user.id)
    await ask(cb, s)


# ───────────────────────────── прогресс, значки, рейтинг ─────────────────────────────

@dp.callback_query(F.data == "progress")
async def cb_progress(cb: CallbackQuery):
    uid = cb.from_user.id
    u = db.get_user(uid)
    results = db.lesson_results(uid)
    passed = passed_ids(uid)
    exams = db.exams(uid)
    rank, to_next = rank_for(u["stars"])
    mine = track_for_grade(u["grade"])["id"]
    lines = []
    for t in TRACKS:
        done = sum(1 for l in t["lessons"] if l["id"] in passed)
        if done or t["id"] == mine:
            ex = exams.get(t["id"])
            lines.append(f"{t['emoji']} {t['title']}\n{bar(done, len(t['lessons']))} {done}/{len(t['lessons'])}"
                         + (f" · 📝 {ex[0]}/{ex[1]}" if ex else ""))
    got = db.achievements(uid)
    badges = " ".join(ACHIEVEMENTS[c][0] for c in ACHIEVEMENTS if c in got) or "пока нет"
    perfect = sum(1 for b, tot in results.values() if b == tot)
    text = (
        f"🏆 <b>Прогресс · {esc(u['name'])}</b>\n\n"
        f"⭐ <b>{u['stars']}</b> · 🎖 <b>{rank}</b>"
        + (f"\n⏫ До следующего звания: {to_next} ⭐" if to_next else "")
        + f"\n🔥 Серия: <b>{db.current_streak(uid)} дн.</b>"
        + f"\n✅ Уроков: <b>{len(passed)}</b> · 🏅 без ошибок: <b>{perfect}</b>"
        + f"\n🔁 На повторении: <b>{len(db.mistakes(uid))}</b>"
        + f"\n\n🎖 Значки {len(got)}/{len(ACHIEVEMENTS)}: {badges}\n\n"
        + "\n\n".join(lines)
    )
    await show(cb, text[:1024], kb([btn("🎖 Все значки", "badges")],
                                   [btn("📚 Мои уроки", f"track:{mine}"), btn("🏠 Меню", "menu")]),
               banner="progress")


@dp.callback_query(F.data == "badges")
async def cb_badges(cb: CallbackQuery):
    got = db.achievements(cb.from_user.id)
    lines = [(f"{e} <b>{esc(t)}</b>" if c in got else f"🔒 <s>{esc(t)}</s>") + f"\n<i>{esc(d)}</i>"
             for c, (e, t, d) in ACHIEVEMENTS.items()]
    await show(cb, f"🎖 <b>Значки · {len(got)}/{len(ACHIEVEMENTS)}</b>\n\n" + "\n".join(lines),
               kb([btn("⬅️ Прогресс", "progress"), btn("🏠 Меню", "menu")]))


def top_screen(user_id: int, mode: str):
    medals = ["🥇", "🥈", "🥉"]
    cls = db.user_class(user_id)
    if mode == "week":
        title, rows = "📅 Рейтинг недели", db.top_week(10)
        note = "\n\n<i>Обнуляется каждый понедельник — у всех равные шансы!</i>"
    elif mode == "class" and cls:
        title, rows, note = f"🏫 Рейтинг класса «{esc(cls['name'])}»", db.top_class(cls["code"], 15), ""
    else:
        mode, title, rows, note = "all", "🥇 Рейтинг школы", db.top(10), ""
    lines = []
    for i, r in enumerate(rows):
        place = medals[i] if i < 3 else f"{i + 1}."
        me = " ← ты" if r["id"] == user_id else ""
        grade = f" · {r['grade']} кл." if r["grade"] else ""
        lines.append(f"{place} <b>{esc(r['name'] or 'Ученик')}</b>{grade} — {r['stars']} ⭐{me}")
    text = f"<b>{title}</b>\n\n" + ("\n".join(lines) if lines else "Пока пусто — стань первым! 🚀") + note
    tabs = [btn(("• " if mode == m else "") + label, f"top:{m}")
            for m, label in (("all", "Школа"), ("week", "Неделя"), ("class", "Класс")) if m != "class" or cls]
    return text[:1024], kb(tabs, [btn("🏠 Меню", "menu")])


@dp.callback_query(F.data.startswith("top:"))
async def cb_top(cb: CallbackQuery):
    text, markup = top_screen(cb.from_user.id, cb.data.split(":")[1])
    await show(cb, text, markup, banner="top")


# ───────────────────────────── задача дня ─────────────────────────────

def _daily_question(user_id: int):
    """Одна задача на день (с вариантами ответа), каждый день новая."""
    track = user_track(user_id)
    pool = [(l, q) for l in track["lessons"] for q in l["quiz"] if not q.get("input")]
    seed = int(hashlib.md5(f"{date.today()}-{user_id}".encode()).hexdigest(), 16)
    return pool[seed % len(pool)]


@dp.callback_query(F.data == "daily")
async def cb_daily(cb: CallbackQuery):
    if db.daily_done(cb.from_user.id):
        return await show(cb, "🎯 <b>Задача дня уже решена!</b>\n\nВозвращайся завтра за новой 🌙",
                          kb([btn("🏠 Меню", "menu")]), banner="daily")
    l, q = _daily_question(cb.from_user.id)
    rows = [[btn(f"{LETTERS[i]}) {o}", f"d:{i}")] for i, o in enumerate(q["options"])]
    rows.append([btn("🏠 Меню", "menu")])
    await show(cb, f"🎯 <b>Задача дня</b> · <i>{esc(l['title'])}</i>\n\n❓ <b>{esc(q['q'])}</b>\n\n"
                   "Верный ответ — <b>+1 ⭐</b>. Попытка одна!", kb(*rows), banner="daily")


@dp.callback_query(F.data.startswith("d:"))
async def cb_daily_answer(cb: CallbackQuery):
    if db.daily_done(cb.from_user.id):
        return await cb.answer("Сегодня задача уже решена 🙂", show_alert=True)
    l, q = _daily_question(cb.from_user.id)
    ok = int(cb.data.split(":")[1]) == q["answer"]
    db.mark_daily(cb.from_user.id)
    db.touch_streak(cb.from_user.id)
    if ok:
        db.add_stars(cb.from_user.id, 1)
    text = (("🎉 <b>Верно! +1 ⭐</b>" if ok else "😕 <b>Мимо!</b> Завтра получится.")
            + f"\n\n❓ {esc(q['q'])}\nОтвет: <b>{esc(q['options'][q['answer']])}</b>\n💬 {esc(q['explain'])}")
    await show(cb, text, kb([btn(f"📖 Урок «{l['title']}»", f"lesson:{l['id']}")], [btn("🏠 Меню", "menu")]),
               banner="daily")
    await awards.grant(cb.bot, cb.from_user.id)


# ───────────────────────────── справочник, настройки, о боте ─────────────────────────────

@dp.callback_query(F.data == "glossary")
async def cb_glossary(cb: CallbackQuery):
    lines = [f"🔹 <b>{esc(term)}</b> — {esc(desc)}" for term, desc in GLOSSARY]
    await show(cb, "📖 <b>Справочник программиста</b>\n\n" + "\n".join(lines), kb([btn("🏠 Меню", "menu")]))


@dp.callback_query(F.data == "settings")
async def cb_settings(cb: CallbackQuery):
    u = db.get_user(cb.from_user.id)
    on = bool(u["remind"])
    await show(cb,
               f"⚙️ <b>Настройки</b>\n\n🎒 Класс: <b>{u['grade']}</b>\n"
               f"🔔 Напоминания: <b>{'включены' if on else 'выключены'}</b>\n"
               f"<i>Пришлю напоминание около {REMIND_HOUR}:00, если сегодня ещё не занимался(-ась).</i>",
               kb([btn("🔄 Сменить класс", "chgrade")],
                  [btn("🔕 Выключить напоминания" if on else "🔔 Включить напоминания", "remind")],
                  [btn("🏠 Меню", "menu")]),
               banner="main")


@dp.callback_query(F.data == "remind")
async def cb_remind(cb: CallbackQuery):
    db.toggle_remind(cb.from_user.id)
    await cb_settings(cb)


@dp.callback_query(F.data == "about")
async def cb_about(cb: CallbackQuery):
    await show(
        cb,
        "ℹ️ <b>Как учиться в Код-классе</b>\n\n"
        "1️⃣ <b>Теория</b> → 2️⃣ <b>Пример</b> → 3️⃣ <b>Практика</b>\n\n"
        "❌ Ошибся? Подсказка и вторая попытка.\n"
        "⭐ Звезда — за ответ с первой попытки.\n"
        "🔓 Урок засчитан, если половина заданий решена с первой попытки.\n"
        "🔁 Ошибки попадают в «Работу над ошибками».\n"
        "📝 После курса — контрольная и 📜 сертификат.\n"
        "🏫 Вступи в класс по коду учителя — там ДЗ и рейтинг класса.\n"
        "🔥 Занимайся каждый день, чтобы росла серия!\n\n"
        "Запускать код: scratch.mit.edu · online-python.com",
        kb([btn("🏠 Меню", "menu")]),
        banner="main",
    )


# ───────────────────────────── для учителя ─────────────────────────────

@dp.message(Command("teacher"))
async def cmd_teacher(message: Message):
    if not is_teacher(message.from_user.id):
        return await message.answer("Эта команда только для учителей. Попросите администратора "
                                    f"добавить ваш ID <code>{message.from_user.id}</code> в ADMIN_IDS.")
    ensure_user(message.from_user)
    await message.answer("👩‍🏫 Кабинет учителя", reply_markup=kb([btn("Открыть", "teacher")]))


@dp.message(Command("broadcast"), F.from_user.id.in_(ADMIN_IDS))
async def cmd_broadcast(message: Message, command: CommandObject, bot: Bot):
    if not command.args:
        return await message.answer("Использование: <code>/broadcast текст объявления</code>")
    n = await classroom._broadcast(bot, db.all_user_ids(), f"📢 <b>Объявление</b>\n\n{esc(command.args)}")
    await message.answer(f"✅ Отправлено: {n}")


@dp.message(Command("myid"))
async def cmd_myid(message: Message):
    await message.answer(f"Твой Telegram ID: <code>{message.from_user.id}</code>")


# ───────────────────── текстовый ввод ─────────────────────

@dp.message(F.text)
async def on_text(message: Message):
    uid = message.from_user.id
    ensure_user(message.from_user)
    if uid in awaiting:
        kind, arg = awaiting.pop(uid)
        if kind == "ai":
            return await _ai_reply(message, arg)
        return await classroom.handle_text(message, kind, arg)
    s = _sessions.get(uid)
    if s:
        _, _, q = current_q(s)
        if q.get("input") and not s["revealed"]:
            ok = _norm(message.text) in {_norm(a) for a in q["answers"]}
            return await handle_answer(message, uid, ok, message.text)
    await message.answer("Нажми /menu, чтобы открыть меню 👇")


# ───────────────────────────── напоминания ─────────────────────────────

async def reminders_loop(bot: Bot):
    """Раз в 5 минут: в час REMIND_HOUR напоминаем тем, кто сегодня не занимался (как Duolingo)."""
    while True:
        try:
            if datetime.now().hour == REMIND_HOUR:
                for u in db.users_to_remind():
                    streak = db.current_streak(u["id"])
                    text = (f"🔥 Твоя серия <b>{streak} дн.</b> под угрозой! Реши хотя бы одно задание сегодня."
                            if streak else "📚 Пора позаниматься! 5 минут программирования в день — и ты станешь профи 💪")
                    try:
                        await bot.send_message(u["id"], text, reply_markup=kb([btn("▶️ Заниматься", "menu")]))
                    except (TelegramForbiddenError, TelegramBadRequest):
                        pass
                    db.mark_reminded(u["id"])
                    await asyncio.sleep(0.05)
        except Exception:
            logging.exception("Ошибка в напоминаниях")
        await asyncio.sleep(300)


async def main():
    if not BOT_TOKEN:
        raise SystemExit("❗ Укажите BOT_TOKEN в файле .env (получить у @BotFather)")
    # если выход в интернет идёт через прокси (школьная сеть, сервер) — берём его из HTTPS_PROXY
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or None
    session = AiohttpSession(proxy=proxy) if proxy else None
    bot = Bot(BOT_TOKEN, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await bot.set_my_commands([
        BotCommand(command="start", description="🎓 Начать"),
        BotCommand(command="menu", description="🏠 Главное меню"),
        BotCommand(command="lessons", description="📚 Мои уроки"),
        BotCommand(command="top", description="🥇 Рейтинг"),
        BotCommand(command="help", description="ℹ️ Помощь"),
    ])
    asyncio.create_task(reminders_loop(bot))
    if WEB_PORT:
        await webapp_server.start(bot, WEB_PORT)
        logging.info("Mini App сервер: http://0.0.0.0:%s", WEB_PORT)
    if WEBAPP_URL:  # кнопка «Код-класс» рядом с полем ввода
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Код-класс", web_app=WebAppInfo(url=WEBAPP_URL)))
    logging.info("Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
