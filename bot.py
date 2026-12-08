"""Telegram-бот «InfoBilim» — минималистичный: учёба только в Mini App, бот открывает приложение и отвечает как помощник Кодик.

Запуск:  python bot.py   (токен берётся из .env → BOT_TOKEN)
Прогресс учеников хранится в самом приложении (Telegram Cloud Storage), бот его не дублирует.
"""
import asyncio
import json
import logging
import os

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (BotCommand, FSInputFile, InputMediaPhoto, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
                           MenuButtonWebApp, Message, WebAppInfo)

import assistant
import db
import webapp_server
from config import ADMIN_IDS, BASE_DIR, BOT_TOKEN, WEB_PORT, WEBAPP_URL

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
dp = Dispatcher()

_ai: dict[int, list] = {}      # пользователи, которые сейчас говорят с Кодиком → история диалога
_photo_id: dict[str, str] = {}   # file_id баннеров после первой отправки (быстрее и без повторной загрузки)
_last: dict[int, int] = {}     # id последнего сообщения бота в чате: при новом экране старое удаляется
_LANG_FILE = BASE_DIR / "data_lang.json"
try:
    _lang: dict[str, str] = json.loads(_LANG_FILE.read_text(encoding="utf-8"))
except (OSError, ValueError):
    _lang = {}


def lang_of(uid: int) -> str:
    return _lang.get(str(uid), "ru")


def set_lang(uid: int, lang: str):
    _lang[str(uid)] = lang
    try:
        _LANG_FILE.write_text(json.dumps(_lang), encoding="utf-8")
    except OSError:
        pass


T = {
    "ru": {
        "open": "Открыть InfoBilim", "kodik": "Спросить Кодика", "help": "Помощь", "lang": "Язык", "back": "Назад",
        "end": "Закончить", "lessons": "К урокам",
        "welcome": "<b>InfoBilim</b>\n\nУроки информатики и программирования для 1–11 классов — на русском и казахском.\n"
                   "Всё обучение внутри приложения, прогресс сохраняется за тобой.",
        "help_t": "Как это работает\n\n• Нажми «Открыть InfoBilim» — выбери класс и учись.\n"
                  "• Прогресс, звёзды и значки сохраняются в твоём Telegram-аккаунте.\n"
                  "• Кодик подскажет, если застрял: спроси здесь или внутри урока.\n\nКоманды: /start · /kodik · /help",
        "kodik_t": "<b>Кодик на связи</b>\nСпроси про информатику, Python или Scratch. Подскажу, но готовый ответ на задание не скажу.\n\n<i>Напиши вопрос сообщением.</i>",
        "lang_t": "Выбери язык бота и приложения", "lang_done": "Язык: русский",
        "noapp": "Приложение ещё не подключено: укажите WEBAPP_URL в .env", "fail": "Не получилось отправить ответ, спроси ещё раз",
    },
    "kk": {
        "open": "InfoBilim ашу", "kodik": "Кодиктен сұрау", "help": "Көмек", "lang": "Тіл", "back": "Артқа",
        "end": "Аяқтау", "lessons": "Сабақтарға",
        "welcome": "<b>InfoBilim</b>\n\n1–11 сыныптарға арналған информатика және бағдарламалау сабақтары — қазақ және орыс тілдерінде.\n"
                   "Оқу толығымен қосымшаның ішінде, прогресің өзіңде сақталады.",
        "help_t": "Қалай жұмыс істейді\n\n• «InfoBilim ашу» түймесін бас, сыныбыңды таңда да оқы.\n"
                  "• Прогресс, жұлдыздар мен белгілер Telegram аккаунтыңда сақталады.\n"
                  "• Қиналсаң, Кодик көмектеседі: осында немесе сабақ ішінде сұра.\n\nПәрмендер: /start · /kodik · /help",
        "kodik_t": "<b>Кодик байланыста</b>\nИнформатика, Python немесе Scratch туралы сұра. Кеңес беремін, бірақ дайын жауапты айтпаймын.\n\n<i>Сұрағыңды хабарламамен жаз.</i>",
        "lang_t": "Бот пен қосымша тілін таңда", "lang_done": "Тіл: қазақша",
        "noapp": "Қосымша әлі қосылмаған: .env ішінде WEBAPP_URL көрсетіңіз", "fail": "Жауапты жіберу мүмкін болмады, қайта сұра",
    },
}


def tx(uid: int, key: str) -> str:
    return T[lang_of(uid)][key]


def app_url(uid: int) -> str:
    """Ссылка на приложение всегда несёт язык бота (?lang=ru|kk), иначе старый выбор в приложении перебьёт язык бота."""
    return f"{WEBAPP_URL}/?lang={lang_of(uid)}"


