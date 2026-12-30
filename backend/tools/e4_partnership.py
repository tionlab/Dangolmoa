"""e4_partnership — 제휴 추천 (팀원이 만든 jeju_partnership_tool 을 앱에 맞게 옮김). 지침: tools/_partner.py · _partner_plan.py

가까운 가게 중 제휴 후보를 고르고 공동 행사안(혜택 · 교환 방법 · 방문 순서)을 제안한다. 후보는 공개 자료(VISIT JEJU 여행장소)에서 이름으로 업종을 추정한 것이고
영업 여부는 모른다. 혜택은 전부 「확인 필요」 제안이다. 제안 글은 앱 LLM 이 쓰고(실패하면 규칙 제안), 이름 · 주소 · 좌표 · 출처는 자료에서만 가져온다.
실제 제휴 메시지 발송은 하지 않는다 (제안 초안까지).
우리 가게와 같은 업종(후보 자료 분류 칸 기준)은 후보 · 모델 결과 · 규칙 제안 어디에서도 내보내지 않는다. 분류를 모르는 후보도 뺀다.
"""
from __future__ import annotations

import re
from pathlib import Path

from agent.settings import WORKSPACE_DIR
from tools import _glance
from tools import _kakao, _partner, _partner_plan, _ui
from tools._base import ToolResult, table, tool

DATA = Path(__file__).resolve().parents[1] / "data"
FILES = [(DATA / "public" / "partner_candidates_hub.csv", False), (DATA / "dummy" / "partner_candidates_dummy.csv", True)]
FEEDBACK = Path(WORKSPACE_DIR) / "partner_feedback.json"
CATS = ["카페", "디저트", "식당", "기념품", "체험"]


def _locate(lat, lon, address: str, bjd: str, rows: list[dict]) -> tuple[float, float, str] | None:
    if lat and lon:
        return float(lat), float(lon), "입력한 좌표"
    hit = _kakao.geocode(address or bjd)
    if hit:
        return float(hit["y"]), float(hit["x"]), "카카오 주소 검색"
    near = [r for r in rows if bjd and bjd in r["road_address"]]
    if near:
        return (sum(float(r["latitude"]) for r in near) / len(near), sum(float(r["longitude"]) for r in near) / len(near), f"{bjd} 후보 가게들의 가운데")
    return None


EXTRA = ("추가 글쓰기 규칙: store_offer 와 partner_offer 는 각 가게가 줄 혜택 한 가지를 구체적으로 짧은 명사구로 쓴다 (예: 구매 금액 10% 할인, 하루 최대 20회. '제안합니다' 같은 서술어 없이). "
         "visit_order 에는 두 가게가 함께 할 수 있는 공동 행사 방법 2~3가지를 「1) … 2) … 3) …」 형식으로 쓴다. "
         "redemption_method 는 손님이 혜택을 받는 방법 한 문장. 「확인 필요」 같은 말은 붙이지 않되, 이미 합의된 것처럼 쓰지도 않는다.")


def _planner(payload: dict) -> str:
    """팀 공용 planner 에 글쓰기 규칙만 덧붙인다 (검증 · 같은 업종 거부는 _partner_plan 이 그대로 한다)"""
    text = payload["instructions"].replace("반드시 「확인 필요」 제안으로 쓴다", "제안으로 쓴다")
    return _partner_plan.llm_planner({**payload, "instructions": f"{text} {EXTRA}"})


def _clean(s: str) -> str:
    s = re.sub(r"\(?\s*(확인 필요|필요 확인|확인 요망)\s*\)?\s*:?", "", str(s or ""))
    s = re.sub(r"^\s*(우리 가게|상대 가게|제휴 가게)\s*(\([^)]*\))?\s*:\s*", "", s).strip(" .")
    return re.sub(r"\s*(혜택을 제공하는 방안을|하는 방안을|혜택을|을|를)?\s*제안(합니다|드립니다|함)$", "", s).strip(" .")


def _methods(p: dict, partner_ko: str, ai: bool) -> list[str]:
    found = [m.strip(" .,;") for m in re.split(r"\s*\d\)\s*", _clean(p["visit_order"])) if m.strip(" .,;")] if ai else []
    if len(found) >= 2:
        return found[:3]
    return [f"서로 영수증을 보여 주면 상대 가게에서 할인 ({partner_ko} ↔ 우리 가게)",
            "두 가게 도장을 모두 모으면 작은 선물을 주는 스탬프 투어",
            "서로 가게에 상대 가게 소개 카드 · 쿠폰을 두고 SNS 에 함께 소개"]


