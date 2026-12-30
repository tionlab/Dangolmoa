"""a1_store_profile — 가게 위치 · 주변 경쟁 가게 확인: 지도 + 반경별 같은 업종 수 · 가장 가까운 경쟁 가게 · 관광명소 · 숙박 · 주차장.

데이터: 카카오 로컬(주소 · 장소 검색), 법정동 기준표(허브). 센터 수치는 쓰지 않는다. 다른 분석에 쓸 법정동 · 업종 연결도 함께 확인한다.
"""
import re

from tools import _glance
from tools._base import ToolResult, table, tool
from tools import _datasets, _kakao, _scope, _ui


MENU_WORDS = [  # (메뉴 이름에 든 낱말, 메뉴 대분류)
    (("아메리카노", "라떼", "커피", "에스프레소", "콜드브루", "모카"), "커피류"), (("에이드", "주스", "스무디", "차", "티", "쉐이크"), "음료류"),
    (("케이크", "케익", "마카롱", "쿠키", "푸딩", "타르트", "와플"), "디저트류"), (("빵", "크루아상", "베이글", "스콘", "샌드위치"), "빵류"),
    (("빙수", "아이스크림", "젤라또"), "빙과류"), (("국수", "라면", "냉면", "우동", "파스타면"), "면류"), (("덮밥", "비빔밥", "볶음밥", "정식", "백반"), "밥류"),
    (("찌개", "탕", "전골", "해장국", "국밥"), "탕/찌개류"), (("구이", "흑돼지", "갈비", "삼겹"), "구이류"), (("회", "물회", "해물", "전복", "초밥"), "회/해산물류"),
    (("맥주", "소주", "막걸리", "하이볼", "와인"), "주류"), (("파스타", "피자", "스테이크", "리조또"), "양식류"), (("떡볶이", "김밥", "튀김", "순대"), "분식류"),
]


def find_bjd_in(text: str) -> str:
    """주소 글 안에서 법정동 이름 찾기 (긴 이름부터). 없으면 ''"""
    flat = (text or "").replace(" ", "")
    for name in sorted(_scope.bjd_list(), key=len, reverse=True):
        if name in flat or (len(name) > 2 and name.rstrip("동읍면리") in flat):
            return name
    return ""


def _menu_groups(menus: list[str]) -> list[list[str]]:
    """메뉴 이름 → 메뉴 분류 (외식업 POS 메뉴 세분류 이름과 맞춰 본다)"""
    df = _datasets.pos_menu_sub()
    name_cols = [c for c in df.columns if c.endswith("_nm")]
    rows = []
    for menu in menus:
        hit = "-"
        key = menu.replace(" ", "")
        for col in reversed(name_cols):                      # 세분류 → 대분류 순으로 찾는다
            names = df[col].dropna().unique()
            match = next((n for n in names if str(n).replace(" ", "") in key or key in str(n).replace(" ", "")), None)
            if match:
                big = df.loc[df[col] == match, name_cols[0]].iloc[0] if name_cols else match
                hit = f"{big} › {match}" if big != match else str(match)
                break
        if hit == "-":                                       # 분류표에 이름이 없으면 흔한 낱말로 대분류만 맞춘다
            hit = next((g for words, g in MENU_WORDS if any(w in key for w in words)), "-")
        rows.append([menu, hit])
    return rows


def _level(n: int, lo: int, hi: int, words=("적음", "보통", "많음")) -> str:
    return words[0] if n < lo else words[2] if n >= hi else words[1]