def open_btn(uid: int, text: str | None = None) -> InlineKeyboardButton:
    text = text or tx(uid, "open")
    if WEBAPP_URL:
        return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=app_url(uid)))
    return InlineKeyboardButton(text=text, callback_data="noapp")


def b(uid: int, key: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=tx(uid, key), callback_data=data)


def main_kb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[open_btn(uid)], [b(uid, "kodik", "kodik"), b(uid, "help", "help")], [b(uid, "lang", "lang")]])


def kodik_kb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[open_btn(uid, tx(uid, "lessons"))], [b(uid, "back", "kodik_end")]])


def back_kb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[open_btn(uid)], [b(uid, "back", "home")]])


def lang_kb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Русский", callback_data="setlang:ru"),
                                                  InlineKeyboardButton(text="Қазақша", callback_data="setlang:kk")],
                                                 ] + ([[b(uid, "back", "home")]] if str(uid) in _lang else []))


LANG_FIRST = "<b>InfoBilim</b>\n\nТілді таңдаңыз · Выберите язык"


async def ask_lang(message: Message):
    await show(message.bot, message.chat.id, message.from_user.id, LANG_FIRST, lang_kb(message.from_user.id), message)


def banner(uid: int):
    p = BASE_DIR / "banners" / f"brand_{lang_of(uid)}.png"
    return _photo_id.get(p.name) or (FSInputFile(p) if p.exists() else None), p.name


def _remember(name: str, m: Message):
    if m.photo and name not in _photo_id:
        _photo_id[name] = m.photo[-1].file_id


async def show(bot: Bot, chat_id: int, uid: int, text: str, markup: InlineKeyboardMarkup, user_msg: Message | None = None):
    """Один экран за раз: удаляем сообщение пользователя и предыдущий экран бота, шлём новый (с баннером)."""
    for mid in (user_msg.message_id if user_msg else None, _last.pop(chat_id, None)):
        if mid:
            try:
                await bot.delete_message(chat_id, mid)
            except TelegramBadRequest:
                pass
    photo, name = banner(uid)
    if photo:
        m = await bot.send_photo(chat_id, photo, caption=text, reply_markup=markup)
        _remember(name, m)
    else:
        m = await bot.send_message(chat_id, text, reply_markup=markup)
    _last[chat_id] = m.message_id


async def edit(cb: CallbackQuery, text: str, markup: InlineKeyboardMarkup):
    photo, name = banner(cb.from_user.id)
    try:
        if not photo:
            raise TelegramBadRequest(method=None, message="no banner")
        m = await cb.message.edit_media(InputMediaPhoto(media=photo, caption=text, parse_mode="HTML"), reply_markup=markup)
        if isinstance(m, Message):
            _remember(name, m)
        _last[cb.message.chat.id] = cb.message.message_id
    except TelegramBadRequest:
        await show(cb.bot, cb.message.chat.id, cb.from_user.id, text, markup)


@dp.message(CommandStart())
async def cmd_start(message: Message):
    uid = message.from_user.id
    db.upsert_user(uid, message.from_user.full_name or "Ученик")
    _ai.pop(uid, None)
    if str(uid) not in _lang:      # первый вход: сначала выбор языка
        return await ask_lang(message)
    await show(message.bot, message.chat.id, uid, tx(uid, "welcome"), main_kb(uid), message)


@dp.message(Command("help"))
async def cmd_help(message: Message):
    uid = message.from_user.id
    await show(message.bot, message.chat.id, uid, tx(uid, "help_t"), back_kb(uid), message)


@dp.message(Command("kodik"))
async def cmd_kodik(message: Message):
    uid = message.from_user.id
    _ai[uid] = []
    await show(message.bot, message.chat.id, uid, tx(uid, "kodik_t"), kodik_kb(uid), message)


@dp.callback_query(F.data == "home")
async def cb_home(cb: CallbackQuery):
    uid = cb.from_user.id
    _ai.pop(uid, None)
    await cb.answer()
    await edit(cb, tx(uid, "welcome"), main_kb(uid))


@dp.callback_query(F.data == "help")
async def cb_help(cb: CallbackQuery):
    await cb.answer()
    await edit(cb, tx(cb.from_user.id, "help_t"), back_kb(cb.from_user.id))


@dp.callback_query(F.data == "kodik")
async def cb_kodik(cb: CallbackQuery):
    uid = cb.from_user.id
    _ai[uid] = []
    await cb.answer()
    await edit(cb, tx(uid, "kodik_t"), kodik_kb(uid))