def _offers(p: dict, ai: bool) -> tuple[str, str]:
    if ai and _clean(p["store_offer"]) and _clean(p["partner_offer"]):
        return _clean(p["store_offer"]), _clean(p["partner_offer"])
    return "상대 매장 영수증을 보여 주면 구매 금액 10% 할인, 하루 최대 20회", "우리 매장 영수증을 보여 주면 구매 금액 10% 할인, 하루 최대 20회"


def _invite(store_name: str, store_ko: str, partner: str, mine: str, theirs: str, days: int) -> str:
    who = f"저희는 {store_name}입니다" if store_name else f"저희는 근처에서 {store_ko}을(를) 운영하고 있습니다"
    return (f"안녕하세요. {who}. {days}일간 상호 방문 행사를 제안드립니다. 우리 매장 제안: {mine}. "
            f"제휴 매장({partner}) 제안: {theirs}. 고객은 먼저 구매한 매장의 증빙으로 {days}일 이내 상대 매장에서 혜택을 사용합니다. "
            "시범 운영 일정과 양측 혜택을 함께 협의하고 싶습니다.")


@tool(
    name="e4_partnership",
    title="제휴 추천",
    description=(
        "우리 가게 가까이의 다른 가게 중 서로 손님을 보내 줄 제휴 후보를 고르고, 공동 행사안(두 가게 혜택 · 교환 방법 · 방문 순서)을 제안한다. "
        "'근처 어느 가게와 제휴하면 좋아?', '옆 카페랑 같이 할 이벤트 짜 줘', '체험 업체와 손님 교환하고 싶어' 같은 질문에 사용한다. "
        "우리 가게와 같은 업종(예: 카페끼리)은 추천하지 않고 다른 업종만 고른다. biz 에 우리 업종(카페 · 디저트 · 식당 · 기념품 · 체험 중 하나에 가까운 말)이 꼭 필요하다. "
        "후보는 공개 자료에서 이름으로 업종을 추정한 것이라 영업 여부는 모르고, 혜택은 모두 확인이 필요한 제안이다. 거리는 직선거리다. "
        "가게 위치는 address 나 bjd(동네) 로 찾거나 latitude · longitude 로 준다. 폐업 · 위치 오류를 알게 되면 report_id 와 report_status 로 기록해 다음부터 뺀다."
    ),
    params={
        "store_name": {"type": "string", "description": "우리 가게 이름"},
        "biz": {"type": "string", "description": "우리 가게 업종 (예: 카페, 디저트, 식당, 기념품점, 체험). 같은 업종 가게는 추천에서 빠집니다"},
        "address": {"type": "string", "description": "우리 가게 주소 (좌표를 찾는 데 씀)"},
        "bjd": {"type": "string", "description": "법정동 · 읍면동 (주소가 없을 때 대신)"},
        "latitude": {"type": "number", "description": "위도 (알면)"},
        "longitude": {"type": "number", "description": "경도 (알면)"},
        "goal": {"type": "string", "description": "제휴로 이루고 싶은 목표 (예: 평일 손님 늘리기, 관광객 서로 보내기)"},
        "radius_km": {"type": "number", "description": "찾을 반경 km (기본 3, 0.1~50)"},
        "partner_categories": {"type": "array", "items": {"type": "string", "enum": CATS}, "description": "원하는 제휴 상대 업종 (비우면 우리와 다른 업종 전체. 우리와 같은 업종은 골라도 빠집니다)"},
        "redemption_days": {"type": "integer", "description": "쿠폰 교환 기간 일수 (1~7, 기본 7)"},
        "max_results": {"type": "integer", "description": "제안 개수 (1~3, 기본 3)"},
        "use_llm": {"type": "boolean", "description": "제안 글을 LLM 이 쓰게 할지 (기본 true, 실패하면 규칙 제안)"},
        "report_id": {"type": "string", "description": "폐업 · 위치 오류를 기록할 후보 id (예: VJ-1a2b3c4d5e)"},
        "report_status": {"type": "string", "enum": ["closed", "wrong_location", "declined", "reopen"], "description": "closed 폐업 · wrong_location 위치 오류 · declined 이번엔 거절 · reopen 기록 취소"},
    },
    required=[],
)
@_glance.tints("e4")   # 강조 색 (_glance.TINTS)
def run(store_name: str = "", biz: str = "", address: str = "", bjd: str = "", latitude: float | None = None, longitude: float | None = None,
        goal: str = "", radius_km: float = 3, partner_categories: list | None = None, redemption_days: int = 7, max_results: int = 3,
        use_llm: bool = True, report_id: str = "", report_status: str = "") -> ToolResult:
    notes = []
    if report_id and report_status:
        try:
            _partner.record_feedback(report_id.strip(), report_status, FEEDBACK)
            notes.append(f"후보 {report_id} 를 「{report_status}」 로 기록했습니다." + (" 다음부터 후보에서 뺍니다." if report_status in ("closed", "wrong_location") else ""))
        except (ValueError, OSError) as e:
            notes.append(f"기록하지 못했습니다: {e}")
    path, dummy = next(((p, d) for p, d in FILES if p.exists()), (None, False))
    if path is None:
        msg = "제휴 후보 자료가 없습니다. 허브 자료를 받은 뒤 `python -m data.hub.build_public` 로 만들거나 더미 파일을 넣어 주세요."
        return ToolResult(llm={"안내": msg}, ui=_ui.report("제휴 추천", [_ui.notice(msg, "warn")]))
    rows = _partner.read_candidates(path)
    store_cat = _partner.category_of(biz)
    if store_cat in (None, "unknown"):                          # 우리 업종을 모르면 '다른 업종'인지 확인할 수 없다
        msg = (f"우리 업종 「{biz}」 을(를) 분류하지 못했습니다. " if biz else "우리 업종이 필요합니다. ") + "카페 · 디저트 · 식당 · 기념품 · 체험 중 가까운 말로 알려 주세요."
        return ToolResult(llm={"안내": msg}, ui=_ui.report("제휴 추천", [_ui.notice(msg, "warn")]), dummy=dummy)
    store_ko = _partner.CATEGORY_KO[store_cat]
    where = _locate(latitude, longitude, address, bjd, rows)
    if where is None:
        msg = "우리 가게 위치를 찾지 못했습니다. 주소나 동네(예: 함덕리, 애월읍)를 넣어 주세요."
        return ToolResult(llm={"안내": msg}, ui=_ui.report("제휴 추천", [_ui.notice(msg, "warn")]))
    lat, lon, how = where
    store = {"name": store_name or "우리 가게", "latitude": lat, "longitude": lon, "category": biz}
    days, limit = min(7, max(1, int(redemption_days or 7))), min(3, max(1, int(max_results or 3)))
    if isinstance(partner_categories, str):                     # 화면 입력 칸은 "카페, 체험" 글로 들어온다
        partner_categories = [x for x in partner_categories.replace("·", ",").split(",") if x.strip()]
    asked = {c for c in (_partner.category_of(str(x).strip()) for x in (partner_categories or [])) if c and c != "unknown"}
    target = asked - {store_cat}
    if asked and not target:
        msg = f"우리 가게와 같은 업종({store_ko})끼리는 추천하지 않습니다. 다른 업종을 골라 주세요."
        return ToolResult(llm={"안내": msg}, ui=_ui.report("제휴 추천", [_ui.notice(msg, "warn")]), dummy=dummy)
    if asked - target:
        notes.append(f"우리와 같은 업종({store_ko})은 원하는 업종에서 뺐습니다.")
    radius_km = min(50, max(0.1, float(radius_km or 3)))
    r = _partner.recommend(store, goal, rows, feedback=_partner.load_feedback(FEEDBACK), radius=radius_km, days=days,
                           max_results=limit, target=target, planner=_planner if use_llm else None)
    props, cands, ai = r["proposals"], r["candidates"], r["generation"] == "model"
    for p in props:
        p["ko"] = _partner.CATEGORY_KO.get(p["partner_category"], "")
        p["methods"] = _methods(p, p["ko"], ai)
        p["mine"], p["theirs"] = _offers(p, ai)
        p["invite"] = _invite(store_name.strip(), store_ko, p["partner_name"], p["mine"], p["theirs"], days)
    caveats = ["후보는 공개 자료에서 이름으로 업종을 추정했고 지금 영업하는지는 모릅니다. 연락해서 확인하세요.", "거리는 직선거리이며 이동 시간이 아닙니다.",
               "혜택 · 교환 방법은 제안일 뿐 상대 가게가 약속한 것이 아닙니다.", f"위치는 {how}로 정했습니다.",
               f"우리 업종은 「{store_ko}」로 보고, 후보 자료의 분류 칸이 {store_ko}인 곳과 분류 칸이 비었거나 알 수 없는 곳은 뺐습니다. "
               "분류 칸은 공개 자료의 가게 이름으로 미리 추정해 둔 값이라 실제 업종과 다를 수 있습니다."]
    if dummy:
        caveats.append("가상(더미) 데이터 기준 결과입니다.")
    if r["generation"] != "model" and use_llm and cands:
        caveats.append("AI 가 제안 글을 쓰지 못해 기본 제안으로 보여 드려요.")
    if not cands:
        caveats.append(f"반경 {radius_km:g}km 안에 조건에 맞는 후보가 없습니다. 반경을 넓히거나 업종 조건을 풀어 보세요.")
    blocks = [
        _ui.stats([_ui.stat("제휴 제안", len(props), "곳", f"반경 {radius_km:g}km"), _ui.stat("조건에 맞는 후보", r["eligible"], "곳", f"{len(cands)}곳을 검토"),
                   _ui.stat("같은 업종이라 뺀 곳", r["rejected"].get("same_category", 0), "곳", f"우리 업종 {store_ko}"),
                   _ui.stat("쿠폰 사용 기간", days, "일", "AI 맞춤 제안" if r["generation"] == "model" else "기본 제안")]),
        *[_ui.notice(n, "info") for n in notes],
        _ui.cards("제휴 후보와 공동 행사안", [
            {"tag": f"{i}순위 · {p['ko']}", "title": p["partner_name"],
             "lines": [f"공동 행사 {'①②③'[n]} {m}" for n, m in enumerate(p["methods"])],
             "meta": [["우리 매장 제공", p["mine"]], ["제휴 매장 제공", p["theirs"]],
                      ["직선거리", f"{p['straight_line_km']:.2f}km"], ["주소", p["road_address"]], ["후보 id", p["candidate_id"]],
                      ["교환 기간", f"{days}일"]], "tone": "good" if i == 1 else ""}
            for i, p in enumerate(props, 1)]) if props else None,
        _ui.cards("가게에 보낼 제휴 제안 메시지 (초안)", [{"tag": f"{i}순위", "title": p["partner_name"], "lines": [p["invite"]]}
                                                 for i, p in enumerate(props, 1)]) if props else None,
        table(["후보 id", "가게", "업종(추정)", "직선거리(km)", "주소"],
              [[c["candidate_id"], c["partner_name"], _partner.CATEGORY_KO.get(c["partner_category"], ""), f"{c['straight_line_km']:.2f}", c["road_address"]] for c in cands],
              title="검토한 후보 (가까운 순)", note="출처: 제주관광공사 VISIT JEJU 여행장소 · 폐업이면 report_id 로 알려 주세요") if cands else None,
    ]
    llm = {"상태": f"제휴 제안 {len(props)}곳 (같은 업종 제외)", "우리_업종": store_ko, "목표": goal or "미입력", "반경_km": radius_km,
           "제안": [{"가게": p["partner_name"], "업종_추정": p["ko"], "직선거리_km": p["straight_line_km"], "공동_행사": p["methods"],
                   "생성": "AI 제안" if ai else "기본 제안"} for p in props],
           "안내": "혜택은 제안이며 상대 가게와 아직 합의 전, 영업 여부 모름. 제안 메시지 초안은 화면 카드에 있음", "기록": notes or None}
    return ToolResult(llm=llm, ui=_ui.report("제휴 추천", [b for b in blocks if b], summary=f"{store_ko} · {store['name']} 주변 다른 업종 {len(props)}곳 제안"),
                      evidence=[{"dataset": "제주관광공사 VISIT JEJU 여행장소 (제주데이터허브 1349, 이름으로 업종 추정)" + (" [DUMMY]" if dummy else ""),
                                 "file": path.name, "period": "자료 내려받은 시점 기준 (영업 여부 · 기간 표기 없음)", "rows": r["source_rows"],
                                 "filter": f"{address or bjd or '입력 좌표'} 반경 {radius_km:g}km · 우리 업종({store_ko}) 제외 · 후보 {len(cands)}곳"}],
                      caveats=caveats, dummy=dummy)
