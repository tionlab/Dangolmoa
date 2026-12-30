"""d2_promo_copy — 이달의 시즌 · 검색 키워드 · 가게 정보로 채널별 홍보 문구 재료와 초안을 만들고, 과장 · 금지 표현을 검수한다.

D2 홍보 문구.
데이터: VISIT JEJU 검색어 트렌드(허브) · D1 시즌 캘린더 결과. 글을 다듬는 일은 에이전트(LLM)가 이 재료와 규격을 받아 한다.
LLM 에게 가는 것은 키워드 · 라벨 · 규격뿐이라 센터 수치가 섞이지 않는다.
"""
import re
from datetime import datetime

from tools import _glance
from tools._base import ToolResult, table, tool
from tools import _datasets, _hubdata, _ui
from tools.d1_season_calendar import calendar

CHANNELS = {  # 채널 → (글 길이, 해시태그 수, 쓰는 법)
    "인스타그램": ("첫 줄 20자 안 + 본문 3~5줄", "8~12개", "첫 줄에 눈길을 끄는 한마디, 줄바꿈을 넉넉히, 마지막 줄에 위치 · 영업 시간"),
    "블로그": ("제목 25자 안 + 본문 600~1,000자", "5개 안팎", "제목에 동네 + 업종 + 대표 상품, 소제목 3개(상품 · 분위기 · 찾아오는 길)"),
    "네이버 플레이스": ("소식 150자 안", "없음", "지금 달라진 점 한 가지(신메뉴 · 행사 · 영업 시간)만 짧게"),
}
BANNED = {  # 표현 → 이유
    r"최고|최상|제일|가장 (맛있|싼|저렴)|1위|일등|넘버원": "객관적 근거 없이 쓰면 부당한 표시 · 광고가 될 수 있는 최상급 표현",
    r"유일|최초|원조|독점": "증명 자료가 있어야 쓸 수 있는 표현",
    r"100%|무조건|절대|보장|확실": "결과를 단정하는 표현",
    r"치료|예방|완치|특효|효능|면역력|다이어트 효과|항암|해독": "식품을 약처럼 보이게 하는 표현 (식품 표시 · 광고 금지)",
    r"공짜|무료 증정(?!.{0,12}(까지|한정|선착순))": "조건 없는 무료로 오해할 수 있음. 기간 · 수량 조건을 함께 적기",
}
FOREIGN_LANG = {"중국": "중국어 간체", "일본": "일본어", "대만": "중국어 번체", "홍콩": "중국어 번체", "동남아": "영어", "기타외국": "영어",
                "서구-기타": "영어", "미국": "영어", "싱가폴": "영어", "말레이시아": "영어", "태국": "영어", "베트남": "영어", "인도네시아": "영어"}
GENERIC = {"제주", "여행", "제주도", "제주여행", "제주도여행", "코로나", "날씨", "일상", "사진", "국내여행", "여행지", "관광지", "서귀포시", "제주시"}


def mz_tags(n: int = 8) -> list[str]:
    """MZ 세대가 제주 여행 글(인스타그램 · 블로그, 코로나 이후)에 함께 많이 쓰는 말 (허브 879)"""
    mz = _hubdata.mz_words()
    if mz.empty:
        return []
    mz = mz[(mz["period"] == "코로나_후") & mz["channel"].isin(["인스타그램", "블로그"]) & ~mz["word"].isin(GENERIC)]
    return list(mz.groupby("word")["count"].sum().sort_values(ascending=False).head(n).index)


def month_keywords(month: int, n: int = 6) -> list[tuple[str, float]]:
    """그 달에 유난히 많이 찾는 검색어 (그 달 평균 ÷ 키워드의 열두 달 평균)"""
    st = _datasets.search_trend()
    if st.empty:
        return []
    st = st.assign(m=st["base_year_month"].str[4:6].astype(int))
    by = st.groupby(["keyword", "m"])["search_idx"].mean().unstack()
    lift = (by[month] / by.mean(axis=1)).dropna().sort_values(ascending=False) if month in by.columns else []
    return [(k, float(v)) for k, v in lift.head(n).items() if v >= 1.05]


def check(text: str) -> list[dict]:
    """글 안의 과장 · 금지 표현"""
    found = []
    for pat, why in BANNED.items():
        for m in re.finditer(pat, text or ""):
            found.append({"표현": m.group(0), "이유": why})
    return found


