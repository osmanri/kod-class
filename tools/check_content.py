"""Проверка учебного контента: python tools/check_content.py
Запускает код из заданий «введи ответ» и сверяет с ожидаемым ответом, проверяет структуру."""
import contextlib, io, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import content as c  # noqa: E402

COUNT_TASKS = {("i8_nested", 0), ("i8_nested", 2)}  # ответ — число строк вывода, а не сам вывод
norm = lambda s: re.sub(r"\s+", " ", str(s).strip().lower())
bad = []
for l in c.LESSON_BY_ID.values():
    if len(l["quiz"]) < 3:
        bad.append((l["id"], "меньше 3 заданий"))
    if not l.get("video"):
        bad.append((l["id"], "нет видео"))
    for i, x in enumerate(l["quiz"]):
        if not x.get("q") or not x.get("explain"):
            bad.append((l["id"], i, "нет текста/пояснения"))
        if x.get("input"):
            code = x.get("code")
            if code and (l["id"], i) not in COUNT_TASKS and l.get("lang") == "python":
                out = io.StringIO()
                try:
                    with contextlib.redirect_stdout(out):
                        exec(code, {})
                    if norm(out.getvalue()) not in {norm(a) for a in x["answers"]}:
                        bad.append((l["id"], i, "код даёт", out.getvalue().strip(), "ожидали", x["answers"]))
                except Exception as e:  # noqa: BLE001
                    bad.append((l["id"], i, "ошибка в коде", repr(e)))
        elif not (0 <= x["answer"] < len(x["options"])) or len(set(x["options"])) != len(x["options"]):
            bad.append((l["id"], i, "плохие варианты"))
print(f"уроков: {len(c.LESSON_BY_ID)}, заданий: {sum(len(l['quiz']) for l in c.LESSON_BY_ID.values())}")
print("ПРОБЛЕМЫ:" if bad else "проблем нет", *bad, sep="\n")
sys.exit(1 if bad else 0)
