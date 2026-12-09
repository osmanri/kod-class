"""Цветные иконки Streamline «Plump» (CC BY 4.0, https://github.com/webalys-hq/streamline-vectors).

Собирает webapp/plump-icons.js: SVG-иконки + таблицы «эмодзи → иконка» (курсы, уроки, значки)
и «имя интерфейсной иконки → иконка». Цвета #2859c5 (обводка) и #8fbffa (заливка) приложение
перекрашивает само (см. PAL в app.js).

Запуск:  npm pack @iconify-json/streamline-plump-color && tar xzf *.tgz
         python tools/plump.py package/icons.json
"""
import json
import sys
from pathlib import Path

EM = {
 "🖥️": [
  "computer-pc-desktop",
  "blue"
 ],
 "🤖": [
  "ai-science-robot",
  "purple"
 ],
 "🐱": [
  "pet-paw",
  "orange"
 ],
 "🎮": [
  "controller-1",
  "purple"
 ],
 "🔐": [
  "padlock-key",
  "gold"
 ],
 "🐍": [
  "code-monitor-2",
  "green"
 ],
 "🔀": [
  "shuffle",
  "blue"
 ],
 "🧱": [
  "layers-1",
  "orange"
 ],
 "🧩": [
  "widget",
  "brand"
 ],
 "🗄️": [
  "database",
  "blue"
 ],
 "🧬": [
  "dna",
  "purple"
 ],
 "🧘": [
  "smiley-indiferent",
  "green"
 ],
 "👂": [
  "ear-speciality",
  "orange"
 ],
 "📋": [
  "empty-clipboard",
  "gold"
 ],
 "🧭": [
  "compass-navigator",
  "blue"
 ],
 "🔁": [
  "synchronize",
  "orange"
 ],
 "🚦": [
  "traffic-light",
  "green"
 ],
 "🛡️": [
  "shield-1",
  "blue"
 ],
 "🔑": [
  "padlock-key",
  "gold"
 ],
 "🏁": [
  "rectangle-flag",
  "brand"
 ],
 "📁": [
  "file-folder",
  "gold"
 ],
 "🟩": [
  "layout-window-4",
  "green"
 ],
 "🐶": [
  "dog-1",
  "orange"
 ],
 "🔄": [
  "rotate-left",
  "blue"
 ],
 "🏆": [
  "star-medal",
  "gold"
 ],
 "🧠": [
  "intellectual",
  "purple"
 ],
 "📊": [
  "graph-bar-increase",
  "blue"
 ],
 "🕵️": [
  "incognito-mode",
  "brand"
 ],
 "🎨": [
  "paint-palette",
  "orange"
 ],
 "🦾": [
  "cyborg-2",
  "blue"
 ],
 "🧯": [
  "fire-evacuation",
  "brand"
 ],
 "🔷": [
  "diamond-1",
  "blue"
 ],
 "👋": [
  "waving-hand",
  "gold"
 ],
 "📦": [
  "shipping-box-1",
  "orange"
 ],
 "💬": [
  "chat-bubble-oval-smiley-1",
  "green"
 ],
 "🧮": [
  "calculator-1",
  "blue"
 ],
 "🔢": [
  "division-circle",
  "purple"
 ],
 "📗": [
  "book-1",
  "green"
 ],
 "⏳": [
  "hourglass",
  "gold"
 ],
 "📝": [
  "pencil-square",
  "orange"
 ],
 "🌐": [
  "web",
  "blue"
 ],
 "🧑‍💻": [
  "laptop",
  "blue"
 ],
 "⚙️": [
  "cog",
  "purple"
 ],
 "🔤": [
  "ascending-alphabetical-order",
  "blue"
 ],
 "📒": [
  "notepad-text",
  "gold"
 ],
 "🌍": [
  "earth-1",
  "green"
 ],
 "⏱": [
  "stopwatch-half",
  "orange"
 ],
 "🖼️": [
  "gallery-2",
  "purple"
 ],
 "📈": [
  "trending-content",
  "green"
 ],
 "🪆": [
  "pyramid-shape",
  "orange"
 ],
 "🔍": [
  "search-visual",
  "blue"
 ],
 "🧂": [
  "erlenmeyer-flask",
  "purple"
 ],
 "⚖️": [
  "justice-scale-2",
  "gold"
 ],
 "🎬": [
  "film-slate",
  "purple"
 ],
 "🏅": [
  "star-medal",
  "gold"
 ],
 "📚": [
  "book-1",
  "blue"
 ],
 "🎓": [
  "graduation-cap",
  "purple"
 ],
 "☄️": [
  "flash-1",
  "orange"
 ],
 "⭐": [
  "star-circle",
  "gold"
 ],
 "🌟": [
  "multiple-stars",
  "gold"
 ],
 "🎯": [
  "target-3",
  "brand"
 ],
 "🧹": [
  "clean-broom-wipe",
  "green"
 ],
 "🏫": [
  "building-office",
  "blue"
 ],
 "📌": [
  "pin-2",
  "brand"
 ]
}

