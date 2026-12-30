"""d3_card_news — 홍보 문구로 5~7장 카드뉴스 PNG 세트를 만든다. 배경은 이미지 생성 모델(OpenAI Images 표준, 기본 Krea-2-Turbo), 한글 글자는 템플릿으로 얹는다.

D3 카드뉴스(갈래 ①).
이미지 모델에는 그림 설명만 보낸다. 모델이 없거나 늦으면 색 배경 템플릿으로 만든다 (기획서 예외 처리).
결과 파일: workspace/public/cardnews/<묶음>/01.png … + cards.zip → 화면에서 /api/files/… 로 연다.
"""
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path

from tools._base import ToolResult, tool
from tools import _card_draw, _image_gen, _ui

try:
    from agent.settings import WORKSPACE_DIR
except Exception:  # noqa: BLE001 (단독 실행)
    WORKSPACE_DIR = Path(__file__).resolve().parents[1] / "workspace"

OUT_DIR = Path(WORKSPACE_DIR) / "public" / "cardnews"
KEEP_SETS = 30                # 남겨 둘 카드뉴스 묶음 수
SCENES = {  # 업종 → 그림 설명 (영어, 글자 없는 사진)
    "카페": "a cozy seaside cafe table in Jeju island with a citrus drink and dessert",
    "베이커리": "freshly baked bread and pastries on a wooden counter in a small Jeju bakery",
    "한식": "a warm Korean meal table with Jeju local side dishes",
    "고깃집": "Jeju black pork grilling on a charcoal grill, close up",
    "횟집": "fresh sashimi platter on a table by the Jeju sea",
    "기념품": "handmade Jeju souvenirs and tangerine themed goods on a shop shelf",
    "숙박": "a calm guesthouse room with a window view of the Jeju sea",
}
STYLE = "soft natural light, editorial food and travel photography, shallow depth of field, empty space for text, no text, no letters, no watermark"


def _prompt(biz: str, product_en: str) -> str:
    scene = next((v for k, v in SCENES.items() if k in (biz or "")), "a small local shop in Jeju island, tangerine trees and basalt stone wall")
    return f"{scene}{', ' + product_en if product_en else ''}, {STYLE}"


_EMOJI = re.compile("[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F\u200D]")


def _plain(text: str) -> str:
    """글꼴에 없는 이모지는 카드에서 네모로 깨지므로 뺀다"""
    return re.sub(r"\s{2,}", " ", _EMOJI.sub("", text or "")).strip()


def _points(text: str) -> list[str]:
    return [p.strip(" -·•\t") for p in re.split(r"[\n/|]+", text or "") if p.strip(" -·•\t")]


def _draft_points(title: str, store_name: str, biz: str) -> list[str]:
    """본문이 비어 있으면 제목 · 가게 · 업종으로 3줄을 AI 가 쓴다. 실패하면 제목에서 뽑은 기본 문구"""
    try:
        from agent import llm
        from agent.settings import load_settings
        s = load_settings()
        prompt = (f"제주 {biz or '소상공인'} 가게{(' ' + store_name) if store_name else ''}의 인스타 카드뉴스 제목 「{title}」에 맞는 본문 3줄을 쓴다. "
                  "한 줄은 「짧은 제목: 설명」 모양, 제목 8자 이내, 설명 25자 이내, 쉬운 말, 이모지 금지. 줄바꿈으로 3줄만 출력.")
        out = llm.generate(s, prompt).text or ""
        got = _points(out)[:3]
        if got:
            return got
    except Exception:  # noqa: BLE001
        pass
    return [f"오늘의 이야기: {title}", "찾아오시는 길: 가게 위치와 시간을 확인해 주세요", "단골 혜택: 오시면 작은 선물을 드려요"]


