"""Проверка казахского перевода (tools/kk_cache/) против русского оригинала:
потерянный/изменённый код и HTML, расхождение чисел, остатки русского, посторонние символы, пустые поля."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from content import TRACKS  # noqa: E402

CACHE = ROOT / "tools" / "kk_cache"
RU = re.compile(r"\b(и|что|это|как|для|или|если|когда|потому|чтобы|который|нужно|можно|только|есть|будет|после|перед|между)\b", re.I)
BAD = re.compile("[฀-๿一-鿿؀-ۿ぀-ヿ가-힯ऀ-ॿ֐-׿]")
TYPO = {"Бирінші": "Бірінші", "бирінші": "бірінші"}
nums = lambda s: sorted(re.findall(r"\d+(?:[.,]\d+)?", str(s if s is not None else "")))  # noqa: E731
tags = lambda s: sorted(re.findall(r"</?[a-z]+>", s or ""))  # noqa: E731
blocks = lambda s: re.findall(r"<(?:code|pre)>(.*?)</(?:code|pre)>", s or "", re.S)  # noqa: E731


def main():
    problems, checked = [], 0
    for t in TRACKS:
        for l in t["lessons"]:
            f = CACHE / f"{l['id']}.json"
            if not f.exists():
                problems.append(f"{l['id']}: нет перевода")
                continue
            k = json.loads(f.read_text(encoding="utf-8"))
            checked += 1
            P = lambda m: problems.append(f"{l['id']}: {m}")  # noqa: E731
            if tags(l["theory"]) != tags(k.get("theory", "")):
                P("HTML-теги в теории не совпадают")
            if blocks(l["theory"]) != blocks(k.get("theory", "")):
                P("код в теории изменён")
            if nums(l["theory"]) != nums(k.get("theory", "")):
                P(f"числа в теории: {nums(l['theory'])} → {nums(k.get('theory', ''))}")
            for fld in ("title", "tip", "theory"):
                v = k.get(fld, "")
                if not v.strip():
                    P(f"пустое поле {fld}")
                if BAD.search(v):
                    P(f"посторонние символы в {fld}")
                if len(RU.findall(v)) >= 3:
                    P(f"остался русский текст в {fld}: {RU.findall(v)[:5]}")
                for bad, good in TYPO.items():
                    if bad in v:
                        P(f"опечатка «{bad}» → «{good}» в {fld}")
            kq = k.get("quiz", [])
            if len(l["quiz"]) != len(kq):
                P("число заданий не совпадает")
                continue
            for i, (a, b) in enumerate(zip(l["quiz"], kq)):
                Q = lambda m: problems.append(f"{l['id']} задание {i + 1}: {m}")  # noqa: E731
                if not b.get("q", "").strip():
                    Q("пустой вопрос")
                if nums(a["q"]) != nums(b.get("q", "")):
                    Q(f"числа в вопросе: {nums(a['q'])} → {nums(b.get('q', ''))}")
                if "options" in a:
                    bo = b.get("options", [])
                    if len(a["options"]) != len(bo):
                        Q("число вариантов не совпадает")
                    else:
                        for x, y in zip(a["options"], bo):
                            if nums(x) != nums(y):
                                Q(f"числа в варианте «{x}» → «{y}»")
                            if not re.search("[А-Яа-я]", str(x)) and x != y:
                                Q(f"код/число изменено: «{x}» → «{y}»")
                for key in ("q", "explain", "hint"):
                    v = b.get(key, "")
                    if BAD.search(v):
                        Q(f"посторонние символы в {key}")
                    if len(RU.findall(v)) >= 3:
                        Q(f"остался русский текст в {key}")
    print(f"проверено уроков: {checked}")
    print("\n".join(problems) if problems else "проблем нет")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
