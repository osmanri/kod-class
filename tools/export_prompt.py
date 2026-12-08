"""Выгружает данные для Кодика на Vercel в api/_data.json: системный промпт и уроки (теория + задания).
Запускать после правок SYSTEM в assistant.py или уроков:  python tools/export_prompt.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import assistant  # noqa: E402
from content import TRACKS  # noqa: E402

data = {
    "system": assistant.SYSTEM,
    "tracks": [{"title": t["title"], "lessons": [
        {"id": l["id"], "title": l["title"], "theory": l["theory"],
         "quiz": [{k: q[k] for k in ("q", "options", "answer", "input", "answers", "code", "explain") if k in q} for q in l["quiz"]]}
        for l in t["lessons"]]} for t in TRACKS],
}
(ROOT / "api" / "_data.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print("✓ api/_data.json обновлён:", sum(len(t["lessons"]) for t in data["tracks"]), "уроков")