@tool(
    name="a1_store_profile",
    title="가게 위치 · 주변 경쟁 가게 확인",
    description=(
        "가게 주소로 위치를 지도에 찍고, 주변 상권을 사장님 눈높이로 정리한다: 반경 300m · 500m · 1km 안 같은 업종 가게 수와 가장 가까운 경쟁 가게, "
        "1km 안 관광명소 · 숙박(관광객이 머무는 곳), 500m 안 음식점 · 주차장. '우리 가게 주변 경쟁은?', '근처에 같은 가게가 몇 개야?', "
        "'우리 가게 위치 확인' 같은 질문에 사용한다. 다른 분석에 쓸 법정동 · 업종 연결도 함께 확인한다."
    ),
    params={
        "address": {"type": "string", "description": "가게 주소 (예: 제주시 애월읍 애월해안로 200). 없으면 동네 이름"},
        "bjd": {"type": "string", "description": "법정동 (주소가 없을 때 대신)"},
        "biz": {"type": "string", "description": "업종 (예: 카페, 흑돼지 고깃집)"},
        "menus": {"type": "string", "description": "주요 메뉴 · 상품, 쉼표로 구분 (선택)"},
    },
    required=["biz"],
)
@_glance.tints("a1")   # 강조 색 (_glance.TINTS)
def run(biz: str, address: str = "", bjd: str = "", menus: str = "") -> ToolResult:
    where = (address or "").strip() or (bjd or "").strip()
    geo = _kakao.geocode(where) if where else None          # 카카오 주소 → 좌표 · 법정동
    bjd = geo["bjd"] if geo and geo["bjd"] in _scope.region_map() else find_bjd_in(where) or (bjd or "")
    region, city = _scope.region_map().get(bjd, ("", "")) if bjd else ("", "")
    if not geo:
        msg = ("가게 위치를 찾지 못했습니다. 「설정 › 내 가게」에 도로명 주소를 넣어 주세요." if _kakao.available()
               else "지도 검색 키가 없어 위치를 찾을 수 없습니다.")
        return ToolResult(llm={"안내": msg, "법정동": bjd or "미확인"}, ui=_ui.report("가게 위치 · 주변 경쟁", [_ui.notice(msg, "warn")]))
    x, y = geo["x"], geo["y"]
    near = _kakao.nearby(biz, x, y, 1000)                     # 1km 안 같은 업종 (가까운 순, 최대 45곳)
    c300, c500, c1k = (sum(1 for p in near if p["distance"] <= r) for r in (300, 500, 1000))
    capped = len(near) >= 45
    sights_n, sights = _kakao.category("AT4", x, y, 1000, 5)
    stay_n, _ = _kakao.category("AD5", x, y, 1000, 1)
    food_n, _ = _kakao.category("FD6", x, y, 500, 1)
    park_n, parks = _kakao.category("PK6", x, y, 500, 1)
    nearest = near[0] if near else None
    compete = _level(c500, 5, 15)
    tour = _level(sights_n + stay_n // 3, 3, 10, ("약함", "보통", "강함"))
    walk = _level(food_n, 10, 40, ("한산", "보통", "북적"))
    verdict = [
        {"tag": "경쟁", "title": f"같은 업종 경쟁 {compete}", "tone": "warn" if compete == "많음" else "good" if compete == "적음" else "",
         "lines": [f"500m 안에 같은 업종 {c500}{'곳 이상' if capped and c500 == len(near) else '곳'}" + (f", 가장 가까운 곳은 {nearest['name']} ({nearest['distance']}m)" if nearest else ""),
                   "차별점(대표 메뉴 · 분위기 · 영업 시간)을 분명히 하세요." if compete == "많음" else "경쟁이 적어 동네 손님을 붙잡기 좋은 자리입니다." if compete == "적음" else "비슷한 가게가 적당히 있어 비교 손님이 옵니다."]},
        {"tag": "관광객", "title": f"관광객 흐름 {tour}", "tone": "good" if tour == "강함" else "",
         "lines": [f"1km 안 관광명소 {sights_n}곳 · 숙박 {stay_n}곳",
                   "관광객 동선 위에 있습니다. 지도 앱(카카오 · 네이버) 등록과 사진 찍기 좋은 자리를 챙기세요." if tour == "강함" else "관광객보다 동네 손님 위주입니다. 단골 이벤트가 효과적입니다." if tour == "약함" else "관광객과 동네 손님이 섞입니다."]},
        {"tag": "유동", "title": f"주변 상권 {walk}", "tone": "",
         "lines": [f"500m 안 음식점 {food_n}곳 · 주차장 {park_n}곳",
                   "주차 안내를 가게 소개에 꼭 넣으세요." if park_n == 0 else f"가장 가까운 주차장: {parks[0]['name']} ({parks[0]['distance']}m)" if parks else ""]},
    ]
    menu_list = [m.strip() for m in re.split(r"[,\n]", menus or "") if m.strip()][:20]
    menu_rows = _menu_groups(menu_list) if menu_list else []
    card = _datasets.card_usage_emd()
    pat = _datasets.biz_pattern(biz)
    card_biz = sorted(card.loc[card["biz_nm"].str.contains(pat, na=False, regex=True), ["biz_cd", "biz_nm"]].drop_duplicates().itertuples(index=False))
    blocks = [
        {"kind": "map", "address": geo["address"], "biz": biz, "radius": 500},
        _ui.stats([
            _ui.stat("500m 안 같은 업종", c500, "곳", f"300m {c300}곳 · 1km {c1k}{'곳+' if capped else '곳'}", "warn" if compete == "많음" else "good" if compete == "적음" else ""),
            _ui.stat("가장 가까운 경쟁 가게", nearest["distance"] if nearest else "-", "m" if nearest else "", nearest["name"] if nearest else "반경 1km 안 없음"),
            _ui.stat("1km 안 관광명소", sights_n, "곳", f"숙박 {stay_n}곳"),
            _ui.stat("500m 안 주차장", park_n, "곳", f"음식점 {food_n}곳", "warn" if park_n == 0 else ""),
        ]),
        _ui.cards("우리 가게 자리 한눈에", verdict),
        _ui.bars("거리별 같은 업종 가게 수", [{"label": f"{r}m 안", "value": n, "display": f"{n}곳"} for r, n in (("300", c300), ("500", c500), ("1,000", c1k))],
                 note="카카오 장소 검색 기준 · 등록되지 않은 가게는 빠집니다"),
        table(["가까운 같은 업종 가게", "거리", "종류"], [[p["name"], f'{p["distance"]}m', p["category"].split(" > ")[-1]] for p in near[:10]],
              title="가까운 경쟁 가게 10곳") if near else None,
        table(["근처 관광명소", "거리", "종류"], [[p["name"], f'{p["distance"]}m', p["category"]] for p in sights], title="손님을 끌어오는 근처 관광명소") if sights else None,
        table(["메뉴", "분석에 쓰는 메뉴 분류"], menu_rows, title="메뉴 연결") if menu_rows else None,
    ]
    return ToolResult(
        llm={"주소": geo["address"], "법정동": bjd or "미확인", "권역": region, "시": city,
             "같은_업종_수": {"300m": c300, "500m": c500, "1km": f"{c1k}{'+' if capped else ''}"}, "경쟁_강도": compete,
             "가장_가까운_경쟁_가게": f"{nearest['name']} {nearest['distance']}m" if nearest else "1km 안 없음",
             "관광객_흐름": tour, "1km_관광명소": [p["name"] for p in sights], "주변_상권": walk, "500m_주차장_수": park_n,
             "분석_연결": {"bjd": bjd, "카드_업종": [n for _, n in card_biz[:3]]}, "다음": "다른 분석 툴에는 bjd=법정동, biz=업종을 그대로 넣는다."},
        ui=_ui.report(f"{geo['address']} · 주변 상권", [b for b in blocks if b], summary=f"{biz} · {bjd or '동네 미확인'} · 반경 1km"),
        evidence=[{"dataset": "카카오 로컬 API (주소 검색 · 장소 검색)", "filter": f"반경 300m~1km, 낱말={biz} · 관광명소 · 숙박 · 음식점 · 주차장"}],
        caveats=["카카오에 등록된 장소 기준이라 등록되지 않은 가게는 빠집니다. 같은 업종은 이름 · 업종 낱말로 찾아 일부 다른 가게가 섞일 수 있습니다.",
                 "거리는 직선거리입니다."],
        dummy=False,
    )
