"""Telegram-бот «Инфобілім» — минималистичный: учёба только в Mini App, бот открывает приложение и отвечает как помощник Кодик.

Запуск:  python bot.py   (токен берётся из .env → BOT_TOKEN)
Прогресс учеников хранится в самом приложении (Telegram Cloud Storage), бот его не дублирует.
"""
import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (BotCommand, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
                           MenuButtonWebApp, Message, WebAppInfo)

import assistant
import db
import webapp_server
from config import ADMIN_IDS, BOT_TOKEN, WEB_PORT, WEBAPP_URL

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
dp = Dispatcher()

_ai: dict[int, list] = {}      # пользователи, которые сейчас говорят с Кодиком → история диалога


def open_btn(text="Открыть Инфобілім") -> InlineKeyboardButton:
    if WEBAPP_URL:
        return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=WEBAPP_URL))
    return InlineKeyboardButton(text=text, callback_data="noapp")


def main_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [open_btn()],
        [InlineKeyboardButton(text="Спросить Кодика", callback_data="kodik"),
         InlineKeyboardButton(text="Помощь", callback_data="help")],
    ])


def kodik_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[open_btn("К урокам")], [InlineKeyboardButton(text="Закончить", callback_data="kodik_end")]])


def back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[open_btn()], [InlineKeyboardButton(text="Назад", callback_data="home")]])


WELCOME = ("<b>Инфобілім</b>\n\nУроки информатики и программирования для 1–11 классов — на русском и казахском.\n"
           "Всё обучение внутри приложения, прогресс сохраняется за тобой.")
HELP = ("Как это работает\n\n• Нажми «Открыть Инфобілім» — выбери класс и учись.\n"
        "• Прогресс, звёзды и значки сохраняются в твоём Telegram-аккаунте.\n"
        "• Кодик подскажет, если застрял: спроси здесь или внутри урока.\n\n"
        "Команды: /start · /kodik · /help")


async def edit(cb: CallbackQuery, text: str, markup: InlineKeyboardMarkup):
    try:
        await cb.message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest:
        await cb.message.answer(text, reply_markup=markup)


@dp.message(CommandStart())
async def cmd_start(message: Message):
    db.upsert_user(message.from_user.id, message.from_user.full_name or "Ученик")
    _ai.pop(message.from_user.id, None)
    await message.answer(WELCOME, reply_markup=main_kb())


@dp.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(HELP, reply_markup=back_kb())


@dp.message(Command("kodik"))
async def cmd_kodik(message: Message):
    await _kodik_on(message.from_user.id, message)


async def _kodik_on(uid: int, message: Message):
    _ai[uid] = []
    await message.answer("<b>Кодик на связи</b>\nСпроси про информатику, Python или Scratch. Подскажу, но готовый ответ на задание не скажу.\n\n"
                         "<i>Напиши вопрос сообщением.</i>", reply_markup=kodik_kb())


@dp.callback_query(F.data == "home")
async def cb_home(cb: CallbackQuery):
    _ai.pop(cb.from_user.id, None)
    await cb.answer()
    await edit(cb, WELCOME, main_kb())


@dp.callback_query(F.data == "help")
async def cb_help(cb: CallbackQuery):
    await cb.answer()
    await edit(cb, HELP, back_kb())


@dp.callback_query(F.data == "kodik")
async def cb_kodik(cb: CallbackQuery):
    await cb.answer()
    await _kodik_on(cb.from_user.id, cb.message)


@dp.callback_query(F.data == "kodik_end")
async def cb_kodik_end(cb: CallbackQuery):
    _ai.pop(cb.from_user.id, None)
    await cb.answer("Кодик ждёт тебя снова")
    await edit(cb, WELCOME, main_kb())


@dp.callback_query(F.data == "noapp")
async def cb_noapp(cb: CallbackQuery):
    await cb.answer("Приложение ещё не подключено: укажите WEBAPP_URL в .env", show_alert=True)


@dp.message(Command("myid"))
async def cmd_myid(message: Message):
    await message.answer(f"Твой Telegram ID: <code>{message.from_user.id}</code>")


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
    await message.answer(f"Отправлено: {n}")


@dp.message(F.text)
async def on_text(message: Message):
    uid = message.from_user.id
    if uid not in _ai:
        return await message.answer("Учёба — в приложении", reply_markup=main_kb())
    hist = _ai[uid]
    await message.bot.send_chat_action(message.chat.id, "typing")
    u = db.get_user(uid) or {"grade": None}
    answer = await assistant.ask(uid, u["grade"], message.text, None, None, hist)
    hist += [{"role": "user", "text": message.text}, {"role": "model", "text": answer}]
    del hist[:-8]
    try:
        await message.answer(answer, parse_mode=None, reply_markup=kodik_kb())
    except TelegramBadRequest:
        await message.answer("Не получилось отправить ответ, спроси ещё раз", reply_markup=kodik_kb())


async def main():
    if not BOT_TOKEN:
        raise SystemExit("Укажите BOT_TOKEN в файле .env (получить у @BotFather)")
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or None
    session = AiohttpSession(proxy=proxy) if proxy else None
    bot = Bot(BOT_TOKEN, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await bot.set_my_commands([
        BotCommand(command="start", description="Начать"),
        BotCommand(command="kodik", description="Спросить Кодика"),
        BotCommand(command="help", description="Помощь"),
    ])
    if WEB_PORT:
        await webapp_server.start(bot, WEB_PORT)
        logging.info("Mini App сервер: http://0.0.0.0:%s", WEB_PORT)
    if WEBAPP_URL:  # кнопка «Инфобілім» рядом с полем ввода
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Инфобілім", web_app=WebAppInfo(url=WEBAPP_URL)))
    logging.info("Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
