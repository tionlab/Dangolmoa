"""B2 개선 처방 — B1 진단의 원인에 처방 규칙을 맞춰 실행 과제 5선과 기대효과(갭 회복 시 예상 증가액)를 계산한다.

순서: B1 진단 → 원인별 처방 규칙 매칭 → 과제 5선 → 기대효과(What-if)
데이터: B1 결과 · 프랜차이즈 업종 통계(비용 구조) · 상권 객단가
과제 문장을 우리 가게 말투로 다듬는 일은 LLM 이 한다. 이 툴은 과제 · 근거 · 금액 계산까지만 한다.
"""
from tools import _glance
from tools._base import ToolResult, table, tool
from tools import _datasets, _scope, _ui
from tools import b1_sales_diagnosis as b1


def _a(title, how, kpi, recover, cost, lead):
    return {"title": title, "how": how, "kpi": kpi, "recover": recover, "cost": cost, "lead": lead}


# 원인 → 처방 (recover: 그 원인으로 벌어진 차이 중 이 과제로 되찾는다고 보는 비율)
RULES = {
    "객수": [
        _a("지도 · 검색 노출 정비", "네이버 플레이스 · 카카오맵 · 구글 지도에 영업시간 · 대표 메뉴 · 사진 10장 이상을 맞추고 리뷰에 답글을 단다",
           "지도 유입 수 · 신규 결제 건수", 0.25, "낮음", "1주"),
        _a("재방문 쿠폰", "첫 결제 손님에게 2주 안에 쓰는 재방문 쿠폰(스탬프)을 준다", "재방문 비율", 0.20, "낮음", "1주"),
        _a("가게 앞 유입 장치", "입간판 · 대표 메뉴 가격 표시 · 포장 창구로 지나가는 사람이 들어오게 한다", "시간당 입점 수", 0.15, "중간", "2주"),
    ],
    "객단가": [
        _a("세트 · 곁들임 구성", "가장 많이 팔리는 메뉴에 곁들임을 묶은 세트를 메뉴판 맨 위에 둔다", "세트 선택률 · 객단가", 0.35, "낮음", "1주"),
        _a("상위 가격대 대표 상품 1종", "상권 판매단가 범위 위쪽에 맞춘 대표 상품을 1종 낸다 (후보는 「신메뉴 · 새 상품 아이디어」에서 볼 수 있어요)",
           "대표 상품 판매 비중", 0.25, "중간", "4주"),
        _a("포장 · 선물 상품", "가져가는 상품(포장 세트 · 선물 박스)을 계산대 옆에 둔다", "포장 매출 비중", 0.15, "중간", "3주"),
    ],
    "시간대": [
        _a("{slot} 한정 구성", "{slot} 시간대에만 파는 구성이나 할인으로 빈 시간을 채운다", "{slot} 결제 건수", 0.30, "낮음", "1주"),
        _a("{slot} 운영 점검", "{slot} 시간대 영업 여부 · 인력 · 대기(회전) 문제를 먼저 확인한다", "{slot} 대기 시간 · 이탈", 0.15, "낮음", "1주"),
        _a("{slot} 예약 · 단체 받기", "{slot} 시간대 예약 · 단체 · 포장 주문 창구를 연다", "{slot} 예약 건수", 0.15, "중간", "2주"),
    ],
    "요일:주말": [
        _a("주말 관광 동선 잡기", "주말 관광객이 지나는 길목(숙소 · 관광지 · 렌터카 반납)에 맞춰 안내와 지도 등록을 정비한다", "주말 신규 결제 건수", 0.25, "낮음", "2주"),
        _a("주말 한정 상품", "주말에만 내는 한정 상품으로 찾아올 이유를 만든다", "주말 매출", 0.20, "중간", "3주"),
        _a("주말 대기 관리", "주말 몰리는 시간에 대기 등록 · 포장 전용 창구로 놓치는 손님을 줄인다", "주말 이탈 수", 0.15, "낮음", "1주"),
    ],
    "요일:평일": [
        _a("평일 단골 혜택", "도민 단골에게 평일 적립 2배 · 평일 전용 쿠폰을 준다", "평일 재방문 수", 0.25, "낮음", "1주"),
        _a("평일 점심 · 직장인 구성", "가까운 직장 · 관공서 손님용 평일 점심 구성과 선결제(정기권)를 만든다", "평일 점심 건수", 0.20, "중간", "2주"),
        _a("평일 예약 · 모임", "평일 저녁 모임 · 소규모 예약을 받는다", "평일 예약 건수", 0.15, "낮음", "2주"),
    ],
    "고객:관광객": [
        _a("외국어 메뉴판 · 간편결제", "영어 · 중국어 · 일본어 메뉴판과 알리페이 · 위챗페이 등 간편결제를 붙인다", "외국인 결제 건수", 0.20, "낮음", "2주"),
        _a("숙소 · 렌터카 제휴", "주변 숙소 · 렌터카 업체와 할인권을 주고받는다", "제휴 쿠폰 사용 수", 0.25, "중간", "3주"),
        _a("관광 동선 홍보", "가까운 관광지 이름을 넣은 해시태그 · 지도 리뷰 · 사진 자리로 검색에 걸리게 한다 (마케팅 툴과 연결)", "검색 · 지도 유입", 0.20, "낮음", "2주"),
    ],
    "고객:도민": [
        _a("탐나는전 · 도민 할인", "탐나는전 가맹과 도민 할인으로 도민 결제를 늘린다", "도민 결제 비중", 0.25, "낮음", "1주"),
        _a("동네 단골 적립", "전화번호 적립으로 단골을 모으고 한 달에 한 번 소식을 보낸다", "적립 회원 수 · 재방문", 0.20, "낮음", "1주"),
        _a("동네 모임 · 단체 주문", "마을 · 학교 · 직장 단체 주문과 배달 창구를 연다", "단체 주문 건수", 0.15, "중간", "3주"),
    ],
    "상권침체": [
        _a("비용 구조 점검", "원재료 · 인건비 · 임차료 비중을 업종 평균과 견줘 줄일 곳을 찾는다", "매출 대비 비용 비율", 0.0, "낮음", "1주"),
        _a("잘 팔리는 메뉴에 집중", "판매 하위 메뉴를 줄이고 상위 메뉴에 재료와 홍보를 몰아 준다", "메뉴당 판매량", 0.0, "낮음", "2주"),
    ],
}
COUNTS = (2, 2, 1)   # 원인 1 · 2 · 3 순위에서 뽑는 과제 수


