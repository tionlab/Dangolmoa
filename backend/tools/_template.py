"""새 툴 템플릿 — 새 툴을 만들 때 이 파일을 backend/tools/<툴이름>.py 로 복사해서 쓰세요.

복사본에서 할 일
  1) TOOL_NAME / 제목 / 설명 / 입력(params) 채우기
  2) run() 안에 계산 코드 작성
  3) ToolResult 의 llm(라벨 요약) / ui(화면용 상세) 채우기
  4) 단독 실행:  .venv/bin/python -m tools TOOL_NAME '{"bjd": "노형동"}'
"""
from tools._base import ToolResult, table, tool
from tools import _datasets, _guard


@tool(
    name="TOOL_NAME",                    # 파일명과 같게 (영역 접두어 + 번호 + 영문, 예: b1_sales_diagnosis)
    title="툴 한글 이름",                  # 화면 툴 카드에 보이는 이름
    description=(
        "LLM 이 읽는 설명입니다. 언제 이 툴을 써야 하는지(어떤 질문에), "
        "무엇을 돌려주는지를 2~3문장으로 분명하게 적으세요."
    ),
    params={                             # 입력값 (JSON Schema). LLM 이 이 설명을 보고 값을 채웁니다.
        "bjd": {"type": "string", "description": "법정동 이름 (예: 노형동). 비우면 제주 전체"},
        # "months": {"type": "integer", "description": "최근 몇 개월 (기본 12)"},
        # "customer": {"type": "string", "enum": ["전체", "관광객", "도민"], "description": "고객 구분"},
    },
    required=[],                         # 꼭 받아야 하는 입력 이름
)
def run(bjd: str = "") -> ToolResult:
    df = _datasets.card_usage_emd()      # 센터 CSV 가 있으면 그것, 없으면 더미 (컬럼은 센터 명세서와 동일)
    if bjd:
        df = df[df["bjd"].str.contains(bjd.strip())]

    # ── 계산 ──────────────────────────────────────────────
    total = df["use_amt"].sum()

    # ── 결과 ──────────────────────────────────────────────
    return ToolResult(
        # LLM 에게: 센터 원본 수치 금지 → 순위·수준 라벨만
        llm={"지역": bjd or "제주 전체", "매출_수준": _guard.level(total, 1e9, 5e9)},
        # 화면에만: 상세 수치 (10 미만 값은 _guard.mask_small 로 가리기)
        ui=table(["지역", "매출(백만원)"], [[bjd or "제주 전체", f"{total / 1e6:,.1f}"]], title="예시 결과"),
        evidence=[{"dataset": "카드 이용 현황(읍면동)_v02", "filter": bjd or "제주 전체"}],
        caveats=["예시 템플릿입니다."],
        dummy=df.attrs.get("is_dummy", True),
    )
