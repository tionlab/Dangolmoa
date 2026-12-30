"""카드뉴스 한 장 그리기 (D3). 배경(생성 이미지 또는 색 배경) 위에 한글 글자를 템플릿대로 정확히 얹는다."""
from __future__ import annotations

from PIL import Image, ImageDraw

from tools._image_gen import font

W, H = 1080, 1350            # 인스타그램 4:5
PAD = 84
COLORS = {"청록": (14, 155, 163), "감귤": (238, 141, 45), "보라": (124, 89, 182), "초록": (47, 159, 108)}


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt, width: int) -> list[str]:
    """한글은 낱말 사이 · 글자 사이 어디서든 줄을 바꾼다. 낱말 단위를 먼저 시도"""
    lines = []
    for para in str(text).split("\n"):
        cur = ""
        for word in para.split(" "):
            trial = f"{cur} {word}".strip()
            if draw.textlength(trial, font=fnt) <= width:
                cur = trial
                continue
            if cur:
                lines.append(cur)
            cur = ""
            for ch in word:                       # 낱말 하나가 줄보다 길면 글자 단위로
                if draw.textlength(cur + ch, font=fnt) > width:
                    lines.append(cur)
                    cur = ""
                cur += ch
        lines.append(cur)
    return lines


def background(image: Image.Image | None, color: tuple, dark: float = 0.5) -> Image.Image:
    """생성 이미지를 화면에 꽉 채우고 어둡게 덮는다. 이미지가 없으면 색 배경 + 둥근 무늬"""
    if image is None:
        bg = Image.new("RGB", (W, H), color)
        d = ImageDraw.Draw(bg, "RGBA")
        d.ellipse((W - 520, -220, W + 220, 520), fill=(255, 255, 255, 34))
        d.ellipse((-260, H - 460, 360, H + 160), fill=(0, 0, 0, 30))
        return bg
    scale = max(W / image.width, H / image.height)
    img = image.resize((int(image.width * scale) + 1, int(image.height * scale) + 1))
    left, top = (img.width - W) // 2, (img.height - H) // 2
    img = img.crop((left, top, left + W, top + H))
    return Image.blend(img, Image.new("RGB", (W, H), (12, 18, 22)), dark)


def _block(draw, y: int, text: str, fnt, fill, gap: int = 14, width: int = W - 2 * PAD) -> int:
    for line in wrap(draw, text, fnt, width):
        draw.text((PAD, y), line, font=fnt, fill=fill)
        y += fnt.size + gap
    return y


def slide(bg: Image.Image, kind: str, title: str, body: str = "", tag: str = "", footer: str = "", color: tuple = COLORS["청록"]) -> Image.Image:
    """kind: cover(표지) · body(본문) · close(마무리)"""
    img = bg.copy()
    d = ImageDraw.Draw(img)
    white, soft = (255, 255, 255), (232, 238, 240)
    if tag:
        f = font(34)
        w = d.textlength(tag, font=f) + 44
        d.rounded_rectangle((PAD, PAD, PAD + w, PAD + 64), radius=32, fill=color if kind != "body" else white)
        d.text((PAD + 22, PAD + 10), tag, font=f, fill=white if kind != "body" else color)
    if kind == "cover":
        shade = Image.new("L", (1, H), 0)                 # 아래쪽을 어둡게 깔아 밝은 사진 위에서도 제목이 읽히게
        shade.putdata([int(max(0, (y - H * 0.35) / (H * 0.65)) * 190) for y in range(H)])
        img.paste((8, 12, 16), (0, 0), shade.resize((W, H)))
        d = ImageDraw.Draw(img)
        lines = wrap(d, title, font(96), W - 2 * PAD)
        y = H - PAD - 150 - len(lines) * 112 - (80 if body else 0)
        y = _block(d, max(y, 240), title, font(96), white, gap=16)
        if body:
            _block(d, y + 18, body, font(44, "regular"), soft)
    elif kind == "body":
        y = _block(d, 300, title, font(76), white, gap=16)
        d.rectangle((PAD, y + 16, PAD + 120, y + 24), fill=color)
        if body:
            _block(d, y + 64, body, font(46, "regular"), soft, gap=20)
    else:
        y = _block(d, 420, title, font(84), white, gap=16)
        if body:
            _block(d, y + 30, body, font(46, "regular"), soft, gap=20)
    if footer:
        d.text((PAD, H - PAD - 40), footer, font=font(34, "regular"), fill=soft)
    return img
