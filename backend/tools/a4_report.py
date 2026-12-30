"""a4_report — 진단 · 처방 · 입지 · 상품 · 시즌 분석을 한 번에 돌려 「우리 가게 처방전」 리포트(인쇄용 HTML → PDF)로 묶는다.

A4 리포트.
각 분석은 해당 툴을 그대로 불러 계산한다 (같은 숫자). 리포트에는 화면용 결과(ui)만 담고, 10 미만 값은 툴이 이미 가렸다.
결과 파일: workspace/public/reports/<이름>.html → 화면에서 /api/files/… 로 열어 「인쇄 · PDF 저장」.
"""
import time
import uuid
from pathlib import Path

from tools import _glance
from tools._base import ToolResult, table, tool
from tools import _report_html, _ui

try:
    from agent.settings import WORKSPACE_DIR
except Exception:  # noqa: BLE001 (단독 실행)
    WORKSPACE_DIR = Path(__file__).resolve().parents[1] / "workspace"

OUT_DIR = Path(WORKSPACE_DIR) / "public" / "reports"
KEEP = 30                     # 남겨 둘 리포트 수
PARTS = [  # (툴 이름, 리포트 제목, 영역)
    ("b1_sales_diagnosis", "매출 진단", "점포관리"),
    ("b2_improvement_plan", "개선 처방", "점포관리"),
    ("b3_location_score", "입지 평가", "점포관리"),
    ("c1_trend_items", "뜨는 품목", "상품개발"),
    ("c3_product_concepts", "신메뉴 · 상품 방향", "상품개발"),
    ("d1_season_calendar", "시즌 캘린더", "마케팅"),
]


