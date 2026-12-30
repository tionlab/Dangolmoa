"""d5_promo_video — 발표형 홍보 영상 (기획서 D5 갈래②). 영상 생성 모델 대신, 슬라이드 + 같은 목소리 내레이션 + 자막으로 만든다.

대본 · 슬라이드 글은 에이전트(LLM)가 쓰고, 이 툴은 그리기 · 읽기 · 합치기만 한다 (몇 분 걸려 백그라운드로 돌고 화면이 진행률을 보여 준다).
배경: 단색 테마 또는 Krea 생성 배경 한 장. 음성: VoxCPM2 (OpenAI 호환 음성 엔드포인트, 서버의 기준 목소리를 따라 읽음).
LLM 에게는 장 수 · 예상 시간 · 검수 결과만 돌려준다 (센터 수치를 쓰지 않는 툴).
"""
from __future__ import annotations

import re

from tools._base import ToolResult, table, tool
from tools import _d5_auto, _tts, _ui, _video_job
from tools.d2_promo_copy import check

MAX_SLIDES, MAX_NARRATION, MAX_TOTAL = 10, 320, 1600


def _from_script(script: str) -> list[dict]:
    """글 형식: 빈 줄로 장을 나누고, 첫 줄 = 제목, '- ' = 요점, '> ' = 읽을 대본 (없으면 요점을 이어 읽음)"""
    slides = []
    for block in re.split(r"\n\s*\n", (script or "").strip()):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        points = [ln[1:].strip() for ln in lines[1:] if ln[0] in "-•·*"]
        said = " ".join(ln[1:].strip() for ln in lines[1:] if ln.startswith(">"))
        rest = [ln for ln in lines[1:] if ln[0] not in "-•·*>"]
        slides.append({"title": lines[0], "points": points + rest, "narration": said or ". ".join([lines[0], *points])})
    return slides


def _clean(slides) -> list[dict]:
    out = []
    for s in slides or []:
        if not isinstance(s, dict) or not str(s.get("title") or "").strip():
            continue
        pts = s.get("points") or []
        pts = [str(p).strip() for p in (pts if isinstance(pts, list) else str(pts).split("\n")) if str(p).strip()]
        out.append({"title": str(s["title"]).strip()[:60], "points": [p[:80] for p in pts[:6]],
                    "narration": str(s.get("narration") or "").strip()[:MAX_NARRATION]})
    return out


