"""Баннер бота InfoBilim: логотип + название + подпись (русский и казахский). Результат: banners/brand_ru.png, brand_kk.png"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
FONTS = ROOT / "fonts"
OUT = ROOT / "banners"
BG, CREAM, MUTED, ACC = (22, 21, 20), (245, 244, 238), (168, 164, 156), (217, 119, 87)
W, H = 1280, 640


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def make(lang: str, sub: str):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # тонкая рамка и акцентная линия внизу
    d.rounded_rectangle((28, 28, W - 28, H - 28), 36, outline=(52, 51, 47), width=2)
    d.rectangle((96, H - 96, 96 + 120, H - 92), fill=ACC)
    logo = Image.open(ROOT / "branding" / "logo_1x1.png").convert("RGBA").resize((300, 300), Image.LANCZOS)
    img.paste(logo, (W - 96 - 300, (H - 300) // 2), logo)
    d.text((96, 190), "InfoBilim", font=font("SourceSerif4-SemiBold.ttf", 120), fill=CREAM)
    for i, line in enumerate(sub.split("\n")):
        d.text((100, 345 + i * 46), line, font=font("Manrope-SemiBold.ttf", 32), fill=MUTED)
    OUT.mkdir(exist_ok=True)
    img.save(OUT / f"brand_{lang}.png", optimize=True)
    print("✓", lang)


make("ru", "Информатика и программирование\nдля 1–11 классов")
make("kk", "1–11 сыныптарға арналған\nинформатика және бағдарламалау")
