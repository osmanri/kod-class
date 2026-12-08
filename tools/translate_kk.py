"""Перевод курса на казахский через Gemini (по одному уроку за запрос, с кэшем в tools/kk_cache/).
Запуск:  python tools/translate_kk.py     (нужен GEMINI_API_KEY в .env)
Результат: webapp/content.kk.js. Перевод машинный — его должен вычитать учитель казахского языка."""
import asyncio
import json
import os
import re
import sys
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from config import GEMINI_API_KEY  # noqa: E402
from content import ACHIEVEMENTS, GLOSSARY, RANKS, TRACKS  # noqa: E402

CACHE = ROOT / "tools" / "kk_cache"
MODELS = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"

RULES = """Ты — профессиональный переводчик школьных учебников информатики с русского на казахский язык (кириллица).
Переведи JSON для учеников Казахстана. Правила:
- Язык: современный литературный казахский, понятный школьнику; для 1–4 классов — очень простой.
- Терминология: айнымалы (переменная), цикл, алгоритм, ақпарат, деректер, бағдарлама, компьютер, құпиясөз, қалта (папка), файл, сурет, тізім, шарт, функция, екілік жүйе, желі, интернет, қауіпсіздік, жасанды интеллект, браузер, сайт, бет.
- HTML-теги (<b>, <i>, <code>, <pre>) и переносы строк сохрани как есть. Код, имена переменных, числа, ключевые слова Python/Scratch, URL НЕ переводи (комментарии в коде оставь как есть).
- Структура JSON, ключи, порядок и количество элементов в массивах — строго те же. Верни только JSON.
- В "answers" (допустимые ответы ученика) верни ВСЕ исходные варианты и добавь казахские эквиваленты, если ответ — слово, а не число/код.
- Не добавляй ничего от себя, не меняй смысл, правильность ответов и порядок вариантов."""


async def gem(session, payload: dict) -> dict:
    body = {"systemInstruction": {"parts": [{"text": RULES}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps(payload, ensure_ascii=False)}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json", "maxOutputTokens": 16000}}
    last = None
    for attempt in range(6):
        model = MODELS[0] if attempt < 4 else MODELS[1]
        cfg = dict(body)
        if "lite" not in model:
            cfg["generationConfig"] = {**body["generationConfig"], "thinkingConfig": {"thinkingBudget": 0}}
        try:
            async with session.post(URL.format(model), json=cfg, headers={"x-goog-api-key": GEMINI_API_KEY}) as r:
                data = await r.json()
        except (asyncio.TimeoutError, aiohttp.ClientError) as e:
            last = f"сеть: {type(e).__name__}"
            await asyncio.sleep(5)
            continue
        if r.status == 200:
            txt = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
            try:
                return json.loads(txt)
            except json.JSONDecodeError as e:
                last = f"json: {e}"
        else:
            last = f"{r.status} {str(data)[:120]}"
        await asyncio.sleep(6 + attempt * 6)
    raise RuntimeError(last)


def lesson_payload(l: dict) -> dict:
    quiz = []
    for q in l["quiz"]:
        item = {"q": q["q"]}
        if "options" in q:
            item["options"] = q["options"]
        for k in ("hint", "explain"):
            if q.get(k):
                item[k] = q[k]
        if q.get("input"):
            item["answers"] = q["answers"]
        quiz.append(item)
    return {"title": l["title"], "theory": l["theory"], "tip": l["tip"], "quiz": quiz}


BAD_CHARS = re.compile("[\u0E00-\u0E7F\u4E00-\u9FFF\u0600-\u06FF\u3040-\u30FF\uAC00-\uD7AF\u0900-\u097F\u0590-\u05FF]")
KK_LETTERS = re.compile("[әғқңөұүһіӘҒҚҢӨҰҮҺІ]")


def strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from strings(v)


def clean(out) -> bool:
    """Нет посторонних иероглифов/тайских букв, и текст правда казахский (есть әғқңөұүһі)."""
    text = "\n".join(strings(out))
    return not BAD_CHARS.search(text) and (len(text) < 120 or len(KK_LETTERS.findall(text)) >= 3)


def valid(src: dict, out: dict) -> bool:
    if not isinstance(out, dict) or not clean(out) or len(out.get("quiz", [])) != len(src["quiz"]):
        return False
    for a, b in zip(src["quiz"], out["quiz"]):
        if "options" in a and len(b.get("options", [])) != len(a["options"]):
            return False
        if "answers" in a and not b.get("answers"):
            return False
    return all(isinstance(out.get(k), str) and out[k] for k in ("title", "theory", "tip"))


async def main():
    if not GEMINI_API_KEY:
        raise SystemExit("Нет GEMINI_API_KEY")
    CACHE.mkdir(exist_ok=True)
    lessons = [l for t in TRACKS for l in t["lessons"]]
    meta = {
        "tracks": {t["id"]: {"title": t["title"], "subtitle": t["subtitle"],
                             "sections": [s["title"] for s in t.get("sections", [])]} for t in TRACKS},
        "glossary": [{"term": g[0], "text": g[1]} if isinstance(g, (list, tuple)) else g for g in GLOSSARY],
        "achievements": {c: {"title": v[1], "desc": v[2]} for c, v in ACHIEVEMENTS.items()},
        "ranks": [r[1] if isinstance(r, (list, tuple)) else str(r) for r in RANKS],
    }
    timeout = aiohttp.ClientTimeout(total=120)
    async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as s:
        f = CACHE / "_meta.json"
        if f.exists() and not clean(json.loads(f.read_text(encoding="utf-8"))):
            f.unlink()
        for _ in range(3):
            if f.exists():
                break
            out = await gem(s, meta)
            if clean(out):
                f.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
                print("✓ meta", flush=True)
        sem = asyncio.Semaphore(4)   # 4 запроса одновременно

        async def one(l):
            f = CACHE / f"{l['id']}.json"
            src = lesson_payload(l)
            if f.exists():
                if valid(src, json.loads(f.read_text(encoding="utf-8"))):
                    return
                f.unlink()   # старый кэш не прошёл проверку — переводим заново
            async with sem:
                for _ in range(3):
                    try:
                        out = await gem(s, src)
                    except Exception as e:  # noqa: BLE001
                        print("… ошибка", l["id"], str(e)[:80], flush=True)
                        continue
                    if valid(src, out):
                        f.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
                        print("✓", l["id"], flush=True)
                        return
                    print("… повтор", l["id"], flush=True)
                print("✗", l["id"], "не прошёл проверку", flush=True)

        await asyncio.gather(*(one(l) for l in lessons))
    print("готово")


if __name__ == "__main__":
    asyncio.run(main())
