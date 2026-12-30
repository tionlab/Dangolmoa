"""e2_loyalty_event — e1 상권 유형에 맞춘 재방문 이벤트 1~3개와 약한 요일 할인·증정 제안

데이터: e1_local_index 결과(상권 유형·로컬 지수) + 허브 1048 업종별성별카드이용정보(도민 방문 빈도) + 허브 504 요일별카드이용건수비교(약한 요일)
1048·504 는 제주 전체 단위(지역 컬럼 없음), 504 는 업종 구분도 없음 → 약한 요일은 업종·지역과 관계없이 같다.
LLM 에게는 상권 유형·이벤트 문장·약한 요일 라벨만, 방문 빈도·이용 건수는 화면 표에만.
"""
import importlib
import importlib.util
import sys
from pathlib import Path

import pandas as pd

from tools._base import ToolResult, table, tool
from tools import _datasets, _guard, _ui

# 데이터 위치 — 팀 위치(backend/data/<sub>/)를 먼저 찾고, 없으면 개인 폴더. 위치가 바뀌면 이 두 줄만 수정
TEAM_DATA_DIR = _datasets.DATA_DIR
MY_DATA_DIR = Path.home() / "choi_work" / "data"
PERSONAL_CAVEAT = "개발용 개인 데이터 사용"


def _data_path(name: str, sub: str = "public") -> tuple[Path, bool]:
    """(경로, 개인 폴더 여부): TEAM_DATA_DIR/sub/name → MY_DATA_DIR/name 순서로 찾는다. 둘 다 없으면 FileNotFoundError"""
    for p, personal in [(TEAM_DATA_DIR / sub / name, False), (MY_DATA_DIR / name, True)]:
        if p.exists():
            return p, personal
    raise FileNotFoundError(f"{name} 없음 (팀 {sub}/ · 개인 폴더 모두 없음)")   # 개인 경로는 메시지에 넣지 않음


def _import_sibling(name: str):
    """e2 와 같은 폴더의 <name>.py 를 불러온다.
    팀 서버(e2 가 tools 패키지 안)면 tools.<name>, 개인 폴더 테스트면 파일 경로로 — 팀 폴더에 옛 e1·e3 가 있어도 섞이지 않는다.
    불러오는 중 난 오류(다른 패키지 없음 등)는 그대로 올린다."""
    if __name__.startswith("tools."):
        return importlib.import_module(f"tools.{name}")
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


e1 = _import_sibling("e1_local_index")
e3 = _import_sibling("e3_seasonal_produce")
INDUSTRIES = e1.INDUSTRIES

