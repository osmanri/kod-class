"""Цветные иконки Streamline «Plump» (CC BY 4.0, https://github.com/webalys-hq/streamline-vectors).

Берём контурные версии нужных иконок из пакета @iconify-json/streamline-plump-color
и складываем их в webapp/plump-icons.js. Цвета #2859c5 (обводка) и #8fbffa (заливка)
приложение перекрашивает само — у каждой плитки свой цвет.

Запуск:  npm pack @iconify-json/streamline-plump-color && tar xzf *.tgz
         python tools/plump.py package/icons.json
"""
import json
import sys
from pathlib import Path

NAMES = ["home-1", "class-lesson", "star-medal", "synchronize", "book-1", "graduation-cap"]

src = json.load(open(sys.argv[1], encoding="utf-8"))
icons = {n: src["icons"][n]["body"] for n in NAMES}
out = ("/* Иконки: Streamline Plump (CC BY 4.0) — https://github.com/webalys-hq/streamline-vectors\n"
       "   Файл создан tools/plump.py. */\n"
       "window.PLUMP = " + json.dumps(icons, ensure_ascii=False, separators=(",", ":")) + ";\n")
dst = Path(__file__).resolve().parent.parent / "webapp" / "plump-icons.js"
dst.write_text(out, encoding="utf-8")
print(dst, len(out), "байт")