def _drafts(shop: str, where: str, product: str, point: str, words: list[str], season: str, target: str,
            extra: tuple = ()) -> dict[str, str]:
    kw = words[0] if words else "제주"
    hook = {"성수기": f"{kw} 보러 온 김에", "비수기": "한가한 지금이 딱 좋은", "평수기": f"{kw} 계절에 만나는"}.get(season, "제주에서 만나는")
    who = {"관광객": "여행 중 잠깐 쉬어 가세요", "도민": "동네 단골님들 먼저 맛보세요", "외국인": "Welcome to Jeju"}.get(target, "들러 주세요")
    tags = " ".join(f"#{t.replace(' ', '')}" for t in dict.fromkeys([where, f"{where}맛집", product, shop, *words[:4], *extra[:3], "제주여행", "제주"]) if t)
    return {
        "인스타그램": f"{hook} {product} 🍊\n\n{point}\n{who}.\n\n📍 {where} {shop}\n{tags}",
        "블로그": f"[{where} {shop}] {hook} {product}\n\n1. {product}: {point}\n2. 분위기: (가게 사진과 함께 한두 줄)\n3. 찾아오는 길: (주소 · 주차 · 영업 시간)",
        "네이버 플레이스": f"{hook} {product} 준비했어요. {point}. {who}.",
    }