@tool(
    name="a4_report",
    title="리포트 (우리 가게 처방전)",
    description=(
        "매출 진단 · 개선 처방 · 입지 평가 · 뜨는 품목 · 신메뉴 방향 · 시즌 캘린더를 한 번에 계산해 「우리 가게 처방전」 리포트 파일로 묶는다. "
        "'전체 결과를 리포트로 만들어 줘', '처방전 PDF 로 내려받고 싶어', '반출 신청용 자료 만들어 줘' 같은 요청에 사용한다. "
        "화면에서 리포트를 열어 인쇄 › PDF 로 저장한다. export 를 켜면 가게 이름을 빼고 근거 데이터 목록을 앞에 둔 반출 신청용으로 만든다."
    ),
    params={
        "biz": {"type": "string", "description": "업종 (예: 카페)"},
        "bjd": {"type": "string", "description": "법정동 (예: 애월읍). 비우면 제주 전체"},
        "monthly_sales": {"type": "number", "description": "월평균 매출 (만원). 없으면 매출 진단 · 처방은 빠진다"},
        "monthly_cnt": {"type": "number", "description": "월 결제 건수 (선택)"},
        "store_name": {"type": "string", "description": "가게 이름 (선택)"},
        "strengths": {"type": "string", "description": "강점 (선택)"},
        "menus": {"type": "string", "description": "지금 파는 메뉴, 쉼표 구분 (선택)"},
        "scope": {"type": "string", "enum": ["전체", "점포관리", "상품개발", "마케팅"], "description": "담을 범위 (기본 전체)"},
        "export": {"type": "boolean", "description": "반출 신청용으로 만들지 (기본 false)"},
    },
    required=["biz"],
)
@_glance.tints("a4")   # 강조 색 (_glance.TINTS)
def run(biz: str, bjd: str = "", monthly_sales: float = 0, monthly_cnt: float = 0, store_name: str = "", strengths: str = "",
        menus: str = "", scope: str = "전체", export: bool = False) -> ToolResult:
    import tools as registry                                   # 여기서 불러야 툴 등록이 끝난 뒤다
    reg = registry.load()
    args = {"biz": biz, "bjd": bjd, "monthly_sales": monthly_sales, "monthly_cnt": monthly_cnt, "strengths": strengths, "menus": menus, "my_biz": biz}
    sections, evidence, done, skipped, dummy = [], [], [], [], False
    for name, title, area in PARTS:
        if scope != "전체" and scope != area:
            continue
        tool_ = reg.get(name)
        if tool_ is None or (name in ("b1_sales_diagnosis", "b2_improvement_plan") and not monthly_sales):
            skipped.append(f"{title} (월평균 매출 없음)" if tool_ else f"{title} (툴 없음)")
            continue
        try:
            res = tool_.call(dict(args))
        except Exception as err:  # noqa: BLE001 (한 분석이 깨져도 나머지로 리포트를 만든다)
            skipped.append(f"{title} ({type(err).__name__})")
            continue
        ui = res.ui or {}
        sections.append((f"{len(sections) + 1}. {title}", ui.get("summary", ""), _report_html.block(ui)))
        evidence += [[title, str(ev.get("dataset", "")).replace(" [DUMMY]", " (가상)"), ev.get("period", "-"), ev.get("filter", "-")] for ev in res.evidence]
        dummy = dummy or res.dummy
        done.append(title)
    if not sections:
        msg = "리포트에 담을 분석이 없습니다. 업종과 월평균 매출을 확인하세요."
        return ToolResult(llm={"오류": msg, "빠진_분석": skipped}, ui=_ui.report("리포트", [_ui.notice(msg, "warn")]))
    shop = "" if export else (store_name or "").strip()
    title = "제주빅데이터센터 반출 신청용 분석 결과" if export else f"{shop or '우리 가게'} 처방전"
    sub = f"{biz} · {bjd or '제주 전체'} · {time.strftime('%Y-%m-%d')} 작성" + (" · 가공 결과만 포함 · 10 미만 값 가림" if export else "")
    footer = ("가상(더미) 데이터가 섞인 결과입니다. " if dummy else "") + "모든 수치는 분석 툴이 계산했고, 표본이 부족한 곳은 분석 단위를 넓혔습니다. 카드 · POS 표본 기준이라 실제 매출과 다를 수 있습니다."
    name = f"{'export' if export else 'report'}_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.html"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / name).write_text(_report_html.page(title, sub, sections, evidence, footer), encoding="utf-8")
    (OUT_DIR / name).chmod(0o664)                               # 팀 계정에서도 정리할 수 있게
    for old in sorted(OUT_DIR.glob("*.html"), key=lambda f: f.stat().st_mtime)[:-KEEP]:   # 오래된 리포트는 지운다
        old.unlink(missing_ok=True)
    href = f"/api/files/reports/{name}"
    return ToolResult(
        llm={"리포트": title, "담은_분석": done, "빠진_분석": skipped, "파일": href, "종류": "반출 신청용" if export else "우리 가게 처방전",
             "안내": "화면의 「리포트 열기」에서 열고 인쇄 › PDF 로 저장한다."},
        ui=_ui.report(title, [
            _ui.stats([_ui.stat("담은 분석", len(done), "개", " · ".join(done)), _ui.stat("근거 데이터", len(evidence), "건"),
                       _ui.stat("종류", "반출 신청용" if export else "처방전", "", "가게 이름 제외" if export else shop or biz)]),
            _ui.notice("빠진 분석: " + ", ".join(skipped), "warn") if skipped else None,
            {"kind": "link", "title": "리포트 파일", "href": href, "label": "리포트 열기 (인쇄 · PDF 저장)", "note": "새 창에서 열립니다. 오른쪽 위 버튼으로 PDF 로 저장하세요."},
            table(["분석", "데이터", "기간", "조건"], evidence, title="근거 데이터"),
        ], summary=sub),
        evidence=[{"dataset": "각 분석 툴의 결과", "filter": " · ".join(done)}],
        caveats=["PDF 파일을 직접 만들지 않고 인쇄용 화면을 만듭니다 (브라우저 인쇄 › PDF 저장).", "반출은 센터 시스템에서 신청 · 승인을 받아야 합니다."],
        dummy=dummy,
    )