# 1048 업종(biz_nm) → 5분류. biz_map_draft.csv 에서 '확인 필요' 7개·운수업(제외) 4개를 뺀 32개
BIZ_MAP = {
    "한식 음식점업": "음식점업", "중식 음식점업": "음식점업", "일식 음식점업": "음식점업", "서양식 음식점업": "음식점업",
    "기타 외국식 음식점업": "음식점업", "피자 햄버거 샌드위치 및 유사 음식점업": "음식점업",
    "비알콜 음료점업": "음식점업", "기타 주점업": "음식점업",
    "슈퍼마켓": "소매업", "체인화 편의점": "소매업", "기타 대형 종합 소매업": "소매업", "그외 기타 종합 소매업": "소매업",
    "기타음식료품위주종합소매업": "소매업", "기타음?식료품위주종합소매업": "소매업",   # 1048 원본 표기 깨짐 → 합침
    "빵 및 과자류 소매업": "소매업", "과실 및 채소 소매업": "소매업", "수산물 소매업": "소매업", "육류 소매업": "소매업",
    "건강보조식품 소매업": "소매업", "화장품 및 방향제 소매업": "소매업", "관광 민예품 및 선물용품 소매업": "소매업",
    "면세점": "소매업",
    "호텔업": "숙박업", "여관업": "숙박업", "휴양콘도 운영업": "숙박업",
    "골프장 운영업": "예술스포츠여가업", "그외 기타 스포츠시설 운영업": "예술스포츠여가업",
    "기타 수상오락 서비스업": "예술스포츠여가업", "그외 기타 분류안된 오락관련 서비스업": "예술스포츠여가업",
    "기타 갬블링 및 베팅업": "예술스포츠여가업",
    "마사지업": "기타서비스업", "욕탕업": "기타서비스업",
}
REWARD = {                                   # 스탬프 혜택 예시 (초기값, 업종별) — 단골·공동 스탬프 모두
    "음식점업": "지정 메뉴 1개 서비스", "소매업": "사은품 증정", "숙박업": "늦은 체크아웃 또는 조식 1회",
    "예술스포츠여가업": "1회 무료 이용", "기타서비스업": "다음 이용 할인",
}
DISCOUNT_PCT = 20
MONTHS = 12
FILE_CARD = "업종별성별카드이용정보.csv"          # 허브 1048
FILE_DOW = "요일별카드이용건수비교.csv"            # 허브 504
DS_1048 = "업종별성별카드이용정보 (허브 1048)"
DS_504 = "요일별카드이용건수비교 (허브 504)"
MAX_CAVEATS = 5
# 도민 상권 진단(e1) 주의 문구와 겹치는 것을 합친 기본 3줄 — 기간은 run() 에서 채운다. 내부 이름(e1·e3) 대신 화면 이름을 쓴다
CAVEATS = [
    "카드 결제만 집계해 현금 등은 빠져 있고, 동네·업종 평균이라 우리 가게 손님 구성과 다를 수 있습니다.",
    "손님이 적은 요일은 우리 동네가 아닌 제주 전체 기준이고, 요일 자료는 업종 구분이 없어 모든 업종에 같은 요일이 나옵니다. "
    "도민 상권 진단은 {p1} 한 달, 카드 이용 자료는 {period} 기준이라 기간이 다릅니다.",
    "규칙에 따른 제안이라 효과를 보장하지 않습니다. 상권 유형 기준값({hi}/{lo})과 업종 대응표(분류가 애매한 7개 업종 제외)는 초안이고, "
    "증정 품목은 제철 농산물 추천의 이번 달 1위입니다.",
]


def _read_hub(name: str, sub: str) -> tuple[pd.DataFrame, bool]:
    path, personal = _data_path(name, sub)
    df = pd.read_csv(path, encoding="utf-8-sig", dtype={"base_year_month": str})
    return df, personal


