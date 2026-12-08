"""Хранение учеников и прогресса в SQLite (без внешних зависимостей)."""
import sqlite3
from datetime import date, timedelta

from config import DB_PATH

_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
_conn.row_factory = sqlite3.Row
_conn.executescript(
    """
    CREATE TABLE IF NOT EXISTS users (
        id         INTEGER PRIMARY KEY,
        name       TEXT,
        grade      INTEGER,
        stars      INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS progress (
        user_id   INTEGER,
        lesson_id TEXT,
        best      INTEGER,      -- лучший результат (верных ответов)
        total     INTEGER,
        PRIMARY KEY (user_id, lesson_id)
    );
    CREATE TABLE IF NOT EXISTS mistakes (
        user_id   INTEGER,
        lesson_id TEXT,
        qi        INTEGER,
        PRIMARY KEY (user_id, lesson_id, qi)
    );
    CREATE TABLE IF NOT EXISTS stars_log (
        user_id INTEGER,
        n       INTEGER,
        ts      TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS achievements (
        user_id INTEGER,
        code    TEXT,
        ts      TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (user_id, code)
    );
    CREATE TABLE IF NOT EXISTS exams (
        user_id  INTEGER,
        track_id TEXT,
        best     INTEGER,
        total    INTEGER,
        PRIMARY KEY (user_id, track_id)
    );
    CREATE TABLE IF NOT EXISTS classes (
        code       TEXT PRIMARY KEY,
        name       TEXT,
        teacher_id INTEGER
    );
    CREATE TABLE IF NOT EXISTS class_members (
        user_id INTEGER PRIMARY KEY,
        code    TEXT
    );
    CREATE TABLE IF NOT EXISTS homework (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        code      TEXT,
        lesson_id TEXT,
        due       TEXT
    );
    CREATE TABLE IF NOT EXISTS daily (
        user_id INTEGER,
        day     TEXT,
        PRIMARY KEY (user_id, day)
    );
    """
)
# миграция: серия дней (как в Duolingo)
_cols = {r["name"] for r in _conn.execute("PRAGMA table_info(users)")}
if "streak" not in _cols:
    _conn.execute("ALTER TABLE users ADD COLUMN streak INTEGER DEFAULT 0")
if "last_day" not in _cols:
    _conn.execute("ALTER TABLE users ADD COLUMN last_day TEXT")
if "remind" not in _cols:
    _conn.execute("ALTER TABLE users ADD COLUMN remind INTEGER DEFAULT 1")
if "reminded_day" not in _cols:
    _conn.execute("ALTER TABLE users ADD COLUMN reminded_day TEXT")
_conn.commit()


def upsert_user(user_id: int, name: str) -> None:
    _conn.execute(
        "INSERT INTO users (id, name) VALUES (?, ?) "
        "ON CONFLICT(id) DO UPDATE SET name = excluded.name",
        (user_id, name),
    )
    _conn.commit()


def get_user(user_id: int):
    return _conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def set_grade(user_id: int, grade: int) -> None:
    _conn.execute("UPDATE users SET grade = ? WHERE id = ?", (grade, user_id))
    _conn.commit()


def add_stars(user_id: int, n: int) -> None:
    if n:
        _conn.execute("UPDATE users SET stars = stars + ? WHERE id = ?", (n, user_id))
        _conn.execute("INSERT INTO stars_log (user_id, n) VALUES (?, ?)", (user_id, n))
        _conn.commit()


def save_result(user_id: int, lesson_id: str, correct: int, total: int) -> int:
    """Сохраняет результат квиза. Возвращает, сколько НОВЫХ звёзд заработано
    (звёзды даются только за улучшение лучшего результата — нельзя «фармить»)."""
    row = _conn.execute(
        "SELECT best FROM progress WHERE user_id = ? AND lesson_id = ?", (user_id, lesson_id)
    ).fetchone()
    prev = row["best"] if row else 0
    gained = max(0, correct - prev)
    _conn.execute(
        "INSERT INTO progress (user_id, lesson_id, best, total) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(user_id, lesson_id) DO UPDATE SET best = MAX(best, excluded.best), total = excluded.total",
        (user_id, lesson_id, correct, total),
    )
    _conn.commit()
    add_stars(user_id, gained)
    return gained