# Остальные эмодзи сайта (в тексте уроков, подсказках, чате) → иконки Plump. Ключи без U+FE0F.
EXTRA = {
 "😉": ["smiley-laughing-1", "gold"], "🙂": ["smiley-laughing-1", "gold"], "😄": ["smiley-laughing-1", "gold"],
 "😕": ["smiley-indiferent", "gold"], "😱": ["sad-face", "gold"],
 "🙈": ["invisible-1", "purple"], "🙊": ["invisible-2", "purple"],
 "💪": ["man-arm-raises-2-alternate", "orange"], "💡": ["lightbulb", "gold"],
 "🎉": ["balloon", "brand"], "🚀": ["hot-air-balloon", "brand"],
 "🔒": ["padlock-square-2", "gold"], "🔓": ["padlock-key", "green"],
 "⌨": ["keyboard", "blue"], "⚠": ["warning-diamond", "orange"], "✨": ["multiple-stars", "gold"],
 "📡": ["wifi", "blue"], "✅": ["check-thick", "green"], "✔": ["check-thick", "green"], "☑": ["check-thick", "green"],
 "🖥": ["computer-pc-desktop", "blue"], "🖱": ["mouse-wireless-1", "blue"],
 "👁": ["eye-optic", "blue"], "👀": ["eye-optic", "blue"], "👃": ["potted-flower", "green"],
 "👅": ["ice-cream-2", "orange"], "✋": ["hand-held", "orange"], "🗣": ["announcement-megaphone", "orange"],
 "🧑‍🏫": ["class-lesson", "blue"], "🧑‍⚖": ["justice-scale-2", "gold"], "🧒": ["user-single-neutral-male", "blue"],
 "🧑": ["user-single-neutral-male", "blue"], "🖼": ["gallery-2", "purple"],
 "💾": ["floppy-disk", "blue"], "🖨": ["printer", "blue"], "🔊": ["volume-level-high", "blue"],
 "🎤": ["voice-activation-1", "purple"], "❓": ["help-chat-1", "brand"], "❔": ["help-chat-1", "brand"],
 "🎵": ["music-note-2", "purple"], "🎶": ["music-note-trebble-clef", "purple"],
 "📄": ["description", "gold"], "📅": ["calendar-check", "green"], "📐": ["ruler", "blue"],
 "📮": ["inbox-post", "orange"], "📖": ["book-1", "green"], "📘": ["book-1", "blue"], "📷": ["camera-1", "brand"],
 "🪑": ["stool", "orange"], "🧢": ["tag-alt", "blue"], "🪥": ["paintbrush-2", "blue"],
 "🍋": ["cheese", "gold"], "🍎": ["cherries", "brand"], "💧": ["erlenmeyer-flask", "blue"],
 "🔌": ["electric-cord-1", "gold"], "🔗": ["link-chain", "blue"], "🤝": ["user-multiple-accounts", "green"],
 "🗺": ["map-fold", "green"], "🎒": ["bag", "orange"], "♾": ["spiral-shape", "purple"],
 "🐟": ["fish", "blue"], "🎣": ["fish", "orange"], "🦠": ["virus-antivirus", "green"], "🧪": ["test-tube", "purple"],
 "🌱": ["leaf-protect", "green"], "🐣": ["fried-egg-breakfast", "gold"], "💻": ["laptop", "blue"],
 "👆": ["one-finger-tap", "orange"], "👍": ["like-1", "gold"], "✍": ["feather-pen", "orange"],
 "🎭": ["theater-mask", "purple"], "💥": ["flash-1", "orange"], "🔎": ["search-visual", "blue"],
 "☂": ["open-umbrella", "blue"], "⏰": ["circle-clock", "orange"], "⏱": ["stopwatch-half", "orange"],
 "🗄": ["database", "blue"], "🧑‍💻": ["laptop", "blue"], "🖥": ["computer-pc-desktop", "blue"],
 "🕵": ["incognito-mode", "brand"], "🛡": ["shield-1", "blue"], "⚙": ["cog", "purple"],
 "⚖": ["justice-scale-2", "gold"], "☄": ["flash-1", "orange"], "🔷": ["diamond-1", "blue"],
 "😀": ["smiley-laughing-1", "gold"], "😊": ["smiley-laughing-1", "gold"], "😎": ["smiley-sparks", "gold"],
 "🤔": ["smiley-indiferent", "gold"], "😅": ["smiley-laughing-1", "gold"], "🙌": ["ok-hand", "gold"],
 "👏": ["ok-hand", "gold"], "👌": ["ok-hand", "gold"], "😢": ["sad-face", "gold"], "🥳": ["balloon", "brand"],
 "❤": ["calendar-heart", "brand"], "🔥": ["fire-evacuation", "orange"],
}
for _k, _v in EXTRA.items():
    EM.setdefault(_k, _v)
EM = {k.replace("\ufe0f", ""): v for k, v in EM.items()}

UI = {"camera": ["camera-1", "brand"], "chat": ["ai-edit-robot", "brand"], "check": ["check-thick", "green"], "check-mark": ["check-thick", "green"], "lock": ["padlock-square-2", "gold"], "puzzle": ["widget", "brand"], "sparkles": ["multiple-stars", "gold"], "star": ["star-circle", "gold"]}

NAMES = sorted({v[0] for v in EM.values()} | {v[0] for v in UI.values()} |
               {"home-1", "class-lesson", "star-medal", "synchronize", "book-1", "graduation-cap"})

src = json.load(open(sys.argv[1], encoding="utf-8"))
icons = {n: src["icons"][n]["body"] for n in NAMES}
j = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
out = ("/* Иконки: Streamline Plump (CC BY 4.0) — https://github.com/webalys-hq/streamline-vectors\n"
       "   Файл создан tools/plump.py. */\n"
       f"window.PLUMP = {j(icons)};\nwindow.PLUMP_EM = {j(EM)};\nwindow.PLUMP_UI = {j(UI)};\n")
dst = Path(__file__).resolve().parent.parent / "webapp" / "plump-icons.js"
dst.write_text(out, encoding="utf-8")
print(dst, len(out), "байт")