def _rule_key(cause_key: str) -> tuple[str, str]:
    head, _, tail = cause_key.partition(":")
    return ("시간대", tail) if head == "시간대" else (cause_key, "")


def plan(d: dict) -> dict:
    """B1 진단 결과(dict) → 과제 5선 · 기대효과"""
    tasks = []
    for cause, n in zip(d["causes"], COUNTS):
        key, slot = _rule_key(cause["key"])
        picked = RULES.get(key, [])[:n]
        scale = min(1.0, 0.6 / sum(a["recover"] for a in picked)) if picked else 1.0   # 한 원인에서 되찾는 몫은 60% 까지만
        for a in picked:
            tasks.append({**a, "title": a["title"].format(slot=slot), "how": a["how"].format(slot=slot),
                          "kpi": a["kpi"].format(slot=slot), "cause": cause["label"], "effect": cause["amount"] * a["recover"] * scale})
    if d["market_down"]:
        tasks = tasks[:4] + [{**RULES["상권침체"][0], "cause": "상권 전체 위축", "effect": 0.0}]
    spare = [a for c in d["causes"] for a in RULES.get(_rule_key(c["key"])[0], [])] + RULES["객수"] + RULES["객단가"]
    for a in spare:
        if len(tasks) >= 5:
            break
        slot = next((_rule_key(c["key"])[1] for c in d["causes"] if c["key"].startswith("시간대")), "한가한")
        title = a["title"].format(slot=slot)
        if all(t["title"] != title for t in tasks):
            tasks.append({**a, "title": title, "how": a["how"].format(slot=slot), "kpi": a["kpi"].format(slot=slot),
                          "cause": "기본 과제", "effect": 0.0})
    tasks = tasks[:5]
    base = d["gap"] if d["gap"] > 0 else max([c["amount"] for c in d["causes"]] + [0])
    total = min(sum(t["effect"] for t in tasks), base * 0.7) if base > 0 else 0.0     # 여러 원인이 겹치므로 합계는 차이의 70% 까지만
    raw = sum(t["effect"] for t in tasks) or 1
    for t in tasks:
        t["effect"] = t["effect"] / raw * total
        share = t["effect"] / base if base > 0 else 0
        t["effect_label"] = "큼" if share >= 0.15 else "중간" if share >= 0.06 else "작음" if t["effect"] > 0 else "방어"
    cs = _datasets.cost_structure()
    row = cs[cs["biz_cd"] == d["biz_cd"]]
    material = float(row["material_pct"].iloc[0]) if not row.empty else None
    return {"tasks": tasks, "base": base, "total": total, "material": material,
            "profit": total * (1 - material / 100) if material is not None else None,
            "cost_row": row.iloc[0].to_dict() if not row.empty else None, "cost_dummy": cs.attrs.get("is_dummy", False)}


