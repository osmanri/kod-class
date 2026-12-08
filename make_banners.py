"""Генератор баннеров для бота (запускать: python make_banners.py).

Стиль: тёплая тёмная палитра (как у Claude) + карточка-«папка» с вкладкой.
Элементы по мотивам Animata: точечный фон, интерактивная сетка, 
сегментный прогресс-бар, карточка-статистика, градиентный текст,
объёмная плитка как кнопка Duolingo.
Рисуем в 2× и уменьшаем — все линии и сегменты получаются ровными и гладкими.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from config import BANNERS_DIR, SCHOOL_NAME
from content import TRACKS, grades_label

W, H = 1280, 640
K = 2  # суперсэмплинг
FONTS = Path(__file__).resolve().parent / "fonts"
EMOJI_FONTS = [
    "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
    "/System/Library/Fonts/Apple Color Emoji.ttc",
    "C:/Windows/Fonts/seguiemj.ttf",
]

BG = (24, 23, 22)
PANEL = (38, 38, 36)
PANEL_2 = (48, 48, 45)
TICK_OFF = (66, 65, 61)
CREAM = (245, 244, 238)
MUTED = (168, 164, 156)
DOT = (58, 57, 53)


def s(*v):
    """Масштабирует координаты под 2×."""
    return tuple(int(round(x * K)) for x in v) if len(v) > 1 else int(round(v[0] * K))


def f(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), s(size))


def hex2rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def _fluent_map() -> dict:
    import json
    p = Path(__file__).resolve().parent / "webapp" / "emoji-map.js"
    return json.loads(p.read_text(encoding="utf-8").strip()[len("window.EMOJI_MAP="):].rstrip(";")) if p.exists() else {}


COLOR_FILES = {"fire": "fire", "star": "star", "trophy": "trophy", "rocket": "rocket", "party-popper": "party-popper",
               "sparkles": "sparkles", "check": "check-mark-button", "medal-1": "1st-place-medal", "medal-2": "2nd-place-medal",
               "medal-3": "3rd-place-medal", "sports-medal": "sports-medal", "military-medal": "military-medal",
               "gift": "wrapped-gift", "bulb": "light-bulb", "target": "bullseye", "glow": "glowing-star"}


def emoji_img(ch: str, size: int, tint=(245, 239, 230)):
    """Линейная иконка Lucide (MIT) в цвет tint; для огня/звезды/кубка и т.п. — цветная Fluent. Иначе системный эмодзи."""
    name = _fluent_map().get(ch.replace("\ufe0f", ""))
    base = Path(__file__).resolve().parent / "banner_icons"
    png = None
    if name and name.startswith("c:"):
        fl = COLOR_FILES.get(name[2:])
        png = base / f"{fl}.png" if fl else None
    elif name and not name.startswith("key:"):
        png = base / "line" / f"{name}.png"
    if png and png.exists():
        im = Image.open(png).convert("RGBA")
        im = im.crop(im.getbbox())
        if "line" in png.parts:  # перекрасить белую линию в нужный цвет
            alpha = im.split()[3]
            im = Image.new("RGBA", im.size, tint + (255,)); im.putalpha(alpha)
        k = size / max(im.size)
        return im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    for p in EMOJI_FONTS:
        if Path(p).exists():
            try:
                fnt = ImageFont.truetype(p, 109)  # Noto Color Emoji рендерится только в 109px
                im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
                ImageDraw.Draw(im).text((80, 80), ch, font=fnt, embedded_color=True, anchor="mm")
                bbox = im.getbbox()
                if bbox:
                    im = im.crop(bbox)
                    k = size / max(im.size)
                    return im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
            except OSError:
                continue
    return None


def wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        test = (cur + " " + word).strip()
        if draw.textlength(test, font=font) > max_w and cur:
            lines.append(cur)
            cur = word
        else:
            cur = test
    return lines + [cur]


def gradient_text(img, xy, text, font, colors):
    """Animata · text/animated-gradient-text (кадр анимации)."""
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = d.textbbox(xy, text, font=font, anchor="lm")
    w, h = x1 - x0, y1 - y0
    grad = Image.new("RGBA", (w, h))
    gp = grad.load()
    stops = [hex2rgb(c) for c in colors]
    for x in range(w):
        t = x / max(1, w - 1) * (len(stops) - 1)
        i = min(int(t), len(stops) - 2)
        c = mix(stops[i], stops[i + 1], t - i)
        for y in range(h):
            gp[x, y] = c + (255,)
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).text(xy, text, font=font, fill=255, anchor="lm")
    img.paste(grad, (x0, y0), mask.crop((x0, y0, x1, y1)))


def stat_chip(img, box, num, label, acc):
    """Animata · card/github-card (ровная версия): число + подпись, с тенью."""
    x0, y0, x1, y1 = box
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle(s(x0 + 4, y0 + 14, x1 - 4, y1 + 14), s(22), fill=(0, 0, 0, 110))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(s(12))))
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle(s(x0, y0, x1, y1), s(22), fill=(56, 56, 52), outline=(78, 77, 72), width=s(2))
    cy = (y0 + y1) / 2
    d.rounded_rectangle(s(x0 + 20, cy - 18, x0 + 26, cy + 18), s(3), fill=acc)
    nf = f("SourceSerif4-SemiBold.ttf", 44)
    d.text(s(x0 + 42, cy + 2), num, font=nf, fill=CREAM, anchor="lm")
    nx = x0 + 42 + d.textlength(num, font=nf) / K + 14
    d.text(s(nx, cy + 4), label, font=f("Manrope-SemiBold.ttf", 21), fill=MUTED, anchor="lm")


def make(name, color, title, subtitle, tab, emoji, progress, stat):
    acc = hex2rgb(color)
    img = Image.new("RGBA", s(W, H), BG + (255,))
    d = ImageDraw.Draw(img, "RGBA")

    # 1) точечный фон (background/dot)
    for x in range(12, W, 24):
        for y in range(12, H, 24):
            d.ellipse(s(x - 1.4, y - 1.4, x + 1.4, y + 1.4), fill=DOT)

    # карточка-«папка» с вкладкой
    x0, y0, x1, y1 = 48, 92, W - 48, H - 48
    tf = f("Manrope-Bold.ttf", 30)
    tab_w = d.textlength(tab, font=tf) / K + 76
    d.rounded_rectangle(s(x0, y0 - 52, x0 + tab_w, y0 + 40), s(26), fill=PANEL)
    d.rounded_rectangle(s(x0, y0, x1, y1), s(34), fill=PANEL)
    d.rectangle(s(x0 + tab_w - 30, y0 - 30, x0 + tab_w + 30, y0), fill=PANEL)
    d.pieslice(s(x0 + tab_w, y0 - 60, x0 + tab_w + 60, y0), 90, 180, fill=BG)
    d.ellipse(s(x0 + 30, y0 - 28, x0 + 46, y0 - 12), fill=acc)
    d.text(s(x0 + 58, y0 - 20), tab, font=tf, fill=CREAM, anchor="lm")

    # 3) интерактивная сетка с подсвеченными клетками (background/interactive-grid)
    gx0, gy0, gx1, gy1 = 760, y0 + 1, x1 - 1, y1 - 1
    grid = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    cell = 40
    lit = {(2, 1), (5, 2), (8, 3), (3, 7), (9, 8), (1, 9), (6, 10)}
    for ci, x in enumerate(range(gx0, gx1, cell)):
        for ri, y in enumerate(range(gy0, gy1, cell)):
            if (ci, ri) in lit:
                gd.rectangle(s(x, y, x + cell, y + cell), fill=acc + (46,))
            gd.rectangle(s(x, y, x + cell, y + cell), outline=(255, 255, 255, 13), width=s(1))
    fade = Image.new("L", img.size, 0)  # плавно гасим сетку к краям
    ImageDraw.Draw(fade).ellipse(s(gx0 + 60, gy0 - 60, gx1 + 220, gy1 + 60), fill=255)
    fade = fade.filter(ImageFilter.GaussianBlur(s(60)))
    clip = Image.new("L", img.size, 0)
    ImageDraw.Draw(clip).rounded_rectangle(s(x0, y0, x1, y1), s(34), fill=255)
    grid.putalpha(Image.composite(grid.getchannel("A"), Image.new("L", img.size, 0),
                                  Image.composite(fade, Image.new("L", img.size, 0), clip)))
    img = Image.alpha_composite(img, grid)
    d = ImageDraw.Draw(img, "RGBA")

    # заголовок (засечки, как у Claude)
    size = 80
    hf = f("SourceSerif4-SemiBold.ttf", size)
    maxw = s(600)
    while size > 50 and (len(wrap(d, title, hf, maxw)) > 2 or max(d.textlength(w, font=hf) for w in title.split()) > maxw):
        size -= 4
        hf = f("SourceSerif4-SemiBold.ttf", size)
    y = 128
    for line in wrap(d, title, hf, maxw)[:2]:
        d.text(s(96, y), line, font=hf, fill=CREAM)
        y += size * 1.12
    sf = f("Manrope-SemiBold.ttf", 27)
    y += 10
    for line in wrap(d, subtitle, sf, s(600))[:2]:
        d.text(s(96, y), line, font=sf, fill=MUTED)
        y += 37

    # 4) карточка прогресса (widget/progress): подпись, % и высокие ровные сегменты
    px0, py0, px1, py1 = 96, 420, 676, 524
    d.rounded_rectangle(s(px0, py0, px1, py1), s(18), fill=PANEL_2, outline=(62, 61, 57), width=s(1.5))
    d.text(s(px0 + 20, py0 + 26), "Прогресс курса" if name.startswith("track") else "Прогресс",
           font=f("Manrope-SemiBold.ttf", 20), fill=MUTED, anchor="lm")
    d.text(s(px1 - 20, py0 + 26), f"{round(progress * 100)}%", font=f("Manrope-Bold.ttf", 26), fill=CREAM, anchor="rm")
    tick_w, gap = 7, 5
    n = int((px1 - px0 - 40 + gap) // (tick_w + gap))
    start = px0 + 20 + ((px1 - px0 - 40) - (n * (tick_w + gap) - gap)) / 2
    on = round(n * progress)
    for i in range(n):
        tx = start + i * (tick_w + gap)
        d.rounded_rectangle(s(tx, py0 + 50, tx + tick_w, py0 + 86), s(2.5), fill=acc if i < on else TICK_OFF)

    # 5) градиентный текст бренда (text/animated-gradient-text)
    brand_y = 556
    school = f"{SCHOOL_NAME}  ·  "
    d.text(s(96, brand_y), school, font=f("Manrope-SemiBold.ttf", 24), fill=MUTED, anchor="lm")
    bx = 96 + d.textlength(school, font=f("Manrope-SemiBold.ttf", 24)) / K
    gradient_text(img, s(bx, brand_y), "Код-класс", f("Manrope-Bold.ttf", 24), ["#ffaa40", "#e8623a", "#f5b46b"])
    d = ImageDraw.Draw(img, "RGBA")

    # плитка с эмодзи — объёмная, как кнопка Duolingo
    cx0, cy0, cx1, cy1 = 905, 140, 1145, 380
    d.rounded_rectangle(s(cx0, cy0 + 14, cx1, cy1 + 14), s(44), fill=mix(acc, BG, 0.45))
    d.rounded_rectangle(s(cx0, cy0, cx1, cy1), s(44), fill=PANEL_2, outline=acc, width=s(4))
    em = emoji_img(emoji, s(140))
    if em:
        img.alpha_composite(em, (s((cx0 + cx1) / 2) - em.width // 2, s((cy0 + cy1) / 2) - em.height // 2))

    # ровная карточка-статистика под плиткой, по той же оси
    stat_chip(img, (cx0, 430, cx1, 520), stat[0], stat[1], acc)
    d = ImageDraw.Draw(img, "RGBA")

    # стрелка ↗ в кружке — в правом верхнем углу карточки
    ax, ay = x1 - 44, y0 + 44
    d.ellipse(s(ax - 22, ay - 22, ax + 22, ay + 22), fill=PANEL_2)
    for seg in [(ax - 7, ay + 7, ax + 7, ay - 7), (ax - 4, ay - 7, ax + 7, ay - 7), (ax + 7, ay - 7, ax + 7, ay + 4)]:
        d.line(s(*seg), fill=MUTED, width=s(3.5))

    BANNERS_DIR.mkdir(exist_ok=True)
    img.convert("RGB").resize((W, H), Image.LANCZOS).save(BANNERS_DIR / f"{name}.png", optimize=True)
    print("✓", name)


def main() -> None:
    lessons = sum(len(t["lessons"]) for t in TRACKS)
    make("main", "#D97757", "Учимся программировать", "Уроки по классам, практика, звёзды и рейтинг школы",
         "1–11 класс", "🎓", 0.62, (str(lessons), "уроков"))
    make("grades", "#D97757", "Выбери свой класс", "Подберу курс программирования под твой возраст",
         "Шаг 1", "🏫", 0.15, (str(len(TRACKS)), "курсов"))
    make("progress", "#D97757", "Мой прогресс", "Звёзды, звания, значки и пройденные уроки", "Статистика", "🏆", 0.8,
         ("15", "значков"))
    make("top", "#D97757", "Рейтинг школы", "Лучшие юные программисты", "Топ-10", "🥇", 1.0, ("#1", "место ждёт"))
    make("daily", "#D97757", "Задача дня", "Одна задача — одна бонусная звезда", "+1 звезда", "🎯", 0.4, ("+1", "звезда"))
    for i, t in enumerate(TRACKS):
        quiz = sum(len(l["quiz"]) for l in t["lessons"])
        make(f"track_{t['id']}", t["color"], t["title"], t["subtitle"], grades_label(t), t["emoji"],
             (i + 1) / len(TRACKS), (str(quiz), "заданий"))


if __name__ == "__main__":
    main()
