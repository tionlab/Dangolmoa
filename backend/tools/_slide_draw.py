"""발표 슬라이드 한 장 그리기 (D5 발표 영상). PPT 처럼 표지 · 본문 · 마무리 세 가지 틀, 16:9 와 9:16.

배경은 단색 테마(색 + 둥근 무늬) 또는 생성 이미지(어둡게 덮음). 한글은 템플릿이 정확히 얹는다 (_card_draw 와 같은 글꼴 · 줄바꿈).
자막(지금 읽는 문장)은 caption() 이 슬라이드 위에 따로 얹는다.
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

from tools._card_draw import COLORS, wrap
from tools._image_gen import font

SIZES = {"16:9": (1920, 1080), "9:16": (1080, 1920)}
WHITE, SOFT, MUTED = (255, 255, 255), (226, 233, 236), (176, 188, 194)


def _mix(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(x * (1 - t) + y * t) for x, y in zip(a, b))


def background(size: tuple, color: tuple, image: Image.Image | None = None, kind: str = "body") -> Image.Image:
    """단색 테마 또는 생성 이미지 배경. 본문 장은 글이 잘 읽히게 더 어둡고 흐리게"""
    w, h = size
    if image is None:                                   # 짙은 남색 바탕 + 테마 색 무늬 (발표 자료 느낌)
        top, bottom = _mix(color, (16, 22, 32), 0.86), (12, 16, 24)
        bg = Image.new("RGB", (1, h))
        bg.putdata([_mix(top, bottom, y / max(1, h - 1)) for y in range(h)])
        bg = bg.resize(size)
        d = ImageDraw.Draw(bg, "RGBA")
        r = int(max(w, h) * 0.42)
        d.ellipse((w - r, -r // 2, w + r // 2, r), fill=(*color, 92 if kind == "cover" else 46))
        d.ellipse((-r // 2, h - r // 1.4, r // 1.6, h + r // 2), fill=(*color, 22))
        return bg
    scale = max(w / image.width, h / image.height)
    img = image.resize((int(image.width * scale) + 1, int(image.height * scale) + 1))
    left, top = (img.width - w) // 2, (img.height - h) // 2
    img = img.crop((left, top, left + w, top + h))
    if kind != "cover":
        img = img.filter(ImageFilter.GaussianBlur(6))
    return Image.blend(img, Image.new("RGB", size, (10, 14, 18)), 0.45 if kind == "cover" else 0.66)


def _lines(d, x: int, y: int, text: str, fnt, fill, width: int, gap: int, limit: int = 99) -> int:
    for line in wrap(d, text, fnt, width)[:limit]:
        d.text((x, y), line, font=fnt, fill=fill)
        y += fnt.size + gap
    return y


def slide(bg: Image.Image, kind: str, title: str, points: list[str], page: str = "", footer: str = "",
          color: tuple = COLORS["청록"]) -> Image.Image:
    """kind: cover(표지) · body(본문) · close(마무리). points 는 요점 줄 (표지는 부제)"""
    img = bg.copy()
    w, h = img.size
    tall = h > w
    pad = int(w * (0.08 if tall else 0.065))
    s = w / 1920 if not tall else w / 1080 * 0.9             # 글자 크기 배율
    d = ImageDraw.Draw(img, "RGBA")
    inner = w - 2 * pad
    if kind == "cover":
        tfont, sfont = font(int(112 * s)), font(int(50 * s), "regular")
        y = int(h * (0.30 if tall else 0.28))
        d.rectangle((pad, y - int(44 * s), pad + int(140 * s), y - int(30 * s)), fill=color)
        y = _lines(d, pad, y, title, tfont, WHITE, inner, int(22 * s), 4) + int(26 * s)
        for p in points[:3]:
            y = _lines(d, pad, y, p, sfont, SOFT, inner, int(12 * s), 3) + int(10 * s)
    elif kind == "body":
        tfont, bfont = font(int((84 if not tall else 76) * s)), font(int((56 if not tall else 48) * s), "regular")
        y = int(h * (0.14 if tall else 0.13))
        if page:
            d.text((pad, y), page, font=font(int(38 * s)), fill=color)
            y += int(64 * s)
        y = _lines(d, pad, y, title, tfont, WHITE, inner, int(16 * s), 3)
        d.rectangle((pad, y + int(28 * s), pad + int(110 * s), y + int(38 * s)), fill=color)
        y += int(92 * s)
        dot = int(14 * s)
        for p in points[:6]:
            d.ellipse((pad, y + bfont.size // 2 - dot // 2, pad + dot, y + bfont.size // 2 + dot // 2), fill=color)
            y = _lines(d, pad + int(40 * s), y, p, bfont, SOFT, inner - int(40 * s), int(12 * s), 3) + int(22 * s)
    else:
        tfont, bfont = font(int(92 * s)), font(int(48 * s), "regular")
        y = int(h * (0.32 if tall else 0.28))
        y = _lines(d, pad, y, title, tfont, WHITE, inner, int(16 * s), 3)
        d.rectangle((pad, y + int(16 * s), pad + int(140 * s), y + int(26 * s)), fill=color)
        y += int(70 * s)
        for p in points[:4]:
            y = _lines(d, pad, y, p, bfont, SOFT, inner, int(12 * s), 2) + int(14 * s)
    if footer:                                          # 가게 이름 · 쪽수는 오른쪽 위 (아래는 자막 자리)
        ff = font(int(30 * s), "regular")
        d.text((w - pad - d.textlength(footer, font=ff), int(pad * 0.55)), footer, font=ff, fill=MUTED)
    return img


def caption(img: Image.Image, text: str) -> Image.Image:
    """지금 읽는 문장을 아래 띠에 얹는다 (소리 없이 봐도 내용이 전해지게)"""
    out = img.copy()
    w, h = out.size
    tall = h > w
    fnt = font(int((40 if tall else 38) * (w / (1080 if tall else 1920)) * (1.0 if tall else 1.15)), "regular")
    d = ImageDraw.Draw(out, "RGBA")
    width = int(w * 0.84)
    lines = wrap(d, text, fnt, width)[:3]
    if not lines or not text.strip():
        return out
    lh = fnt.size + 12
    box_h = lh * len(lines) + 36
    y0 = h - box_h - int(h * (0.12 if tall else 0.06))
    d.rounded_rectangle(((w - width) // 2 - 28, y0, (w + width) // 2 + 28, y0 + box_h), radius=18, fill=(0, 0, 0, 165))
    y = y0 + 18
    for line in lines:
        d.text(((w - d.textlength(line, font=fnt)) // 2, y), line, font=fnt, fill=WHITE)
        y += lh
    return out
