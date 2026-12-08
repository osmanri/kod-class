import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv() -> None:
    """Мини-загрузчик .env, чтобы не тянуть лишнюю библиотеку."""
    env = BASE_DIR / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
SCHOOL_NAME = os.getenv("SCHOOL_NAME", "Школа №1")
# Telegram ID учителей через запятую — им доступен кабинет учителя (узнать ID: команда /myid)
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x}
# Публичная HTTPS-ссылка на Mini App (см. README). Пусто — бот работает без приложения.
WEBAPP_URL = os.getenv("WEBAPP_URL", "").rstrip("/")
# Порт встроенного веб-сервера Mini App (0 — не запускать)
WEB_PORT = int(os.getenv("WEB_PORT", "8080"))
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "school_bot.db"))
BANNERS_DIR = BASE_DIR / "banners"
# Во сколько часов (по времени сервера) напоминать тем, кто сегодня не занимался
REMIND_HOUR = int(os.getenv("REMIND_HOUR", "17"))

# Помощник «Кодик» на Google Gemini API. Ключ: https://aistudio.google.com/apikey
# Пока ключа нет, помощник вежливо сообщает, что скоро заработает.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite")  # если основная перегружена или лимит исчерпан
# Сколько вопросов помощнику можно задать в сутки одному ученику
AI_DAILY_LIMIT = int(os.getenv("AI_DAILY_LIMIT", "15"))      # вопросов Кодику на одного ученика в сутки
AI_DAILY_BUDGET = int(os.getenv("AI_DAILY_BUDGET", "450"))   # всего вопросов в сутки на всю школу (под бесплатный тариф)