def lesson_results(user_id: int) -> dict[str, tuple[int, int]]:
    rows = _conn.execute(
        "SELECT lesson_id, best, total FROM progress WHERE user_id = ?", (user_id,)
    ).fetchall()
    return {r["lesson_id"]: (r["best"], r["total"]) for r in rows}


def daily_done(user_id: int) -> bool:
    return (
        _conn.execute(
            "SELECT 1 FROM daily WHERE user_id = ? AND day = ?", (user_id, date.today().isoformat())
        ).fetchone()
        is not None
    )


def mark_daily(user_id: int) -> None:
    _conn.execute(
        "INSERT OR IGNORE INTO daily (user_id, day) VALUES (?, ?)", (user_id, date.today().isoformat())
    )
    _conn.commit()


def top(limit: int = 10, grade: int | None = None):
    if grade:
        return _conn.execute(
            "SELECT id, name, grade, stars FROM users WHERE grade = ? ORDER BY stars DESC, created_at LIMIT ?",
            (grade, limit),
        ).fetchall()
    return _conn.execute(
        "SELECT id, name, grade, stars FROM users ORDER BY stars DESC, created_at LIMIT ?", (limit,)
    ).fetchall()


def all_user_ids() -> list[int]:
    return [r["id"] for r in _conn.execute("SELECT id FROM users").fetchall()]


def stats_by_grade():
    return _conn.execute(
        "SELECT grade, COUNT(*) AS cnt, COALESCE(SUM(stars), 0) AS stars "
        "FROM users GROUP BY grade ORDER BY grade"
    ).fetchall()


# ---------- серия дней ----------
def touch_streak(user_id: int) -> int:
    """Отмечает учебную активность сегодня. Возвращает текущую серию дней."""
    u = get_user(user_id)
    today = date.today()
    if u["last_day"] == today.isoformat():
        return u["streak"]
    streak = u["streak"] + 1 if u["last_day"] == (today - timedelta(days=1)).isoformat() else 1
    _conn.execute("UPDATE users SET streak = ?, last_day = ? WHERE id = ?", (streak, today.isoformat(), user_id))
    _conn.commit()
    return streak


def current_streak(user_id: int) -> int:
    """Серия сгорает, если вчера и сегодня не занимались."""
    u = get_user(user_id)
    if not u["last_day"]:
        return 0
    if u["last_day"] in (date.today().isoformat(), (date.today() - timedelta(days=1)).isoformat()):
        return u["streak"]
    return 0


# ---------- работа над ошибками ----------
def add_mistake(user_id: int, lesson_id: str, qi: int) -> None:
    _conn.execute("INSERT OR IGNORE INTO mistakes VALUES (?, ?, ?)", (user_id, lesson_id, qi))
    _conn.commit()


def remove_mistake(user_id: int, lesson_id: str, qi: int) -> None:
    _conn.execute("DELETE FROM mistakes WHERE user_id = ? AND lesson_id = ? AND qi = ?", (user_id, lesson_id, qi))
    _conn.commit()


def mistakes(user_id: int) -> list[tuple[str, int]]:
    return [(r["lesson_id"], r["qi"]) for r in
            _conn.execute("SELECT lesson_id, qi FROM mistakes WHERE user_id = ?", (user_id,)).fetchall()]


# ---------- рейтинги ----------
def top_week(limit: int = 10):
    """Звёзды с понедельника текущей недели (как лиги в Duolingo)."""
    monday = (date.today() - timedelta(days=date.today().weekday())).isoformat()
    return _conn.execute(
        "SELECT u.id, u.name, u.grade, SUM(l.n) AS stars FROM stars_log l JOIN users u ON u.id = l.user_id "
        "WHERE l.ts >= ? GROUP BY u.id ORDER BY stars DESC LIMIT ?", (monday, limit)
    ).fetchall()


def top_class(code: str, limit: int = 30):
    return _conn.execute(
        "SELECT u.id, u.name, u.grade, u.stars FROM class_members m JOIN users u ON u.id = m.user_id "
        "WHERE m.code = ? ORDER BY u.stars DESC LIMIT ?", (code, limit)
    ).fetchall()


# ---------- достижения ----------
def achievements(user_id: int) -> set[str]:
    return {r["code"] for r in _conn.execute("SELECT code FROM achievements WHERE user_id = ?", (user_id,))}


