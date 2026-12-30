"""a2_center_data_guide — 분석에 필요한 센터 CSV(데이터명 · 기간 · 파일 이름 · 컬럼)를 안내하고, 지금 들어 있는 파일을 점검한다.

A2 데이터 준비. 데이터: 제주빅데이터센터 데이터 명세서(공개 자료, data/meta/center_spec.json).
센터 수치를 읽지 않는다 (파일 이름과 명세서만 본다) → LLM 에게 그대로 전달해도 안전.
"""
from tools import _glance
from tools._base import ToolResult, table, tool
from tools import _center, _datasets, _ui

# 파일 이름 앞머리(= _datasets 가 찾는 키) → (명세서 ID, 쓰는 툴 이름, 쓰임)
TOOL_ALIAS = {"b1_sales_diagnosis": "매출 진단", "b2_improvement_plan": "개선 처방", "b3_location_score": "입지 평가",
              "c1_trend_items": "뜨는 품목", "c2_industry_ranking": "업종 인기 순위", "c3_product_concepts": "신메뉴 아이디어"}
NEEDS = {
    "card_usage_emd_v02": ("1-08", ["매출 진단", "개선 처방", "입지 평가", "업종 인기 순위", "신메뉴 아이디어"], "법정동 × 업종 매출 · 고객 구분"),
    "card_usage_week_v02": ("1-12", ["매출 진단", "개선 처방"], "요일별 매출 → 약한 요일"),
    "card_usage_time_v02": ("1-14", ["매출 진단", "개선 처방"], "시간대별 매출 → 약한 시간"),
    "card_usage_grid500": ("1-10", ["입지 평가"], "가게 주변 500m 상권 매출"),
    "store_count": ("1-17", ["매출 진단", "개선 처방", "입지 평가", "업종 인기 순위"], "점포당 평균 매출 · 경쟁 강도"),
    "pos_usage_emd": ("1-19", ["매출 진단", "개선 처방", "업종 인기 순위"], "외식업 매출 · 표본 수"),
    "pos_menu_emd": ("1-24", ["뜨는 품목", "신메뉴 아이디어"], "동네 메뉴별 매출 · 판매단가"),
    "pos_menu_sub": ("1-29", ["뜨는 품목", "신메뉴 아이디어"], "메뉴(세분류)별 매출 흐름"),
    "online_card_jeju_biz": ("1-31", ["뜨는 품목", "신메뉴 아이디어"], "제주 기업 온라인 판매 품목"),
    "float_pop_emd_v02": ("4-11", ["입지 평가"], "거주 · 근무 · 방문 인구"),
    "bus_usage": ("3-04", ["입지 평가"], "정류소 승하차 → 대중교통 접근성"),
}
MONTHS = "최근 24개월 (전년 대비 계산용, 최소 12개월)"


def _spec(spec_id: str) -> dict:
    return next((s for s in _datasets.center_spec() if s.get("id") == spec_id), {})


def _files(key: str) -> list[str]:
    return [p.name for p in _center.files(key)]


def _period(key: str) -> tuple[str, int]:
    """들어 있는 기간 글자 · 달 수 (날짜 열만 읽음)"""
    ms = _center.months(_center.files(key))
    return (f"{ms[0]}~{ms[-1]}" if len(ms) > 1 else ms[0]) if ms else "-", len(ms)