@tool(
    name="d5_promo_video",
    title="발표형 홍보 영상",
    description=(
        "홍보 내용을 PPT 발표처럼 슬라이드 + 내레이션(늘 같은 목소리) + 자막으로 된 MP4 영상으로 만든다. 영상 생성 모델은 쓰지 않는다. "
        "'홍보 영상 만들어 줘', '릴스 · 쇼츠용 영상', '가게 소개 영상', '발표 영상' 요청에 사용한다. "
        "먼저 d2_promo_copy 로 재료를 받은 뒤, 4~7장의 slides 를 직접 써서 넘긴다: 첫 장은 표지(제목 + 한 줄), 가운데는 요점 2~4개씩, 마지막 장은 방문 안내(주소 · 영업 시간). "
        "narration 은 그 장에서 소리 내어 읽을 1~3문장의 말투 문장(한 장 20~80자, 전체 40~90초 분량). 과장 · 금지 표현은 쓰지 않는다. "
        "몇 분 걸려 화면에서 진행률을 보여 주므로, 부른 뒤에는 '만드는 중이며 화면에서 재생할 수 있다'고 안내한다."
    ),
    params={
        "title": {"type": "string", "description": "영상 제목 (표지 제목과 같아도 됨)"},
        "slides": {"type": "array", "description": "장 목록. 각 장: title(장 제목) · points(화면에 쓸 요점 목록) · narration(읽을 대본)",
                   "items": {"type": "object", "properties": {
                       "title": {"type": "string"}, "points": {"type": "array", "items": {"type": "string"}},
                       "narration": {"type": "string"}}, "required": ["title", "narration"]}},
        "script": {"type": "string", "description": "slides 대신 글로 넣을 때: 빈 줄로 장을 나누고 첫 줄 제목, '- ' 요점, '> ' 읽을 대본"},
        "store_name": {"type": "string", "description": "가게 이름 (화면 위쪽에 표시)"},
        "ratio": {"type": "string", "enum": ["16:9", "9:16"], "description": "화면 비율. 16:9 발표 · 유튜브, 9:16 릴스 · 쇼츠 (기본 16:9)"},
        "background": {"type": "string", "enum": ["단색", "AI 배경"], "description": "배경 (기본 단색). AI 배경은 Krea 로 한 장 그려 모든 장에 씀"},
        "bg_prompt": {"type": "string", "description": "AI 배경 그림 설명 (영어, 글자 없는 장면). 비우면 제목으로"},
        "color": {"type": "string", "enum": ["청록", "감귤", "보라", "초록"], "description": "테마 색 (기본 청록)"},
        "voice": {"type": "string", "enum": ["여성", "남성"], "description": "내레이션 목소리 (기본 여성, 늘 같은 목소리)"},
        "biz": {"type": "string", "description": "업종 (slides · script 를 비우면 이것과 아래 가게 정보로 대본을 자동으로 씀)"},
        "bjd": {"type": "string", "description": "동네"},
        "product": {"type": "string", "description": "대표 메뉴 · 상품"},
        "strengths": {"type": "string", "description": "가게 강점 (쉼표로)"},
        "menus": {"type": "string", "description": "주요 메뉴 · 상품 (쉼표로)"},
        "address": {"type": "string", "description": "주소 (마지막 장 방문 안내)"},
        "hours": {"type": "string", "description": "영업 시간"},
    },
    required=[],
)
def run(title: str = "", slides: list | None = None, script: str = "", store_name: str = "", ratio: str = "16:9",
        background: str = "단색", bg_prompt: str = "", color: str = "청록", voice: str = "여성", biz: str = "", bjd: str = "",
        product: str = "", strengths: str = "", menus: str = "", address: str = "", hours: str = "") -> ToolResult:
    if isinstance(slides, str):                                   # 화면 입력 칸에서 글로 들어온 경우
        script, slides = script or slides, None
    deck, auto = _clean(slides) or _clean(_from_script(script)), ""
    if len(deck) < 2:                                             # 아무것도 안 적었으면 가게 정보로 대본을 자동으로 쓴다
        made, auto = _d5_auto.write(store_name, biz, bjd, product, strengths, menus, address, hours)
        deck = _clean(made)
    if len(deck) < 2:
        msg = "슬라이드가 2장 이상 필요합니다. slides(제목 · 요점 · 대본) 또는 script 글을 넣어 주세요."
        return ToolResult(llm={"오류": msg}, ui=_ui.report("입력 확인", [_ui.notice(msg, "warn")]))
    deck = deck[:MAX_SLIDES]
    for s in deck:
        s["narration"] = s["narration"] or ". ".join([s["title"], *s["points"]])
    chars = sum(len(s["narration"]) for s in deck)
    if chars > MAX_TOTAL:
        msg = f"대본이 너무 깁니다 ({chars}자). 전체 {MAX_TOTAL}자(약 4분) 안으로 줄여 주세요."
        return ToolResult(llm={"오류": msg}, ui=_ui.report("입력 확인", [_ui.notice(msg, "warn")]))
    issues = check(" ".join([title, *[s["title"] + " " + " ".join(s["points"]) + " " + s["narration"] for s in deck]]))
    spec = {"title": title or deck[0]["title"], "slides": deck, "ratio": ratio if ratio in ("16:9", "9:16") else "16:9",
            "background": background, "bg_prompt": bg_prompt, "color": color, "voice": voice if voice in ("여성", "남성") else "여성",
            "footer": store_name}
    job = _video_job.submit(spec)
    est_audio = chars * 0.14                                   # 한국어 대본 1자 ≈ 0.14초 (VoxCPM2 실측)
    est_make = int(est_audio * 1.1 + len(deck) * 3 + (60 if background == "AI 배경" else 0) + 30)
    tts_ok = _tts.configured()
    blocks = [
        _ui.notice("대본을 비워 두셔서 가게 정보로 대본을 자동으로 썼습니다" + (" (AI 작성)." if auto == "LLM" else " (기본 틀).") + " 아래 표를 고쳐 다시 만들 수 있습니다.", "info") if auto else None,
        _ui.stats([
            _ui.stat("슬라이드", len(deck), "장", spec["ratio"]),
            _ui.stat("예상 길이", f"{est_audio:.0f}", "초", f"대본 {chars}자"),
            _ui.stat("만드는 시간", f"약 {max(1, round(est_make / 60))}", "분", "처음 부를 때는 음성 모델 로드 +2분"),
            _ui.stat("목소리", spec["voice"], "", "늘 같은 목소리" if tts_ok else "음성 설정 없음 → 자막만", "" if tts_ok else "warn"),
        ]),
        _ui.notice(f"고칠 표현이 {len(issues)}곳 있습니다: " + " · ".join(i["표현"] for i in issues[:5]), "warn") if issues else None,
        {"kind": "video", "title": spec["title"], "status_url": job["status_url"], "src": job["src"], "ratio": spec["ratio"]},
        table(["장", "제목", "화면 요점", "읽을 대본"], [[i + 1, s["title"], " · ".join(s["points"]), s["narration"]] for i, s in enumerate(deck)],
              title="대본"),
    ]
    return ToolResult(
        llm={"상태": "만드는 중 (화면의 영상 카드에서 진행률을 보고, 끝나면 재생 · 내려받기)", "작업": job["id"], "슬라이드_수": len(deck),
             "예상_길이_초": round(est_audio), "만드는_시간": f"약 {max(1, round(est_make / 60))}분", "목소리": spec["voice"],
             "배경": background, "검수_결과": issues or "고칠 표현 없음", **({"대본": f"자동 작성 ({auto})"} if auto else {})},
        ui=_ui.report(f"{spec['title']} · 발표 영상", blocks, summary=f"{len(deck)}장 · {spec['ratio']} · {background} · {spec['voice']} 목소리"),
        evidence=[{"dataset": "AI 도우미가 쓴 대본 (홍보 문구 재료 기반)", "filter": f"{len(deck)}장 · {chars}자"}],
        caveats=["슬라이드 글 · 대본은 화면에 그대로 들어갑니다. 가격 · 원산지 표시는 직접 확인하세요.",
                 "음성 모델이 쉬고 있었다면 첫 문장에서 1~2분 더 걸립니다."] + ([] if tts_ok else ["음성 설정이 없어 자막만 있는 영상이 됩니다."]),
    )
