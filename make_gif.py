"""Анимированная картинка описания бота (BotFather → Edit Description Picture): GIF 640x360."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
F = ROOT / "fonts"
BG, CREAM, MUTED, ACC, GOLD = (22, 21, 20), (245, 244, 238), (168, 164, 156), (217, 119, 87), (227, 179, 65)
W, H = 640, 360
S = 2   # рисуем в 2x и уменьшаем — гладкие края


def font(n, sz):
    return ImageFont.truetype(str(F / n), sz * S)


logo = Image.open(ROOT / "branding" / "logo_1x1.png").convert("RGBA").resize((120 * S, 120 * S), Image.LANCZOS)
LINES = ['print("Привет, мир!")', "for i in range(3):", 'name = "InfoBilim"', "if знаю: учусь()"]
frames, durs = [], []


def frame(code: str, cursor: bool, pulse: float):
    img = Image.new("RGB", (W * S, H * S), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((14 * S, 14 * S, (W - 14) * S, (H - 14) * S), 22 * S, outline=(52, 51, 47), width=S)
    # логотип чуть «дышит»
    sz = int((120 + 6 * pulse) * S)
    lg = logo.resize((sz, sz), Image.LANCZOS)
    img.paste(lg, (46 * S - (sz - 120 * S) // 2, 64 * S - (sz - 120 * S) // 2), lg)
    d.text((190 * S, 62 * S), "InfoBilim", font=font("SourceSerif4-SemiBold.ttf", 58), fill=CREAM)
    d.text((192 * S, 134 * S), "Информатика и программирование", font=font("Manrope-SemiBold.ttf", 17), fill=MUTED)
    # «окно кода»
    d.rounded_rectangle((46 * S, 210 * S, (W - 46) * S, 300 * S), 14 * S, fill=(31, 30, 29), outline=(52, 51, 47), width=S)
    for i, c in enumerate([(229, 103, 93), GOLD, (95, 185, 142)]):
        d.ellipse(((62 + i * 18) * S, 222 * S, (72 + i * 18) * S, 232 * S), fill=c)
    mono = font("JetBrainsMono-Regular.ttf", 22) if (F / "JetBrainsMono-Regular.ttf").exists() else font("Manrope-SemiBold.ttf", 22)
    d.text((66 * S, 252 * S), code, font=mono, fill=ACC)
    if cursor:
        x = 66 * S + d.textlength(code, font=mono)
        d.rectangle((x + 3 * S, 250 * S, x + 6 * S, 276 * S), fill=CREAM)
    d.text((46 * S, 322 * S), "1–11 класс · 1–11 сынып", font=font("Manrope-SemiBold.ttf", 16), fill=MUTED)
    return img.resize((W, H), Image.LANCZOS)


import math
n = 0
for line in LINES:
    for k in range(len(line) + 1):               # печатаем по символу
        frames.append(frame(line[:k], k % 2 == 0 or k == len(line), (math.sin(n / 5) + 1) / 2)); durs.append(70); n += 1
    for j in range(6):                            # пауза с мигающим курсором
        frames.append(frame(line, j % 2 == 0, (math.sin(n / 5) + 1) / 2)); durs.append(160); n += 1
pal = frames[0].convert("P", palette=Image.ADAPTIVE, colors=64)
frames = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
out = ROOT / "banners" / "bot_description.gif"
frames[0].save(out, save_all=True, append_images=frames[1:], duration=durs, loop=0, optimize=True)
print(out, len(frames), "кадров", out.stat().st_size // 1024, "КБ")