def _recent(df: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """파일의 마지막 월부터 MONTHS 개월"""
    yms = sorted(df["base_year_month"].unique())[-MONTHS:]
    period = f"{yms[0][:4]}-{yms[0][4:]}~{yms[-1][:4]}-{yms[-1][4:]}"
    return df[df["base_year_month"].isin(yms)], period


STAMPS = {"도민 상권": ["단골"], "관광객 상권": ["공동"], "혼합": ["단골", "공동"]}   # 상권 유형별 스탬프 이벤트 순서
STAY = "숙박업"                                                               # 예외: 상권 유형과 관계없이 공동 스탬프만 (기획서 e2 규칙 표)


def _stamps(local_type: str, ind: str) -> list[str]:
    """스탬프 이벤트 순서 — llm(_events)·표1(_stamp_card)·표2(_event_rows)가 모두 이것을 쓴다"""
    return ["공동"] if ind == STAY else STAMPS.get(local_type, [])


def _event_rows(local_type: str, ind: str, weak_day: str, produce: str) -> list[list[str]]:
    """표2 추천 이벤트 (순서, 이벤트, 방법, 추천 이유) — _events() 와 같은 규칙·같은 순서, 문장만 쉽게"""
    stamp = {
        "단골": ["단골 스탬프 (10회)", f"오실 때마다 도장 1개, 10개 모이면 {REWARD[ind]}",
                 "현지인 손님이 많은 동네라 자주 오는 단골을 챙기는 게 효과적이에요." if local_type == "도민 상권"
                 else "현지인 손님도 꽤 있어 단골을 챙기면 다시 찾아와요."],
        "공동": ["동네 공동 스탬프 (5회)", f"근처 가게와 함께 도장을 모으고, 5개 모이면 {REWARD[ind]}",
                 "숙박 손님은 같은 숙소에 자주 오지 않아 근처 식당·카페와 함께 적립하는 게 좋아요." if ind == STAY
                 else "관광객은 같은 가게에 다시 오기 어려워서 근처 가게와 함께 적립하면 동네 안에서 다시 찾게 돼요."],
    }
    common = [f"{weak_day} 할인 또는 증정", f"{weak_day}에 {DISCOUNT_PCT}% 할인하거나 {produce} 증정",
              f"{weak_day}이 제주에서 카드 이용이 가장 적은 요일이라 이날 손님을 끌어와요."]
    rows = [stamp[k] for k in _stamps(local_type, ind)] + [common]
    return [["🟢 1" if i == 1 else str(i), *row] for i, row in enumerate(rows, 1)]   # 1순위 강조 (색 대신 🟢)


def _stamp_card(local_type: str, emd: str, ind: str) -> list[list[str]] | None:
    """표1 스탬프 카드 미리보기 = 표2 1순위 스탬프 이벤트 (단골 → 우리 가게 단골 스탬프, 공동 → {읍면동} 동네 공동 스탬프).
    1순위가 스탬프가 아니면(상권 유형 판단 불가, 숙박업 제외) None"""
    first = (_stamps(local_type, ind) or [None])[0]
    if first == "단골":
        return [["카드 이름", "우리 가게 단골 스탬프"], ["도장", "○" * 10], ["혜택", REWARD[ind]],
                ["적립 방법", "오실 때마다 도장 1개, 10개 모이면 혜택"]]
    if first == "공동":
        return [["카드 이름", f"{emd} 동네 공동 스탬프"], ["도장", "○" * 5], ["혜택", REWARD[ind]],
                ["적립 방법", "우리 가게와 근처 참여 가게 어디서든 방문하면 도장 1개"]]
    return None


def _events(local_type: str, ind: str, weak_day: str, produce: str) -> list[str]:
    common = f"{weak_day} {DISCOUNT_PCT}% 할인 또는 {weak_day} 방문 손님에게 {produce} 증정"
    local = f"도민 스탬프 10회 적립 시 {REWARD[ind]}"
    tour = "관광객 스탬프 5회 적립 + 인근 가게 공동 적립"
    by_kind = {"단골": local, "공동": tour}
    return [by_kind[k] for k in _stamps(local_type, ind)] + [common]


@tool(
    name="e2_loyalty_event",
    title="재방문 이벤트 추천",
    description=(
        "단골·재방문 손님을 늘리는 이벤트를 추천한다. "
        "상권 유형에 맞는 스탬프 적립·할인 이벤트 1~3개와, 손님이 가장 없는 요일의 할인 또는 "
        "이번 달 제철 농산물 증정을 함께 제안한다. "
        "'손님 다시 오게 하려면 뭘 해야 해?', '어떤 이벤트를 하면 좋아?', '쿠폰 이벤트 뭐 하지?', "
        "'손님 없는 요일엔 뭘 해?' 같은 질문에 사용한다. "
        "방문 빈도·요일별 이용 건수 숫자는 화면 표에만 표시된다. "
        "매출 수준 진단과 개선 과제 전체는 b2_improvement_plan 을 쓴다."
    ),
    params={
        "emd": {"type": "string", "description": "읍면동 이름 (제주 43개 행정동, 예: 애월읍, 이도2동)"},
        "industry": {"type": "string", "enum": INDUSTRIES,
                     "description": "업종 5분류. 식당·카페·주점→음식점업, 마트·편의점→소매업, 호텔·펜션→숙박업"},
    },
    required=["emd", "industry"],
)
def run(emd: str = "", industry: str = "음식점업") -> ToolResult:
    r1 = e1.run(emd=emd, industry=industry)
    if "오류" in r1.llm:                                                  # 읍면동·업종 입력 오류는 e1 응답 그대로
        return r1
    local_type, ind = r1.llm["상권_유형"], r1.llm["업종"]

    # 1048: 도민 방문 빈도 (최근 12개월, 제주 전체) · 504: 약한 요일 — 파일이 없으면 오류 대신 안내
    try:
        card, p1048 = _read_hub(FILE_CARD, "hub/raw")
        dow, p504 = _read_hub(FILE_DOW, "hub/raw")
    except FileNotFoundError as e:
        what = "업종별 카드 이용(허브 1048)" if FILE_CARD in str(e) else "요일별 카드 이용(허브 504)"
        return ToolResult(llm={"오류": f"{what} 자료가 없음", "안내": f"{what} 파일이 없어 재방문 이벤트를 계산할 수 없습니다."},
                          ui=None, dummy=r1.dummy)

    card, period = _recent(card)
    sub = card[(card["user_type"] == "제주도민") & (card["biz_nm"].map(BIZ_MAP) == ind)]
    users = sub["user_count"].sum()
    freq = sub["use_count"].sum() / users if users else float("nan")

    # 504: 약한 요일 (최근 12개월, 공휴일 제외)
    dow, period504 = _recent(dow)
    by_day = dow.groupby("day_of_week")["use_count"].sum()
    weekdays = by_day.drop("공휴일", errors="ignore").sort_values()
    weak_day = weekdays.index[0]

    # e3: 이번 달 추천 1위 품목 (추천이 비었거나 1361·855 자료가 모두 없으면 "제철 농산물")
    try:
        r3 = e3.ranking()
    except FileNotFoundError:
        r3 = None
    produce = r3["순위"][0] if r3 and r3["순위"] else "제철 농산물"

    events = _events(local_type, ind, weak_day, produce)
    evidence = r1.evidence + [
        {"dataset": DS_1048, "period": period, "filter": f"user_type=제주도민, industry5={ind}, 제주 전체", "rows": int(len(sub))},
        {"dataset": DS_504, "period": period504, "filter": "공휴일 제외, 제주 전체", "rows": int((dow["day_of_week"] != "공휴일").sum())},
    ] + (r3["evidence"] if r3 else [])
    p1 = r1.evidence[0]["period"] if r1.evidence else "-"
    caveats = [c.format(p1=p1, period=period, hi=e1.LOCAL_HIGH, lo=e1.LOCAL_LOW) for c in CAVEATS]
    small = [c for c in r1.caveats if "표본 부족" in c]                       # 도민 상권 진단에서 뺀 동네 수 → 기본 3번째 줄에 붙인다
    if small:
        caveats[-1] += " " + small[0]
    extra = (["가상(더미) 데이터 기준 결과입니다."] if r1.dummy else [])
    if r3 is None:
        extra.append("농산물 거래·출하량 자료(허브 1361·855)가 없어 증정 품목을 정하지 못했습니다.")
    if p1048 or p504 or (r3 and r3["is_personal"]):
        extra.append(PERSONAL_CAVEAT)
    if not _stamps(local_type, ind):
        extra.append("상권 유형을 판단할 수 없어 공통 이벤트만 제시합니다.")
    caveats += extra
    if len(caveats) > MAX_CAVEATS:                                          # 넘치면 마지막 줄들을 한 줄로 합쳐 5개 이내
        caveats = caveats[:MAX_CAVEATS - 1] + [" ".join(caveats[MAX_CAVEATS - 1:])]

    emd_name = r1.llm["읍면동"]
    gift = ((f"{r3['추천'][0]} · {r3['월']}월 추천 1위" if r3["추천"] else f"{produce} ({r3['월']}월 제철 품목 없음)")
            if r3 else f"{produce} (농산물 자료 없음)")
    card_rows = _stamp_card(local_type, emd_name, ind)

    blocks = [
        table(["항목", "내용"], card_rows, title="스탬프 카드 미리보기", note="1순위 스탬프 이벤트를 카드로 그려 본 모습") if card_rows else None,
        table(["순서", "이벤트", "방법", "추천 이유"], _event_rows(local_type, ind, weak_day, produce), title="추천 이벤트"),
        table(["항목", "내용"], [
            ["상권 유형", e1.ui_type(local_type)],
            ["손님이 가장 적은 요일", f"{weak_day}이 가장 한산해요 (제주 전체 기준)"],
            ["이번 달 제철 농산물", gift],
        ], title="판단 근거"),
    ]
    return ToolResult(
        llm={"읍면동": r1.llm["읍면동"], "업종": ind, "상권_유형": local_type, "추천_이벤트": events, "약한_요일": weak_day},
        ui=_ui.report(f"{emd_name} {ind}에 맞는 재방문 이벤트 {len(events)}가지", blocks),
        evidence=evidence, caveats=caveats, dummy=r1.dummy,
    )
