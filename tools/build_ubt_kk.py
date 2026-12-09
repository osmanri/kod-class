"""Выгружает казахский текст курса «ҰБТ» (ubt.py) в tools/kk_cache и добавляет курс в _meta.json.
Запускать после правок ubt.py:  python tools/build_ubt_kk.py && python tools/build_kk.py"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import ubt  # noqa: E402

cache = ROOT / "tools" / "kk_cache"
for lid, d in ubt.LESSONS.items():
    quiz = []
    for qi, q in enumerate(d["quiz"]):
        item = {"q": q["q"][1]}
        if q["kind"] == "mc":
            # content.py перемешивает варианты детерминированно (Random(f"{lid}:{qi}")) — повторяем ту же перестановку
            perm = list(range(len(q["opts"][1])))
            random.Random(f"{lid}:{qi}").shuffle(perm)
            item["options"] = [q["opts"][1][i] for i in perm]
        else:
            item["hint"] = q["hint"][1]
            item["answers"] = list(q["answers"])
        item["explain"] = q["ex"][1]
        quiz.append(item)
    out = {"title": d["title"][1], "theory": d["theory"][1], "tip": d["tip"][1], "quiz": quiz}
    (cache / f"{lid}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

code_f = cache / "_code.json"
codes = json.loads(code_f.read_text(encoding="utf-8")) if code_f.exists() else {}
for lid, d in ubt.LESSONS.items():
    if isinstance(d["code"], tuple):
        codes[lid] = d["code"][1]
code_f.write_text(json.dumps(codes, ensure_ascii=False, indent=1), encoding="utf-8")

meta_f = cache / "_meta.json"
meta = json.loads(meta_f.read_text(encoding="utf-8"))
meta["tracks"]["ubt"] = {"title": ubt.UBT_TRACK["title"][1], "subtitle": ubt.UBT_TRACK["subtitle"][1],
                         "sections": [t[1] for t, _ in ubt.UBT_SECTIONS]}
meta_f.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
print("✓ ҰБТ:", len(ubt.LESSONS), "уроков,", sum(len(d["quiz"]) for d in ubt.LESSONS.values()), "заданий")