@tool(
    name="a2_center_data_guide",
    title="데이터 준비 안내",
    description=(
        "분석에 필요한 제주빅데이터센터 CSV 를 안내한다: 데이터명 · 명세서 번호 · 받을 기간 · 컬럼. "
        "센터 PC 에서 앱이 자동으로 찾은 파일과 빠진 자료도 점검한다. "
        "'어떤 데이터를 받아야 하나', '센터에서 무엇을 내려받나', '데이터가 없다' 같은 질문이나 매출 진단 · 입지 평가 같은 특정 분석에 필요한 자료를 물을 때 사용한다."
    ),
    params={
        "tool": {"type": "string", "enum": ["매출 진단", "개선 처방", "입지 평가", "뜨는 품목", "업종 인기 순위", "신메뉴 아이디어"], "description": "특정 분석에 필요한 자료만 볼 때. 비우면 전체"},
        "columns": {"type": "boolean", "description": "컬럼 목록까지 볼지 (기본 false)"},
    },
    required=[],
)
@_glance.tints("a2")   # 강조 색 (_glance.TINTS)
def run(tool: str = "", columns: bool = False) -> ToolResult:  # noqa: A002 (입력 이름이 tool)
    want = TOOL_ALIAS.get((tool or "").strip(), (tool or "").strip())
    rows, llm_items, col_blocks, have, warn = [], [], [], 0, []
    for key, (spec_id, used_by, purpose) in NEEDS.items():
        if want and want not in used_by:
            continue
        spec = _spec(spec_id)
        files = _files(key)
        have += bool(files)
        name = spec.get("name", key)
        period, n_m = _period(key) if files else ("-", 0)
        short = files and n_m < 12
        rows.append([spec_id, name, MONTHS, " · ".join(used_by), purpose,
                     (f"있음 {len(files)}개 · {period} ({n_m}개월)" + (" · 12개월 미만" if short else "")) if files else "없음"])
        if short:
            warn.append(f"{name}: {n_m}개월뿐이라 전년 대비 · 계절성은 계산되지 않을 수 있습니다.")
        llm_items.append({"데이터": name, "명세서_번호": spec_id, "쓰는_툴": used_by,
                          "쓰임": purpose, "반출": spec.get("export", "-"), "상태": "있음" if files else "없음",
                          "들어_있는_기간": period if files else "-"})
        if columns and spec.get("columns"):
            col_blocks.append(table(["컬럼", "이름", "형식", "예시"],
                                    [[c.get("en"), c.get("ko"), c.get("type"), c.get("example")] for c in spec["columns"]],
                                    title=f"{spec_id} {name} 컬럼"))
    if not rows:
        msg = f"'{tool}' 에 해당하는 분석이 없습니다. {' · '.join(TOOL_ALIAS.values())} 중에서 고르세요."
        return ToolResult(llm={"오류": msg}, ui=_ui.report("입력 확인", [_ui.notice(msg, "warn")]))
    total = len(rows)
    blocks = [
        _ui.stats([
            _ui.stat("필요한 센터 데이터", total, "종", f"{want} 기준" if want else "점포관리 · 상품개발 전체"),
            _ui.stat("찾은 데이터", have, "종", "센터 PC 에서 자동 인식", "good" if have == total else "warn" if have else ""),
            _ui.stat("빠진 데이터", total - have, "종", "없으면 허브 공개 자료로 대신 분석"),
        ]),
        _ui.notice("센터 PC 의 바탕화면 · 다운로드 · 문서 폴더에 있는 Results_*.csv 와 바탕화면 '요청파일' 폴더의 CSV 를 "
                   "컬럼으로 알아보고 자동으로 씁니다. 파일 이름을 바꾸거나 옮길 필요가 없습니다. "
                   "원본은 센터 밖으로 옮길 수 없고 퇴실할 때 지웁니다."),
        *[_ui.notice(w, "warn") for w in warn],
        table(["번호", "데이터", "받을 기간", "쓰는 툴", "쓰임", "상태"], rows, title="분석에 쓰는 센터 CSV"),
        *col_blocks,
    ]
    return ToolResult(
        llm={"대상": want or "전체", "필요_데이터": llm_items, "받을_기간": MONTHS,
             "찾는_곳": "센터 PC 의 바탕화면 · 다운로드 · 문서 · 바탕화면 요청파일 폴더 (자동 인식)", "빠진_데이터_수": total - have,
             "안내": "빠진 자료는 제주데이터허브 공개 데이터로 대신 분석하며 그때는 정확도가 낮다고 표시된다."},
        ui=_ui.report("데이터 준비 안내", blocks, summary=f"필요 {total}종 · 있음 {have}종 · 없음 {total - have}종"),
        evidence=[{"dataset": "제주빅데이터센터 데이터 명세서 v13 (공개 자료)", "filter": f"대상 툴={want or '전체'}"}],
        caveats=["컬럼 이름으로 종류만 알아봅니다. 기간이 맞는지는 각 분석을 할 때 확인돼요."],
    )
