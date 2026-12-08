"""Веб-сервер для Telegram Mini App: раздаёт webapp/ и API с общей базой бота.

Mini App открывается внутри Telegram по кнопке. Каждый запрос подписан Telegram
(initData) — сервер проверяет подпись, поэтому подделать чужой прогресс нельзя.
"""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from aiohttp import web

import awards
import db
from config import GEMINI_API_KEY, BASE_DIR, BOT_TOKEN, SCHOOL_NAME
from content import ACHIEVEMENTS, GLOSSARY, PASS_RATIO, RANKS, TRACKS, rank_for
from ui import passed_ids

WEBAPP_DIR = BASE_DIR / "webapp"


def content_json() -> str:
    return json.dumps({
        "school": SCHOOL_NAME,
        "tracks": TRACKS,
        "achievements": [{"code": c, "emoji": e, "title": t, "desc": d} for c, (e, t, d) in ACHIEVEMENTS.items()],
        "glossary": [{"term": t, "desc": d} for t, d in GLOSSARY],
        "ranks": [{"need": n, "name": name} for n, name in RANKS],
        "passRatio": PASS_RATIO,
        "aiEnabled": bool(GEMINI_API_KEY),
    }, ensure_ascii=False)


def check_init_data(init_data: str) -> dict | None:
    """Проверка подписи Telegram WebApp (core.telegram.org/bots/webapps#validating-data)."""
    try:
        data = dict(parse_qsl(init_data, strict_parsing=True))
    except ValueError:
        return None
    received = data.pop("hash", "")
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        return None
    if time.time() - int(data.get("auth_date", 0)) > 86400:
        return None
    return json.loads(data.get("user", "{}")) or None


CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "X-Init-Data, Content-Type",
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS"}


@web.middleware
async def auth_mw(request: web.Request, handler):
    if request.path.startswith("/api/") and request.method == "OPTIONS":
        return web.Response(status=204, headers=CORS)      # CORS-предзапрос от Mini App на другом домене
    if request.path == "/api/ping":
        return web.json_response({"ok": True}, headers=CORS)
    if request.path.startswith("/api/"):
        resp = await _authed(request, handler)
        resp.headers.update(CORS)
        return resp
    return await handler(request)


async def _authed(request: web.Request, handler):
    if request.path.startswith("/api/"):
        user = check_init_data(request.headers.get("X-Init-Data", ""))
        if not user:
            return web.json_response({"error": "unauthorized"}, status=401)
        name = " ".join(x for x in (user.get("first_name"), user.get("last_name")) if x) or "Ученик"
        db.upsert_user(user["id"], name)
        request["uid"] = user["id"]
    return await handler(request)


def state(uid: int) -> dict:
    u = db.get_user(uid)
    cls = db.user_class(uid)
    rank, to_next = rank_for(u["stars"])
    return {
        "user": {"id": uid, "name": u["name"], "grade": u["grade"], "stars": u["stars"],
                 "streak": db.current_streak(uid), "rank": rank, "toNext": to_next},
        "results": db.lesson_results(uid),
        "mistakes": db.mistakes(uid),
        "achievements": sorted(db.achievements(uid)),
        "exams": db.exams(uid),
        "className": cls["name"] if cls else None,
        "top": [dict(r) for r in db.top(10)],
        "topWeek": [dict(r) for r in db.top_week(10)],
    }


async def api_me(request):
    return web.json_response(state(request["uid"]))


async def api_grade(request):
    body = await request.json()
    grade = int(body.get("grade", 0))
    if 1 <= grade <= 11:
        db.set_grade(request["uid"], grade)
    return web.json_response(state(request["uid"]))


async def _after_learning(request, uid: int) -> list[str]:
    before = db.achievements(uid)
    await awards.grant(request.app["bot"], uid) if request.app.get("bot") else awards._check(uid)
    return sorted(db.achievements(uid) - before)


async def api_result(request):
    """Результат практики урока: {lid, correct, total, wrong: [qi], right: [qi]}."""
    uid, body = request["uid"], await request.json()
    lid = str(body["lid"])
    for qi in body.get("wrong", []):
        db.add_mistake(uid, lid, int(qi))
    for qi in body.get("right", []):
        db.remove_mistake(uid, lid, int(qi))
    db.touch_streak(uid)
    gained = db.save_result(uid, lid, int(body["correct"]), int(body["total"]))
    new = await _after_learning(request, uid)
    return web.json_response({"gained": gained, "newAchievements": new, "state": state(uid)})


async def api_review(request):
    """Работа над ошибками: {right: [[lid, qi]], wrong: [[lid, qi]]}."""
    uid, body = request["uid"], await request.json()
    for lid, qi in body.get("right", []):
        db.remove_mistake(uid, str(lid), int(qi))
    for lid, qi in body.get("wrong", []):
        db.add_mistake(uid, str(lid), int(qi))
    db.touch_streak(uid)
    extra = [] if db.mistakes(uid) else ["review_clean"]
    before = db.achievements(uid)
    for code in extra:
        db.grant_achievement(uid, code)
    new = sorted(set(await _after_learning(request, uid)) | (db.achievements(uid) - before))
    return web.json_response({"newAchievements": new, "state": state(uid)})


async def api_ask(request):
    """Вопрос помощнику: {text, lid?, qi?, history?}. Верный ответ знает только сервер."""
    import assistant
    uid, body = request["uid"], await request.json()
    u = db.get_user(uid)
    lid = body.get("lid")
    qi = body.get("qi")
    answer = await assistant.ask(uid, u["grade"], str(body.get("text", "")), lid if lid in assistant.LESSON_BY_ID else None,
                                 int(qi) if isinstance(qi, int) else None, body.get("history") or [],
                                 "kk" if body.get("lang") == "kk" else "ru")
    return web.json_response({"answer": answer})


async def content_js(request):
    return web.Response(text=f"window.CONTENT = {content_json()};", content_type="application/javascript")


async def index(request):
    return web.FileResponse(WEBAPP_DIR / "index.html")


def make_app(bot=None) -> web.Application:
    app = web.Application(middlewares=[auth_mw])
    app["bot"] = bot
    app.router.add_get("/", index)
    app.router.add_get("/content.js", content_js)  # всегда свежий контент из content.py
    app.router.add_get("/api/me", api_me)
    app.router.add_post("/api/grade", api_grade)
    app.router.add_post("/api/result", api_result)
    app.router.add_post("/api/review", api_review)
    app.router.add_post("/api/ask", api_ask)
    app.router.add_static("/", WEBAPP_DIR)
    return app


async def start(bot, port: int) -> web.AppRunner:
    runner = web.AppRunner(make_app(bot))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()
    return runner


if __name__ == "__main__":
    # Экспорт контента для статического хостинга / предпросмотра без сервера
    (WEBAPP_DIR / "content.js").write_text(f"window.CONTENT = {content_json()};", encoding="utf-8")
    print("✓ webapp/content.js обновлён")
