"""Собирает webapp/content.kk.js из переводов в tools/kk_cache/ (после tools/translate_kk.py).
Уроки без перевода остаются на русском."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from content import TRACKS  # noqa: E402

cache = ROOT / "tools" / "kk_cache"
meta = json.loads((cache / "_meta.json").read_text(encoding="utf-8")) if (cache / "_meta.json").exists() else {}
code_cache = json.loads((cache / "_code.json").read_text(encoding="utf-8")) if (cache / "_code.json").exists() else {}
lessons = {}
for t in TRACKS:
    for l in t["lessons"]:
        f = cache / f"{l['id']}.json"
        if not f.exists():
            continue
        k = json.loads(f.read_text(encoding="utf-8"))
        quiz = []
        for qi, (src, tr) in enumerate(zip(l["quiz"], k["quiz"])):
            item = {"q": tr["q"], "explain": tr.get("explain", src.get("explain", ""))}
            if code_cache.get(f"{l['id']}#{qi}"):
                item["code"] = code_cache[f"{l['id']}#{qi}"]
            if "options" in src:
                item["options"] = tr["options"]
            if src.get("hint"):
                item["hint"] = tr.get("hint") or src["hint"]
            if src.get("input"):
                item["answers"] = list(dict.fromkeys(list(src["answers"]) + list(tr.get("answers", []))))
            quiz.append(item)
        lessons[l["id"]] = {"title": k["title"], "theory": k["theory"], "tip": k["tip"], "quiz": quiz}
        if code_cache.get(l["id"]):
            lessons[l["id"]]["code"] = code_cache[l["id"]]
out = {"lessons": lessons, **meta}
(ROOT / "webapp" / "content.kk.js").write_text("window.CONTENT_KK = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";", encoding="utf-8")
print(f"✓ content.kk.js: {len(lessons)} уроков из {sum(len(t['lessons']) for t in TRACKS)}")