@tool(
    name="b2_improvement_plan",
    title="개선 처방",
    description=(
        "매출 진단(b1)의 원인에 맞는 실행 과제 5선과, 차이를 되찾았을 때의 예상 매출 증가(기대효과)를 계산한다. "
        "'매출을 올리려면 무엇부터 해야 하나' 질문에 사용한다. 입력은 b1_sales_diagnosis 와 같고, 안에서 진단을 다시 계산하므로 "
        "b1 을 먼저 부르지 않아도 된다. 과제와 기대효과 수준을 돌려주니 우리 가게 사정에 맞는 문장으로 풀어 설명한다."
    ),
    params=b1.STORE_PARAMS,
    required=["biz", "monthly_sales"],
)
@_glance.tints("b2")   # 강조 색 (_glance.TINTS)
def run(biz: str = "", bjd: str = "", monthly_sales: float = 0, monthly_cnt: float = 0, time_shares: dict | None = None,
        weekend_share: float | None = None, tourist_share: float | None = None) -> ToolResult:
    try:
        d = b1.diagnose(biz, bjd, monthly_sales, monthly_cnt, time_shares, weekend_share, tourist_share)
    except _scope.ToolInputError as e:
        return b1._fail(e)
    if d["ours"] <= 0:
        return ToolResult(llm={"오류": "우리 가게 월평균 매출(만원)이 있어야 처방을 계산할 수 있음"},
                          ui=_ui.report("입력 확인", [_ui.notice("우리 가게 월평균 매출을 입력해 주세요.", "warn")]))
    p = plan(d)
    area = d["bjd"] or "제주 전체"
    dummy = d["dummy"] or p["cost_dummy"]
    blocks = [_ui.notice(" ".join(d["notes"]), "info")]
    if not d["causes"]:
        blocks.append(_ui.notice("결제 건수 · 시간대 · 주말 · 관광객 비중이 없어 원인을 나누지 못했습니다. 기본 과제를 보여 드립니다.", "warn"))
    blocks.append(_ui.stats([
        _ui.stat("상권 평균과의 차이", f'{max(d["gap"], 0) / 1e4:,.0f}', "만원/월", f'{d["unit"]} 점포당 평균 대비'),
        _ui.stat("과제 5선 기대 증가", f'{p["total"] / 1e4:,.0f}', "만원/월", "차이의 일부를 되찾는 가정", "good"),
        _ui.stat("이익 증가 추정", f'{p["profit"] / 1e4:,.0f}' if p["profit"] is not None else "-", "만원/월",
                 f'원재료비 {p["material"]:.0f}% 제외' if p["material"] is not None else "비용 구조 자료 없음"),
    ]))
    blocks.append(_ui.cards("실행 과제 5선", [
        {"tag": f"과제 {i}", "title": t["title"], "lines": [t["how"]],
         "meta": [["겨냥한 원인", t["cause"]], ["확인 지표", t["kpi"]], ["준비 기간", t["lead"]], ["비용 부담", t["cost"]],
                  ["기대 증가", _ui.man(t["effect"]) + "/월" if t["effect"] > 0 else "방어 과제"]],
         "tone": "good" if i == 1 else ""} for i, t in enumerate(p["tasks"], start=1)]))
    if p["base"] > 0:
        blocks.append(_ui.bars("차이를 되찾았을 때 월매출", [
            {"label": "지금", "value": d["ours"], "display": _ui.man(d["ours"]), "tone": "muted"},
            *[{"label": f"차이의 {int(r * 100)}% 회복", "value": d["ours"] + p["base"] * r, "display": _ui.man(d["ours"] + p["base"] * r)}
              for r in (0.3, 0.5, 1.0)],
        ], note="차이 = 상권 점포당 평균 − 우리 가게 매출"))
    if p["cost_row"]:
        c = p["cost_row"]
        blocks.append(table(["원재료", "인건비", "임차료", "기타", "영업이익"],
                            [[f'{c[k]:.0f}%' for k in ("material_pct", "labor_pct", "rent_pct", "other_pct", "margin_pct")]],
                            title=f'{c["biz_nm"]} 평균 비용 구조', note="우리 가게 비율이 이보다 높은 항목부터 점검하세요."))

    return ToolResult(
        llm={"지역": area, "업종": "·".join(d["biz_names"]), "기간": d["period"],
             "진단_요약": {"매출_수준": "상권 평균보다 낮음" if d["gap"] > 0 else "상권 평균 이상",
                        "원인": [c["label"] for c in d["causes"]], "상권_위축": d["market_down"]},
             "실행_과제": [{"순서": i, "과제": t["title"], "방법": t["how"], "겨냥한_원인": t["cause"], "확인_지표": t["kpi"],
                         "준비_기간": t["lead"], "비용_부담": t["cost"], "기대효과": t["effect_label"]}
                        for i, t in enumerate(p["tasks"], start=1)],
             "기대효과_합계": "상권 평균과의 차이 중 일부 회복" if p["total"] > 0 else "매출 방어 중심",
             "안내": "금액은 화면 카드에 표시됨. 과제를 가게 사정에 맞는 문장으로 풀어 설명할 것"},
        ui=_ui.report(f"{area} · {biz} 개선 처방", blocks, summary=f'{d["period"]} · 진단 기준 {d["unit"]}'),
        evidence=d["evidence"] + ([{"dataset": "프랜차이즈 업종 통계(비용 구조)" + (" [DUMMY]" if p["cost_dummy"] else ""),
                                    "filter": f'업종={p["cost_row"]["biz_nm"]}'}] if p["cost_row"] else []),
        caveats=(["가상(더미) 데이터 기준 결과입니다."] if dummy else []) + d["caveats"]
        + ["기대 증가는 원인별 회복률을 가정한 추정이며 실제 결과를 보장하지 않습니다."],
        dummy=dummy,
    )