def grant_achievement(user_id: int, code: str) -> bool:
    cur = _conn.execute("INSERT OR IGNORE INTO achievements (user_id, code) VALUES (?, ?)", (user_id, code))
    _conn.commit()
    return cur.rowcount > 0


def daily_count(user_id: int) -> int:
    return _conn.execute("SELECT COUNT(*) FROM daily WHERE user_id = ?", (user_id,)).fetchone()[0]


# ---------- контрольные ----------
def save_exam(user_id: int, track_id: str, correct: int, total: int) -> int:
    """Возвращает прошлый лучший результат (или -1, если раньше не сдавал)."""
    row = _conn.execute("SELECT best FROM exams WHERE user_id = ? AND track_id = ?", (user_id, track_id)).fetchone()
    _conn.execute(
        "INSERT INTO exams VALUES (?, ?, ?, ?) ON CONFLICT(user_id, track_id) "
        "DO UPDATE SET best = MAX(best, excluded.best), total = excluded.total",
        (user_id, track_id, correct, total))
    _conn.commit()
    return row["best"] if row else -1


def exams(user_id: int) -> dict[str, tuple[int, int]]:
    return {r["track_id"]: (r["best"], r["total"])
            for r in _conn.execute("SELECT * FROM exams WHERE user_id = ?", (user_id,))}


# ---------- классы и домашние задания ----------
def create_class(code: str, name: str, teacher_id: int) -> None:
    _conn.execute("INSERT INTO classes VALUES (?, ?, ?)", (code, name, teacher_id))
    _conn.commit()


def get_class(code: str):
    return _conn.execute("SELECT * FROM classes WHERE code = ?", (code.upper(),)).fetchone()


def teacher_classes(teacher_id: int):
    return _conn.execute(
        "SELECT c.*, (SELECT COUNT(*) FROM class_members m WHERE m.code = c.code) AS cnt "
        "FROM classes c WHERE teacher_id = ? ORDER BY name", (teacher_id,)).fetchall()


def delete_class(code: str) -> None:
    for t in ("classes", "class_members", "homework"):
        _conn.execute(f"DELETE FROM {t} WHERE code = ?", (code,))
    _conn.commit()


def join_class(user_id: int, code: str) -> None:
    _conn.execute("INSERT INTO class_members VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET code = excluded.code",
                  (user_id, code.upper()))
    _conn.commit()


def leave_class(user_id: int) -> None:
    _conn.execute("DELETE FROM class_members WHERE user_id = ?", (user_id,))
    _conn.commit()


def user_class(user_id: int):
    return _conn.execute(
        "SELECT c.* FROM class_members m JOIN classes c ON c.code = m.code WHERE m.user_id = ?", (user_id,)
    ).fetchone()


def class_members(code: str):
    return _conn.execute(
        "SELECT u.* FROM class_members m JOIN users u ON u.id = m.user_id WHERE m.code = ? ORDER BY u.name",
        (code,)).fetchall()


def add_homework(code: str, lesson_id: str, due: str) -> None:
    _conn.execute("INSERT INTO homework (code, lesson_id, due) VALUES (?, ?, ?)", (code, lesson_id, due))
    _conn.commit()


def class_homework(code: str):
    return _conn.execute("SELECT * FROM homework WHERE code = ? ORDER BY due DESC", (code,)).fetchall()


def delete_homework(hw_id: int) -> None:
    _conn.execute("DELETE FROM homework WHERE id = ?", (hw_id,))
    _conn.commit()


# ---------- напоминания ----------
def toggle_remind(user_id: int) -> bool:
    _conn.execute("UPDATE users SET remind = 1 - COALESCE(remind, 1) WHERE id = ?", (user_id,))
    _conn.commit()
    return bool(get_user(user_id)["remind"])


def users_to_remind():
    today = date.today().isoformat()
    return _conn.execute(
        "SELECT * FROM users WHERE grade IS NOT NULL AND COALESCE(remind, 1) = 1 "
        "AND COALESCE(last_day, '') != ? AND COALESCE(reminded_day, '') != ?", (today, today)).fetchall()


def mark_reminded(user_id: int) -> None:
    _conn.execute("UPDATE users SET reminded_day = ? WHERE id = ?", (date.today().isoformat(), user_id))
    _conn.commit()
