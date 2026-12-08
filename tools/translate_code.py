"""Переводит на казахский русские слова внутри примеров кода (строки, комментарии, подписи, схемы).
Ключевые слова языка, имена переменных, числа, эмодзи и отступы не меняются. Кэш: tools/kk_cache/_code.json."""
import asyncio
import json
import re
import sys
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parent))
import translate_kk as T  # noqa: E402

T.RULES = """Ты переводишь примеры кода и схем из школьного учебника информатики с русского на казахский (кириллица).
Входной JSON: {ключ: текст_кода}. Верни JSON с теми же ключами.
Правила:
- Переводи ТОЛЬКО русские слова: комментарии (# ...), строки в кавычках, подписи, названия блоков Scratch, русские слова псевдокода (ЕСЛИ→ЕГЕР, ИНАЧЕ→ӘЙТПЕСЕ, ПОВТОРИ→ҚАЙТАЛА, ПОКА→ҚАНШАҚЫТЫ), подписи в таблицах и схемах.
- НЕ меняй: ключевые слова Python/HTML (print, for, if, def, input, int…), имена переменных и функций, числа, знаки, эмодзи, рамки и стрелки (├ └ │ → ⇄), URL.
- СОХРАНИ число строк, порядок строк, пробельные отступы и выравнивание. Лишнего не добавляй.
- Имена людей и слова-данные переводи естественно (Аня → Аружан, мама мыла раму → ана рамды жуды), если это не меняет логику программы (длину слова, палиндром, количество повторов и т.п. сохраняй).
- Слова и числа, на которых построена логика (шифры, палиндромы, подсчёт букв), не трогай.
Верни только JSON."""

CACHE = T.CACHE / "_code.json"


def want(src: str) -> bool:
    return bool(re.search("[А-Яа-яЁё]", src))


def depends(q: dict, code: str) -> bool:
    """Ответ задания завязан на русские слова из кода — такой код не переводим, чтобы не сломать задание."""
    pool = [str(x) for x in q.get("options", [])] + [str(a) for a in q.get("answers", [])]
    return any(re.search("[А-Яа-яЁё]{3}", p) and p.strip("«»\"' ") in code for p in pool)


def ok(src: str, out: str) -> bool:
    nums = lambda s: re.findall(r"\d+", s)  # noqa: E731
    return (isinstance(out, str) and len(out.splitlines()) == len(src.splitlines()) and nums(src) == nums(out)
            and not T.BAD_CHARS.search(out))


async def main():
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    jobs = {}
    for t in T.TRACKS:
        for l in t["lessons"]:
            part = {}
            if want(l.get("code") or ""):
                part[l["id"]] = l["code"]
            for i, q in enumerate(l["quiz"]):
                if q.get("code") and want(q["code"]) and not depends(q, q["code"]):
                    part[f"{l['id']}#{i}"] = q["code"]
            part = {k: v for k, v in part.items() if k not in cache}
            if part:
                jobs[l["id"]] = part
    print("уроков к переводу кода:", len(jobs), flush=True)
    sem = asyncio.Semaphore(3)

    async def one(lid, part, s):
        async with sem:
            for _ in range(3):
                try:
                    out = await T.gem(s, part)
                except Exception as e:  # noqa: BLE001
                    print("…", lid, e, flush=True)
                    continue
                good = {k: out[k] for k in part if ok(part[k], out.get(k))}
                cache.update(good)
                CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
                if len(good) == len(part):
                    print("✓", lid, flush=True)
                    return
                part = {k: v for k, v in part.items() if k not in good}
            print("✗", lid, list(part), flush=True)

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120), trust_env=True) as s:
        await asyncio.gather(*(one(l, p, s) for l, p in jobs.items()))
    print("готово,", len(cache), "блоков")


asyncio.run(main())
