"""Доводит казахский перевод: варианты ответов, которые остались русскими, переводит отдельным запросом."""
import asyncio
import json
import re
import sys
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parent))
import translate_kk as T  # noqa: E402

CACHE = T.CACHE
LATIN_OK = re.compile(r"^[А-ЯЁ]{2,4}$")      # шифры вроде «ДОМ», «ГНЛ» не трогаем


async def main():
    todo = {}
    files = {}
    for t in T.TRACKS:
        for l in t["lessons"]:
            f = CACHE / f"{l['id']}.json"
            k = json.loads(f.read_text(encoding="utf-8"))
            files[f] = k
            for a, b in zip(l["quiz"], k["quiz"]):
                for x, y in zip(a.get("options", []), b.get("options", [])):
                    x = str(x)
                    if x == str(y) and re.search("[А-Яа-я]{3}", x) and not LATIN_OK.match(x):
                        todo[x] = None
    print("к переводу:", len(todo))
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as s:
        res = await T.gem(s, {"instruction": "Переведи каждое значение на казахский. Верни JSON-объект: ключ — исходная строка без изменений, значение — перевод. Названия вроде Монитор/Робот/Пиксель переводи казахским эквивалентом, если он есть.", "strings": {x: "" for x in todo}})
    res = res.get("strings", res)
    tr = {x: res.get(x) for x in todo}
    changed = 0
    for t in T.TRACKS:
        for l in t["lessons"]:
            f = CACHE / f"{l['id']}.json"
            k = files[f]
            for a, b in zip(l["quiz"], k["quiz"]):
                for i, (x, y) in enumerate(zip(a.get("options", []), b.get("options", []))):
                    if str(x) in tr and str(x) == str(y) and tr[str(x)]:
                        b["options"][i] = tr[str(x)]
                        changed += 1
            f.write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")
    print("исправлено:", changed)
    for x, y in tr.items():
        print(f"  {x} → {y}")
    assert all(y and y != "" for y in tr.values()), "не все переведены"


asyncio.run(main())
