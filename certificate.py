"""
🖼 Sertifikat (natija kartochkasi) generatori — Pillow orqali, 1080x1350 PNG.
Emoji ishlatilmaydi (shriftlarda yo'q), hammasi chizma shakllar bilan chiziladi.
Shrift: fonts/bold.ttf va fonts/regular.ttf joylashtirsangiz, shu ishlatiladi
(o'zbekcha belgilar uchun DejaVu Sans yoki Arial tavsiya etiladi).
"""
import io
import math
import random
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350

BOLD_PATHS = [
    "fonts/bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
REG_PATHS = [
    "fonts/regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
]

# daraja -> (asosiy rang, sarlavha)
ACCENTS = {
    "gold": (255, 200, 60),
    "box": (240, 85, 95),
    "mandarin": (255, 150, 45),
    "nuts": (205, 155, 100),
    "coal": (160, 172, 190),
}


def _font(size: int, bold: bool = True):
    for p in BOLD_PATHS if bold else REG_PATHS:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _fit(draw, text, max_w, start, bold=True, min_size=28):
    size = start
    while size > min_size:
        f = _font(size, bold)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return _font(min_size, bold)


def _center(draw, y, text, font, fill):
    w = draw.textlength(text, font=font)
    draw.text(((W - w) / 2, y), text, font=font, fill=fill)


def _wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _star(draw, cx, cy, r, fill, points=5, inner=0.45):
    pts = []
    for i in range(points * 2):
        ang = -math.pi / 2 + i * math.pi / points
        rad = r if i % 2 == 0 else r * inner
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    draw.polygon(pts, fill=fill)


def _snowflake(draw, cx, cy, r, color):
    for k in range(3):
        a = k * math.pi / 3
        dx, dy = r * math.cos(a), r * math.sin(a)
        draw.line([(cx - dx, cy - dy), (cx + dx, cy + dy)], fill=color, width=2)


def _tree(draw, x, base_y, h, color, snow):
    w = h * 0.62
    for i in range(4):
        top = base_y - h + i * h * 0.22
        half = w * (0.28 + i * 0.24) / 1.0 / 2
        draw.polygon([(x, top), (x - half, top + h * 0.34), (x + half, top + h * 0.34)], fill=color)
        draw.polygon([(x, top), (x - half * 0.35, top + h * 0.12), (x + half * 0.35, top + h * 0.12)], fill=snow)
    draw.rectangle([x - h * 0.05, base_y - h * 0.08, x + h * 0.05, base_y], fill=(80, 55, 35))


def make_certificate(
    friend_name: str,
    owner_name: str,
    score: int,
    total: int,
    tier: str,
    tier_title: str,
    comment: str,
    channel: str = "t.me/Quvonch_mumin616",
    bot_username: str = "",
) -> bytes:
    accent = ACCENTS.get(tier, ACCENTS["gold"])
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)

    # fon: vertikal gradient
    top, bot = (9, 20, 46), (27, 62, 104)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))

    # qor
    rnd = random.Random(f"{friend_name}{owner_name}{score}")
    for _ in range(170):
        x, y, r = rnd.randint(0, W), rnd.randint(0, H), rnd.choice([1, 1, 2, 2, 3, 4])
        c = rnd.randint(170, 255)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(c, c, 255))
    for _ in range(12):
        side = rnd.choice([(80, 135), (W - 135, W - 80)])
        _snowflake(d, rnd.randint(*side), rnd.randint(80, H - 260), rnd.randint(9, 16), (190, 210, 245))

    # archalar (pastki burchaklar)
    for x, h in [(100, 150), (170, 105), (W - 100, 150), (W - 170, 105)]:
        _tree(d, x, H - 62, h, (22, 92, 70), (235, 242, 255))
    d.rounded_rectangle([40, H - 70, W - 40, H - 40], radius=8, fill=(230, 238, 252))

    # ramka
    d.rounded_rectangle([40, 40, W - 40, H - 40], radius=34, outline=accent, width=5)
    d.rounded_rectangle([60, 60, W - 60, H - 60], radius=26, outline=accent, width=2)

    # sarlavha
    f_small = _font(30)
    title_txt = "Q O R B O B O   S O V G ' A S I"
    _center(d, 105, title_txt, f_small, accent)
    _center(d, 160, "SERTIFIKAT", _font(118), (255, 255, 255))
    # chiziq + yulduz
    d.line([(190, 318), (W / 2 - 40, 318)], fill=accent, width=3)
    d.line([(W / 2 + 40, 318), (W - 190, 318)], fill=accent, width=3)
    _star(d, W / 2, 318, 22, accent)

    # ism
    _center(d, 360, "Ushbu sertifikat taqdim etiladi", _font(34, False), (205, 219, 245))
    f_name = _fit(d, friend_name, W - 220, 96)
    _center(d, 425, friend_name, f_name, accent)

    # tavsif
    desc = f"{owner_name} haqidagi bilimi uchun"
    f_desc = _fit(d, desc, W - 200, 38, bold=False)
    _center(d, 545, desc, f_desc, (225, 233, 250))

    # ball halqasi
    cx, cy, R = W // 2, 780, 160
    d.ellipse([cx - R - 14, cy - R - 14, cx + R + 14, cy + R + 14], outline=accent, width=3)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=(12, 28, 58), outline=accent, width=10)
    for k in range(12):  # halqa atrofidagi nuqtalar
        a = k * math.pi / 6
        px, py = cx + (R + 38) * math.cos(a), cy + (R + 38) * math.sin(a)
        _star(d, px, py, 9, accent, inner=0.5)
    score_txt = f"{score}/{total}"
    f_sc = _fit(d, score_txt, 2 * R - 70, 128)
    bb = d.textbbox((0, 0), score_txt, font=f_sc)
    d.text((cx - (bb[2] - bb[0]) / 2 - bb[0], cy - (bb[3] - bb[1]) / 2 - bb[1] - 22), score_txt,
           font=f_sc, fill=(255, 255, 255))
    pct = round(score / total * 100) if total else 0
    _center(d, cy + 58, f"{pct}%  ANIQLIK", _font(30), accent)

    # sovg'a nomi va izoh
    _center(d, 1005, "QORBOBO SOVG'ASI", _font(28, False), (190, 205, 235))
    f_t = _fit(d, tier_title.upper(), W - 200, 70)
    _center(d, 1043, tier_title.upper(), f_t, accent)
    f_c = _font(33, False)
    y = 1138
    for line in _wrap(d, comment, f_c, W - 260)[:2]:
        _center(d, y, line, f_c, (225, 233, 250))
        y += 44

    # pastki yozuv
    date = datetime.now().strftime("%d.%m.%Y")
    foot = f"{channel}  |  {date}"
    if bot_username:
        foot = f"@{bot_username}  |  {foot}"
    f_f = _fit(d, foot, W - 330, 27, bold=False, min_size=18)
    w = d.textlength(foot, font=f_f)
    d.rounded_rectangle([(W - w) / 2 - 22, H - 118, (W + w) / 2 + 22, H - 78], radius=20, fill=(9, 20, 46))
    d.text(((W - w) / 2, H - 112), foot, font=f_f, fill=accent)

    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


if __name__ == "__main__":  # sinov: python certificate.py
    data = make_certificate("Madinabonu", "Quvonch", 8, 10, "box", "Katta sovg'a qutisi",
                            "Juda yaxshi bilasiz! Qorbobo sizdan mamnun.", bot_username="qorbobo_bot")
    open("test_cert.png", "wb").write(data)
    print("test_cert.png tayyor")