@dp.callback_query(F.data == "kodik_end")
async def cb_kodik_end(cb: CallbackQuery):
    uid = cb.from_user.id
    _ai.pop(uid, None)
    await cb.answer()
    await edit(cb, tx(uid, "welcome"), main_kb(uid))


@dp.callback_query(F.data == "lang")
async def cb_lang(cb: CallbackQuery):
    await cb.answer()
    await edit(cb, tx(cb.from_user.id, "lang_t"), lang_kb(cb.from_user.id))


@dp.callback_query(F.data.startswith("setlang:"))
async def cb_setlang(cb: CallbackQuery):
    uid = cb.from_user.id
    set_lang(uid, cb.data.split(":")[1])
    await cb.answer(tx(uid, "lang_done"))
    if WEBAPP_URL:   # кнопка «InfoBilim» у поля ввода тоже открывает приложение на выбранном языке
        try:
            await cb.bot.set_chat_menu_button(chat_id=uid, menu_button=MenuButtonWebApp(text="InfoBilim", web_app=WebAppInfo(url=app_url(uid))))
        except Exception:
            logging.warning("menu button for %s not set", uid)
    await edit(cb, tx(uid, "welcome"), main_kb(uid))


@dp.callback_query(F.data == "noapp")
async def cb_noapp(cb: CallbackQuery):
    await cb.answer(tx(cb.from_user.id, "noapp"), show_alert=True)


@dp.message(Command("myid"))
async def cmd_myid(message: Message):
    await message.answer(f"ID: <code>{message.from_user.id}</code>")


@dp.message(Command("broadcast"), F.from_user.id.in_(ADMIN_IDS))
async def cmd_broadcast(message: Message, command: CommandObject, bot: Bot):
    if not command.args:
        return await message.answer("Использование: <code>/broadcast текст</code>")
    n = 0
    for uid in db.all_user_ids():
        try:
            await bot.send_message(uid, command.args, parse_mode=None)
            n += 1
        except (TelegramForbiddenError, TelegramBadRequest):
            pass
        await asyncio.sleep(0.05)
    await message.answer(f"OK: {n}")


@dp.message(F.text)
async def on_text(message: Message):
    uid = message.from_user.id
    if str(uid) not in _lang:
        return await ask_lang(message)
    if uid not in _ai:
        return await show(message.bot, message.chat.id, uid, tx(uid, "welcome"), main_kb(uid), message)
    hist = _ai[uid]
    await message.bot.send_chat_action(message.chat.id, "typing")
    u = db.get_user(uid)
    answer = await assistant.ask(uid, u["grade"] if u else None, message.text, None, None, hist, lang_of(uid))
    hist += [{"role": "user", "text": message.text}, {"role": "model", "text": answer}]
    del hist[:-8]
    # в диалоге с Кодиком вопрос ученика остаётся, а старый ответ и кнопки заменяются новыми
    old = _last.pop(message.chat.id, None)
    if old:
        try:
            await message.bot.delete_message(message.chat.id, old)
        except TelegramBadRequest:
            pass
    try:
        m = await message.answer(answer, parse_mode=None, reply_markup=kodik_kb(uid))
    except TelegramBadRequest:
        m = await message.answer(tx(uid, "fail"), reply_markup=kodik_kb(uid))
    _last[message.chat.id] = m.message_id


async def main():
    if not BOT_TOKEN:
        raise SystemExit("Укажите BOT_TOKEN в файле .env (получить у @BotFather)")
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or None
    session = AiohttpSession(proxy=proxy) if proxy else None
    bot = Bot(BOT_TOKEN, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    async def retry(fn, *a, **k):      # сеть/прокси может моргнуть при старте — не падаем, а повторяем
        for i in range(10):
            try:
                return await fn(*a, **k)
            except Exception as e:
                logging.warning("Старт: %s, повтор %s/10", type(e).__name__, i + 1)
                await asyncio.sleep(5)
    await retry(bot.set_my_commands, [
        BotCommand(command="start", description="Меню / Мәзір"),
        BotCommand(command="kodik", description="Спросить Кодика"),
        BotCommand(command="help", description="Помощь"),
    ])
    if WEB_PORT:
        await webapp_server.start(bot, WEB_PORT)
        logging.info("Mini App сервер: http://0.0.0.0:%s", WEB_PORT)
    if WEBAPP_URL:  # кнопка «InfoBilim» рядом с полем ввода
        await retry(bot.set_chat_menu_button, menu_button=MenuButtonWebApp(text="InfoBilim", web_app=WebAppInfo(url=WEBAPP_URL)))
    logging.info("Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
