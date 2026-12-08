"""Сертификат за сданную контрольную (PNG), как на Stepik / Khan Academy."""
from datetime import date
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from config import BASE_DIR, SCHOOL_NAME

FONTS = BASE_DIR / "fonts"
W, H = 1600, 1130


def _f(name: str, size: int):
    try:
        return ImageFont.truetype(str(FONTS / name), size)
    except OSError:
        return ImageFont.load_default(size)


def _hex(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def make_certificate(name: str, track_title: str, grades: str, correct: int, total: int, color: str) -> bytes:
    c = _hex(color)
    img = Image.new("RGB", (W, H), (250, 249, 245))
    d = ImageDraw.Draw(img)

    # рамка
    d.rectangle((0, 0, W, 26), fill=c)
    d.rectangle((0, H - 26, W, H), fill=c)
    d.rounded_rectangle((60, 70, W - 60, H - 70), 30, outline=c, width=6)
    d.rounded_rectangle((84, 94, W - 84, H - 94), 22, outline=(*c, ), width=2)

    # уголки-круги
    for x, y in [(60, 70), (W - 60, 70), (60, H - 70), (W - 60, H - 70)]:
        d.ellipse((x - 26, y - 26, x + 26, y + 26), fill=c)

    cx = W // 2
    d.text((cx, 190), "СЕРТИФИКАТ", font=_f("SourceSerif4-SemiBold.ttf", 104), fill=c, anchor="mm")
    d.text((cx, 270), "Код-класс · " + SCHOOL_NAME, font=_f("Manrope-SemiBold.ttf", 34), fill=(110, 110, 120), anchor="mm")
    d.text((cx, 380), "подтверждает, что", font=_f("Manrope-Regular.ttf", 36), fill=(80, 80, 90), anchor="mm")

    nf = _f("SourceSerif4-SemiBold.ttf", 92)
    while d.textlength(name, font=nf) > W - 300 and nf.size > 40:
        nf = _f("SourceSerif4-SemiBold.ttf", nf.size - 6)
    d.text((cx, 480), name, font=nf, fill=(20, 20, 19), anchor="mm")
    d.line((cx - 380, 545, cx + 380, 545), fill=(210, 210, 215), width=3)

    d.text((cx, 620), "успешно сдал(а) контрольную по курсу", font=_f("Manrope-Regular.ttf", 36),
           fill=(80, 80, 90), anchor="mm")
    tf = _f("SourceSerif4-SemiBold.ttf", 62)
    while d.textlength(f"«{track_title}»", font=tf) > W - 300 and tf.size > 32:
        tf = _f("SourceSerif4-SemiBold.ttf", tf.size - 4)
    d.text((cx, 700), f"«{track_title}»", font=tf, fill=c, anchor="mm")
    d.text((cx, 770), grades, font=_f("Manrope-SemiBold.ttf", 34), fill=(110, 110, 120), anchor="mm")

    # плашка с результатом
    pct = round(100 * correct / total)
    label = f"Результат: {correct}/{total}  ·  {pct}%"
    lf = _f("Manrope-Bold.ttf", 40)
    tw = d.textlength(label, font=lf)
    d.rounded_rectangle((cx - tw / 2 - 40, 830, cx + tw / 2 + 40, 900), 35, fill=c)
    d.text((cx, 865), label, font=lf, fill="white", anchor="mm")

    small = _f("Manrope-SemiBold.ttf", 30)
    d.text((200, 955), date.today().strftime("%d.%m.%Y"), font=small, fill=(90, 90, 100), anchor="lm")
    d.text((200, 992), "дата", font=_f("Manrope-Regular.ttf", 24), fill=(150, 150, 160), anchor="lm")
    import math
    n_stars = 5 if pct >= 90 else 4 if pct >= 80 else 3
    for k in range(n_stars):  # звёзды рисуем фигурами — не зависим от шрифта
        sx, sy, R = W - 214 - k * 42, 955, 17
        pts = [(sx + (R if j % 2 == 0 else R * .45) * math.cos(math.pi / 2 + j * math.pi / 5),
                sy - (R if j % 2 == 0 else R * .45) * math.sin(math.pi / 2 + j * math.pi / 5)) for j in range(10)]
        d.polygon(pts, fill=c)
    d.text((W - 200, 992), "оценка", font=_f("Manrope-Regular.ttf", 24), fill=(150, 150, 160), anchor="rm")

    buf = BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


if __name__ == "__main__":  # предпросмотр
    (BASE_DIR / "certificate_preview.png").write_bytes(
        make_certificate("Аня Иванова", "Python: логика и циклы", "7–8 класс", 9, 10, "#3D8BFF"))