@tool(
    name="d3_card_news",
    title="카드뉴스",
    description=(
        "홍보 문구로 인스타그램용 카드뉴스(4:5, 5~7장) PNG 세트를 만든다. 표지 1장 + 본문 3~5장 + 마무리 1장. "
        "배경 그림은 이미지 생성 모델이 그리고 한글 글자는 템플릿으로 정확히 얹는다. "
        "'카드뉴스 만들어 줘', '그 글로 이미지 만들어 줘' 같은 요청에 사용한다. 먼저 d2_promo_copy 로 문구를 정한 뒤 "
        "title(표지 제목) 과 points(본문 한 장에 한 줄, 줄바꿈으로 구분, '제목: 설명' 형식)를 넘긴다."
    ),
    params={
        "title": {"type": "string", "description": "표지 제목 (20자 안팎)"},
        "points": {"type": "string", "description": "본문 (비우면 AI 가 제목에 맞춰 씀). 한 장에 한 줄씩 줄바꿈으로 구분 (3~5줄). '제목: 설명' 형식이면 제목과 설명을 나눠 그린다"},
        "store_name": {"type": "string", "description": "가게 이름"},
        "biz": {"type": "string", "description": "업종 (예: 카페). 배경 그림 분위기를 고르는 데 쓴다"},
        "closing": {"type": "string", "description": "마지막 장 안내 (예: 주소 · 영업 시간)"},
        "color": {"type": "string", "enum": list(_card_draw.COLORS), "description": "포인트 색 (기본 청록)"},
        "image_prompt": {"type": "string", "description": "배경 그림 설명 (영어). 비우면 업종에 맞춰 자동"},
        "ai_image": {"type": "boolean", "description": "이미지 생성 모델로 배경을 그릴지 (기본 true). false 면 색 배경 템플릿"},
    },
    required=["title"],
)
def run(title: str, points: str, store_name: str = "", biz: str = "", closing: str = "", color: str = "청록",
        image_prompt: str = "", ai_image: bool = True) -> ToolResult:
    title, closing, store_name = _plain(title), _plain(closing), _plain(store_name)
    items = [_plain(x) for x in _points(points)[:5]]
    if (title or "").strip() and not items:
        items = _draft_points(title.strip(), store_name, biz)        # 본문을 안 적어도 만들어 준다
    if not (title or "").strip() or not items:
        msg = "표지 제목(title)이 필요합니다."
        return ToolResult(llm={"오류": msg}, ui=_ui.report("입력 확인", [_ui.notice(msg, "warn")]))
    rgb = _card_draw.COLORS.get(color, _card_draw.COLORS["청록"])
    started = time.perf_counter()
    cover_img = None
    use_ai = bool(ai_image) and _image_gen.configured()
    if use_ai:                                           # 배경 그림은 한 장만 그려 표지 · 본문 · 마무리에 밝기만 달리해 쓴다 (툴 제한 60초 안에 끝내기)
        cover_img = _image_gen.generate(image_prompt.strip() or _prompt(biz, ""))
    got_ai = cover_img is not None
    shop = (store_name or "").strip()
    slides = [_card_draw.slide(_card_draw.background(cover_img, rgb, 0.42), "cover", title.strip(), shop, tag=biz or "제주", color=rgb)]
    body_bg = _card_draw.background(cover_img, rgb, 0.68)
    captions = ["표지: " + title.strip()]
    for i, line in enumerate(items, start=1):
        head, _, desc = line.partition(":")
        slides.append(_card_draw.slide(body_bg, "body", head.strip(), desc.strip(), tag=f"{i:02d}", footer=shop, color=rgb))
        captions.append(f"{i:02d}. {head.strip()}")
    slides.append(_card_draw.slide(_card_draw.background(cover_img, rgb, 0.6), "close", shop or "놀러 오세요",
                                   closing.strip() or "저장해 두고 제주 여행 때 들러 주세요", tag="INFO", color=rgb))
    captions.append("마무리")

    set_id = f"{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    folder = OUT_DIR / set_id
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o2775)                                 # 팀 계정에서도 정리할 수 있게
    for old in sorted(p for p in OUT_DIR.iterdir() if p.is_dir())[:-KEEP_SETS]:      # 오래된 묶음은 지운다
        shutil.rmtree(old, ignore_errors=True)
    names = []
    for i, img in enumerate(slides, start=1):
        name = f"{i:02d}.png"
        img.save(folder / name, optimize=True)
        names.append(name)
    with zipfile.ZipFile(folder / "cards.zip", "w") as z:
        for name in names:
            z.write(folder / name, name)
    base = f"/api/files/cardnews/{set_id}"
    how = f"이미지 생성 모델({_image_gen.settings()['model']}) 배경" if got_ai else "색 배경 템플릿"
    why = "" if got_ai else ("이미지 생성 모델이 설정되지 않았습니다 (agent/config.yaml 의 image.base_url 또는 JEJU_IMAGE_BASE_URL)." if not _image_gen.configured() else
                            "배경 그림을 끈 상태입니다." if not ai_image else
                            "이미지 생성 모델이 준비 중이거나 응답이 늦어 색 배경으로 만들었습니다. 1~2분 뒤 다시 실행하면 그림 배경으로 만듭니다.")
    return ToolResult(
        llm={"만든_장수": len(names), "배경": how, "구성": captions, "파일_묶음": f"{base}/cards.zip", "안내": why or "화면에서 미리 보고 내려받을 수 있다."},
        ui=_ui.report(f"{shop or title} 카드뉴스", [
            _ui.notice(why, "warn"),
            {"kind": "images", "title": f"카드뉴스 {len(names)}장 (1080 × 1350)", "items": [{"src": f"{base}/{n}", "caption": c} for n, c in zip(names, captions)],
             "download": {"href": f"{base}/cards.zip", "label": "PNG 묶음 내려받기"}},
        ], summary=f"{how} · {time.perf_counter() - started:.0f}초"),
        evidence=[{"dataset": "입력한 홍보 문구", "filter": f"표지 1 · 본문 {len(items)} · 마무리 1"}],
        caveats=["배경 그림은 생성 이미지라 실제 가게 · 상품 모습과 다릅니다. 실제 사진으로 바꾸면 더 좋습니다.",
                 "글자는 템플릿으로 얹었습니다. 한 장에 글이 길면 줄여 주세요."],
    )
