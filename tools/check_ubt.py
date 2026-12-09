"""Проверка курса ҰБТ: код в заданиях запускается, вывод совпадает с ответом; варианты не повторяются."""
import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ubt  # noqa: E402

bad = 0
for lid, d in ubt.LESSONS.items():
    for qi, q in enumerate(d["quiz"]):
        tag = f"{lid}[{qi}]"
        if q["kind"] == "mc":
            ru, kk = q["opts"]
            if len(ru) != len(kk) or len(set(ru)) != len(ru):
                print("BAD options", tag); bad += 1
            if not 0 <= q["ans"] < len(ru):
                print("BAD answer index", tag); bad += 1
        if q["code"] and not q["code"].lstrip().startswith(("<", "A1", "SELECT")) and d["py"] or (q["code"] and lid.startswith("ubt_py")):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                exec(q["code"], {})
            got = buf.getvalue().strip()
            if q["kind"] == "inp":
                want = q["answers"][0]
            else:
                want = q["opts"][0][q["ans"]]
            if got != want:
                print(f"MISMATCH {tag}: программа выводит {got!r}, в ответе {want!r}"); bad += 1
        if q["kind"] == "inp" and q["code"] is None and not q["answers"]:
            print("NO ANSWER", tag); bad += 1
print("проблем:", bad)