@tool(
    name="d2_promo_copy",
    title="홍보 문구",
    description=(
        "이달의 시즌(성수기 · 비수기)과 많이 찾는 검색 키워드, 가게 정보로 인스타그램 · 블로그 · 네이버 플레이스 홍보 문구의 재료 · 규격 · 초안 · 해시태그를 만든다. "
        "'홍보글 써 줘', '인스타 문구 만들어 줘', '해시태그 추천해 줘' 같은 질문에 먼저 호출하고, 돌려받은 재료와 채널 규격에 맞춰 문구를 다듬어 쓴다. "
        "draft 에 글을 넣으면 과장 · 금지 표현(최고 · 유일 · 효능 등)을 검수한다. 완성한 문구는 draft 로 다시 넣어 검수를 통과시킨다."
    ),
    params={
        "biz": {"type": "string", "description": "업종 (예: 카페)"},
        "product": {"type": "string", "description": "알릴 상품 · 메뉴 (예: 귤 라떼)"},
        "store_name": {"type": "string", "description": "가게 이름"},
        "bjd": {"type": "string", "description": "법정동 (예: 애월읍). 비우면 제주"},
        "strengths": {"type": "string", "description": "강점 · 내세울 점 (예: 바다 전망, 직접 졸인 감귤청)"},
        "target": {"type": "string", "enum": ["자동", "관광객", "도민", "외국인"], "description": "누구에게 알릴지 (기본 자동: 관광객 의존도로 고름)"},
        "month": {"type": "integer", "description": "홍보할 달 (1~12). 비우면 이번 달"},
        "draft": {"type": "string", "description": "검수할 문구. 넣으면 과장 · 금지 표현을 찾아 준다"},
    },
    required=["biz", "product"],
)
@_glance.tints("d2_promo")   # 강조 색 (_glance.TINTS)
def run(biz: str, product: str, store_name: str = "", bjd: str = "", strengths: str = "", target: str = "자동",
        month: int = 0, draft: str = "") -> ToolResult:
    month = int(month) if month and 1 <= int(month) <= 12 else datetime.now().month
    try:
        cal = calendar(biz, bjd)
    except Exception:  # noqa: BLE001 (동네 이름이 안 맞아도 문구는 만든다)
        cal = calendar(biz, "")
    row = cal["rows"][month - 1]
    season = row["label"]
    dep = cal["dependency"] or 0
    if target == "자동":
        target = "관광객" if dep >= 45 or season == "성수기" else "도민"
    keys = month_keywords(month)
    words = [k for k, _ in keys]
    where = cal["bjd"] or (bjd or "제주")
    shop = store_name or "우리 가게"
    point = (strengths or "").split(",")[0].strip() or f"{where}에서 만나는 {product}"
    events, mz = row.get("events", [])[:3], mz_tags()
    drafts = _drafts(shop, where, product, point, words, season, target, tuple(mz))
    issues = check(draft) if draft else []
    own = {ch: check(text) for ch, text in drafts.items()}
    lang = [FOREIGN_LANG[k] for k, _ in cal["nation"][:2] if k in FOREIGN_LANG]
    lang = list(dict.fromkeys(lang)) or ["영어"]
    blocks = [
        _ui.stats([
            _ui.stat(f"{month}월 시즌", season, "", "시즌 달력 기준", "good" if season == "성수기" else "warn" if season == "비수기" else ""),
            _ui.stat("알릴 대상", target, "", f"관광객 의존도 {dep:.0f}%"),
            _ui.stat("이달의 키워드", " · ".join(words[:3]) or "-", "", "VISIT JEJU 검색 기준"),
            _ui.stat("외국어 버전", " · ".join(lang), "", "외국인 입도 상위 국적"),
        ]),
        _ui.notice(f"{month}월 축제 · 행사: {' · '.join(events)} — 행사 시기에 맞춰 올리면 검색에 함께 걸립니다." if events else "", "info"),
        _ui.notice(f"검수: 넣은 문구에서 고칠 표현 {len(issues)}곳을 찾았습니다." if draft and issues else
                   "검수: 넣은 문구에 과장 · 금지 표현이 없습니다." if draft else "", "warn" if issues else "info"),
        table(["표현", "이유"], [[i["표현"], i["이유"]] for i in issues], title="고칠 표현") if issues else None,
        _ui.cards("채널별 초안 (AI 도우미에게 맡기면 가게 말투로 다듬어 드려요)", [
            {"tag": ch, "title": CHANNELS[ch][0], "lines": text.split("\n"), "meta": [["해시태그", CHANNELS[ch][1]]],
             "tone": "warn" if own[ch] else ""} for ch, text in drafts.items()]),
        _ui.bars(f"{month}월에 많이 찾는 검색어 (평소 대비 배수)", [{"label": k, "value": v, "display": f"{v:.1f}배"} for k, v in keys]) if keys else None,
        _ui.bars("MZ 세대가 제주 여행 글에 함께 쓰는 말 (해시태그 후보)", [{"label": w, "value": len(mz) - i, "display": f"{i + 1}위"} for i, w in enumerate(mz)])
        if mz else None,
        table(["채널", "글 길이", "해시태그", "쓰는 법"], [[ch, *spec] for ch, spec in CHANNELS.items()], title="채널 규격"),
    ]
    return ToolResult(
        llm={"홍보_달": f"{month}월", "시즌": season, "대상": target, "지역": where, "가게": shop, "상품": product, "내세울_점": point,
             "이달의_키워드": words, "이달의_행사": events, "MZ_연관어": mz, "채널_규격": {ch: {"길이": s[0], "해시태그": s[1], "쓰는_법": s[2]} for ch, s in CHANNELS.items()},
             "외국어_버전_권장": lang, "금지_표현_기준": list(BANNED.values()),
             "검수_결과": issues if draft else "draft 없음 (완성한 문구를 draft 로 넣으면 검수)",
             "작성_지침": "채널마다 규격에 맞춰 한 벌씩 쓰고, 이달의 키워드 1~2개를 자연스럽게 넣는다. 최상급 · 효능 표현은 쓰지 않는다."},
        ui=_ui.report(f"{shop} · {product} 홍보 문구", blocks, summary=f"{month}월 · {season} · 대상 {target} · {where}"),
        evidence=[{"dataset": "VISIT JEJU 검색어 트렌드 (제주데이터허브)", "period": "2020-12~2025-07", "filter": f"{month}월 검색 배수 상위"},
                  {"dataset": "시즌 달력 결과 · 주요 행사 (VISIT JEJU 축제행사)", "filter": f"업종={biz}, 지역={cal['unit']}, {month}월"},
                  {"dataset": "MZ 세대 제주도 여행 소셜데이터 · 연관어 (제주데이터허브)", "period": "2018-07~2021-06", "filter": "인스타그램 · 블로그, 코로나 이후"}],
        caveats=["초안은 틀에 맞춘 글입니다. 가게 말투로 다듬어 쓰세요.", "금지 표현 검수는 자주 걸리는 표현만 봅니다. 가격 · 원산지 표시는 따로 확인하세요.",
                 "행사 일정은 지난 개최 시기 기준이라 올해 날짜는 주최 측 공지를 확인하세요.", "리뷰 키워드 자료는 공개 데이터에 평점만 있어 쓰지 않았습니다."],
        dummy=cal["dummy"],
    )
