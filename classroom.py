"""Классы, кабинет учителя, домашние задания, вопросы учителю (как на ЯКласс / Учи.ру)."""
import asyncio
import random
from datetime import date, timedelta

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import CallbackQuery, Message

import awards
import db
from config import ADMIN_IDS
from content import LESSON_BY_ID, LESSON_TRACK, TRACK_BY_ID, TRACKS, grades_label
from ui import awaiting, bar, btn, esc, is_teacher, kb, passed_ids, show

router = Router()
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # без похожих O/0, I/1


def _new_code() -> str:
    while True:
        code = "".join(random.choice(CODE_ALPHABET) for _ in range(6))
        if not db.get_class(code):
            return code


def _fmt_date(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d.%m")


def student_homework(user_id: int) -> list[tuple]:
    """[(hw, lesson, done)] — домашние задания ученика."""
    cls = db.user_class(user_id)
    if not cls:
        return []
    passed = passed_ids(user_id)
    return [(hw, LESSON_BY_ID[hw["lesson_id"]], hw["lesson_id"] in passed)
            for hw in db.class_homework(cls["code"]) if hw["lesson_id"] in LESSON_BY_ID]


def homework_lessons(user_id: int) -> set[str]:
    return {hw["lesson_id"] for hw, _, _ in student_homework(user_id)}


async def _broadcast(bot: Bot, user_ids, text: str, markup=None) -> int:
    ok = 0
    for uid in user_ids:
        try:
            await bot.send_message(uid, text, reply_markup=markup)
            ok += 1
        except (TelegramForbiddenError, TelegramBadRequest):
            pass
        await asyncio.sleep(0.05)  # лимиты Telegram
    return ok


# ═══════════════════════ ученик ═══════════════════════

@router.callback_query(F.data == "myclass")
async def cb_myclass(cb: CallbackQuery):
    cls = db.user_class(cb.from_user.id)
    if not cls:
        return await show(
            cb,
            "🏫 <b>Мой класс</b>\n\nТы пока не в классе.\n\n"
            "Попроси у учителя <b>код класса</b> (6 символов) — и ты увидишь домашние задания, "
            "рейтинг одноклассников и сможешь задавать вопросы учителю.",
            kb([btn("🔑 Ввести код класса", "join")],
               [btn("✉️ Вопрос учителю", "ask")],
               [btn("🏠 Меню", "menu")]),
            banner="grades",
        )

    hws = student_homework(cb.from_user.id)
    today = date.today().isoformat()
    hw_lines, rows = [], []
    for hw, l, done in hws[:8]:
        if done:
            mark = "✅"
        elif hw["due"] < today:
            mark = "⚠️ просрочено"
        else:
            mark = f"⏳ до {_fmt_date(hw['due'])}"
        hw_lines.append(f"{l['emoji']} {esc(l['title'])} — {mark}")
        if not done:
            rows.append([btn(f"📌 Сделать: {l['title']}", f"lesson:{l['id']}")])

    top = db.top_class(cls["code"], 10)
    medals = ["🥇", "🥈", "🥉"]
    top_lines = [f"{medals[i] if i < 3 else f'{i + 1}.'} {esc(r['name'])} — {r['stars']} ⭐"
                 + (" ← ты" if r["id"] == cb.from_user.id else "") for i, r in enumerate(top)]
    text = (
        f"🏫 <b>Класс «{esc(cls['name'])}»</b>\n\n"
        f"📌 <b>Домашние задания</b>\n" + ("\n".join(hw_lines) if hw_lines else "Пока нет 🎉")
        + "\n\n🥇 <b>Рейтинг класса</b>\n" + "\n".join(top_lines)
    )
    rows += [[btn("✉️ Вопрос учителю", "ask")],
             [btn("🚪 Выйти из класса", "leave"), btn("🏠 Меню", "menu")]]
    await show(cb, text, kb(*rows), banner="grades")


@router.callback_query(F.data == "join")
async def cb_join(cb: CallbackQuery):
    awaiting[cb.from_user.id] = ("join", None)
    await show(cb, "🔑 Напиши <b>код класса</b> сообщением (например, <code>K7B2QX</code>):",
               kb([btn("✖️ Отмена", "myclass")]))


@router.callback_query(F.data == "leave")
async def cb_leave(cb: CallbackQuery):
    db.leave_class(cb.from_user.id)
    await cb.answer("Ты вышел из класса", show_alert=True)
    await cb_myclass(cb)


@router.callback_query(F.data == "ask")
async def cb_ask(cb: CallbackQuery):
    awaiting[cb.from_user.id] = ("ask", None)
    await show(cb, "✉️ <b>Вопрос учителю</b>\n\nНапиши свой вопрос одним сообщением. "
                   "Учитель ответит прямо здесь, в боте.", kb([btn("✖️ Отмена", "menu")]))


# ═══════════════════════ учитель ═══════════════════════

@router.callback_query(F.data == "teacher")
async def cb_teacher(cb: CallbackQuery):
    if not is_teacher(cb.from_user.id):
        return await cb.answer("Только для учителей", show_alert=True)
    classes = db.teacher_classes(cb.from_user.id)
    rows = [[btn(f"🏫 {c['name']} · {c['cnt']} уч.", f"cls:{c['code']}")] for c in classes]
    rows += [[btn("➕ Создать класс", "newclass")], [btn("📊 Статистика школы", "tstats")], [btn("🏠 Меню", "menu")]]
    await show(cb, "👩‍🏫 <b>Кабинет учителя</b>\n\n"
                   "Создайте класс, отправьте ученикам код — и следите за прогрессом, "
                   "задавайте домашние задания и пишите объявления.", kb(*rows), banner="progress")


@router.callback_query(F.data == "newclass")
async def cb_newclass(cb: CallbackQuery):
    if not is_teacher(cb.from_user.id):
        return await cb.answer()
    awaiting[cb.from_user.id] = ("newclass", None)
    await show(cb, "✏️ Напишите название класса (например, <b>7А</b> или <b>Кружок Python</b>):",
               kb([btn("✖️ Отмена", "teacher")]))


@router.callback_query(F.data == "tstats")
async def cb_tstats(cb: CallbackQuery):
    if not is_teacher(cb.from_user.id):
        return await cb.answer()
    rows = db.stats_by_grade()
    total = sum(r["cnt"] for r in rows)
    lines = [f"{r['grade'] or '—'} кл.: {r['cnt']} учен. · {r['stars']} ⭐" for r in rows]
    await show(cb, f"📊 <b>Статистика школы</b>\n\nВсего учеников: <b>{total}</b>\n\n" + "\n".join(lines),
               kb([btn("⬅️ Назад", "teacher")]))


def _own_class(cb: CallbackQuery, code: str):
    cls = db.get_class(code)
    return cls if cls and (cls["teacher_id"] == cb.from_user.id or cb.from_user.id in ADMIN_IDS) else None


@router.callback_query(F.data.startswith("cls:"))
async def cb_class(cb: CallbackQuery):
    code = cb.data.split(":")[1]
    cls = _own_class(cb, code)
    if not cls:
        return await cb.answer("Класс не найден", show_alert=True)
    members = db.class_members(code)
    lines = []
    for m in sorted(members, key=lambda m: -m["stars"]):
        n = len(passed_ids(m["id"]))
        last = _fmt_date(m["last_day"]) if m["last_day"] else "—"
        lines.append(f"• <b>{esc(m['name'])}</b> — {m['stars']}⭐ · уроков {n} · 🔥{db.current_streak(m['id'])} · был {last}")
    text = (
        f"🏫 <b>{esc(cls['name'])}</b>\n"
        f"🔑 Код для учеников: <code>{code}</code>\n"
        f"👥 Учеников: {len(members)}\n\n"
        + ("\n".join(lines) if lines else "Пока никого. Отправьте ученикам код класса 👆")
    )
    if len(text) > 3900:
        text = text[:3900] + "\n…"
    await show(cb, text, kb(
        [btn("📌 Задать ДЗ", f"hwnew:{code}"), btn("📋 Список ДЗ", f"hwlist:{code}")],
        [btn("📢 Написать классу", f"cmsg:{code}")],
        [btn("🗑 Удалить класс", f"cdel:{code}"), btn("⬅️ Классы", "teacher")],
    ))


@router.callback_query(F.data.startswith("cdel:"))
async def cb_cdel(cb: CallbackQuery):
    code = cb.data.split(":")[1]
    if not _own_class(cb, code):
        return await cb.answer()
    await show(cb, "🗑 Точно удалить класс? Ученики останутся в боте, но выйдут из класса, ДЗ удалятся.",
               kb([btn("Да, удалить", f"cdel2:{code}"), btn("Отмена", f"cls:{code}")]))


@router.callback_query(F.data.startswith("cdel2:"))
async def cb_cdel2(cb: CallbackQuery):
    code = cb.data.split(":")[1]
    if _own_class(cb, code):
        db.delete_class(code)
    await cb_teacher(cb)


@router.callback_query(F.data.startswith("cmsg:"))
async def cb_cmsg(cb: CallbackQuery):
    code = cb.data.split(":")[1]
    if not _own_class(cb, code):
        return await cb.answer()
    awaiting[cb.from_user.id] = ("classmsg", code)
    await show(cb, "📢 Напишите объявление для класса одним сообщением:", kb([btn("✖️ Отмена", f"cls:{code}")]))


# ---------- домашние задания ----------

@router.callback_query(F.data.startswith("hwnew:"))
async def cb_hwnew(cb: CallbackQuery):
    code = cb.data.split(":")[1]
    if not _own_class(cb, code):
        return await cb.answer()
    rows = [[btn(f"{t['emoji']} {t['title']} · {grades_label(t)}", f"hwt:{code}:{t['id']}")] for t in TRACKS]
    rows.append([btn("⬅️ Назад", f"cls:{code}")])
    await show(cb, "📌 <b>Новое ДЗ</b> · шаг 1/3\n\nВыберите курс:", kb(*rows))


@router.callback_query(F.data.startswith("hwt:"))
async def cb_hwt(cb: CallbackQuery):
    _, code, tid = cb.data.split(":")
    rows = [[btn(f"{i}. {l['emoji']} {l['title']}", f"hwl:{code}:{l['id']}")]
            for i, l in enumerate(TRACK_BY_ID[tid]["lessons"], 1)]
    rows.append([btn("⬅️ Назад", f"hwnew:{code}")])
    await show(cb, "📌 <b>Новое ДЗ</b> · шаг 2/3\n\nВыберите урок:", kb(*rows))


@router.callback_query(F.data.startswith("hwl:"))
async def cb_hwl(cb: CallbackQuery):
    _, code, lid = cb.data.split(":")
    await show(cb, f"📌 <b>Новое ДЗ</b> · шаг 3/3\n\nУрок: <b>{esc(LESSON_BY_ID[lid]['title'])}</b>\n\nСрок сдачи:",
               kb([btn("Завтра", f"hwd:{code}:{lid}:1"), btn("3 дня", f"hwd:{code}:{lid}:3")],
                  [btn("Неделя", f"hwd:{code}:{lid}:7"), btn("2 недели", f"hwd:{code}:{lid}:14")],
                  [btn("⬅️ Назад", f"hwt:{code}:{LESSON_TRACK[lid]['id']}")]))


@router.callback_query(F.data.startswith("hwd:"))
async def cb_hwd(cb: CallbackQuery, bot: Bot):
    _, code, lid, days = cb.data.split(":")
    cls = _own_class(cb, code)
    if not cls:
        return await cb.answer()
    due = (date.today() + timedelta(days=int(days))).isoformat()
    db.add_homework(code, lid, due)
    l = LESSON_BY_ID[lid]
    n = await _broadcast(
        bot, [m["id"] for m in db.class_members(code)],
        f"📌 <b>Новое домашнее задание!</b>\n\n{l['emoji']} <b>{esc(l['title'])}</b>\n"
        f"Срок: до <b>{_fmt_date(due)}</b>\n\nПройди урок и практику 💪",
        kb([btn("▶️ Начать", f"lesson:{lid}")]),
    )
    await cb.answer(f"ДЗ задано! Уведомлено учеников: {n}", show_alert=True)
    await cb_hwlist(cb, code)


@router.callback_query(F.data.startswith("hwlist:"))
async def cb_hwlist(cb: CallbackQuery, code: str | None = None):
    code = code or cb.data.split(":")[1]
    if not _own_class(cb, code):
        return await cb.answer()
    members = db.class_members(code)
    passed = {m["id"]: passed_ids(m["id"]) for m in members}
    lines, rows = [], []
    for hw in db.class_homework(code):
        l = LESSON_BY_ID.get(hw["lesson_id"])
        if not l:
            continue
        done = [m for m in members if hw["lesson_id"] in passed[m["id"]]]
        lines.append(f"{l['emoji']} <b>{esc(l['title'])}</b> · до {_fmt_date(hw['due'])}\n"
                     f"{bar(len(done), len(members) or 1)} {len(done)}/{len(members)}"
                     + ("\n   не сделали: " + ", ".join(esc(m['name']) for m in members if m not in done)
                        if 0 < len(done) < len(members) else ""))
        rows.append([btn(f"🗑 Удалить «{l['title']}»", f"hwdel:{code}:{hw['id']}")])
    rows.append([btn("📌 Задать ДЗ", f"hwnew:{code}"), btn("⬅️ Класс", f"cls:{code}")])
    text = "📋 <b>Домашние задания</b>\n\n" + ("\n\n".join(lines) if lines else "Пока нет заданий.")
    await show(cb, text[:4000], kb(*rows))


@router.callback_query(F.data.startswith("hwdel:"))
async def cb_hwdel(cb: CallbackQuery):
    _, code, hw_id = cb.data.split(":")
    if _own_class(cb, code):
        db.delete_homework(int(hw_id))
    await cb_hwlist(cb, code)


@router.callback_query(F.data.startswith("reply:"))
async def cb_reply(cb: CallbackQuery):
    uid = cb.data.split(":")[1]
    awaiting[cb.from_user.id] = ("reply", uid)
    await cb.message.answer("↩️ Напишите ответ ученику одним сообщением:")
    await cb.answer()


# ═══════════════════════ текстовый ввод ═══════════════════════

async def handle_text(message: Message, kind: str, arg: str | None) -> None:
    bot, uid, text = message.bot, message.from_user.id, message.text.strip()

    if kind == "join":
        cls = db.get_class(text.replace(" ", ""))
        if not cls:
            awaiting[uid] = ("join", None)
            return await message.answer("😕 Класс с таким кодом не найден. Проверь код и попробуй ещё раз.",
                                        reply_markup=kb([btn("✖️ Отмена", "menu")]))
        db.join_class(uid, cls["code"])
        await message.answer(f"🎉 Ты в классе <b>«{esc(cls['name'])}»</b>!",
                             reply_markup=kb([btn("🏫 Открыть класс", "myclass")], [btn("🏠 Меню", "menu")]))
        try:
            await bot.send_message(cls["teacher_id"],
                                   f"👋 В класс «{esc(cls['name'])}» вступил(а) <b>{esc(message.from_user.full_name)}</b>")
        except (TelegramForbiddenError, TelegramBadRequest):
            pass
        await awards.grant(bot, uid)

    elif kind == "ask":
        cls = db.user_class(uid)
        teachers = [cls["teacher_id"]] if cls else list(ADMIN_IDS)
        u = db.get_user(uid)
        where = f"класс «{esc(cls['name'])}»" if cls else f"{u['grade']} класс"
        n = await _broadcast(bot, teachers,
                             f"✉️ <b>Вопрос от ученика</b>\n👤 {esc(u['name'])} · {where}\n\n{esc(text)}",
                             kb([btn("↩️ Ответить", f"reply:{uid}")]))
        await message.answer("✅ Вопрос отправлен учителю! Ответ придёт сюда." if n else
                             "😕 Не удалось отправить: учитель пока не подключён к боту.",
                             reply_markup=kb([btn("🏠 Меню", "menu")]))

    elif kind == "reply":
        try:
            await bot.send_message(int(arg), f"📩 <b>Ответ учителя</b>\n\n{esc(text)}",
                                   reply_markup=kb([btn("✉️ Задать ещё вопрос", "ask")]))
            await message.answer("✅ Ответ отправлен")
        except (TelegramForbiddenError, TelegramBadRequest):
            await message.answer("😕 Не удалось отправить: ученик заблокировал бота")

    elif kind == "newclass" and is_teacher(uid):
        code = _new_code()
        db.create_class(code, text[:40], uid)
        await message.answer(
            f"✅ Класс <b>«{esc(text[:40])}»</b> создан!\n\n"
            f"🔑 Код для учеников: <code>{code}</code>\n\n"
            "Ученики открывают бота → «🏫 Мой класс» → «Ввести код класса».",
            reply_markup=kb([btn("🏫 Открыть класс", f"cls:{code}")], [btn("👩‍🏫 Кабинет", "teacher")]),
        )

    elif kind == "classmsg":
        cls = db.get_class(arg)
        if cls and (cls["teacher_id"] == uid or uid in ADMIN_IDS):
            n = await _broadcast(bot, [m["id"] for m in db.class_members(arg)],
                                 f"📢 <b>Объявление · {esc(cls['name'])}</b>\n\n{esc(text)}")
            await message.answer(f"✅ Отправлено ученикам: {n}",
                                 reply_markup=kb([btn("⬅️ Класс", f"cls:{arg}")]))
