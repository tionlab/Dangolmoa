"""e1_local_index — 읍면동·업종 소비 중 도민 비중을 제주 평균과 비교한 로컬 지수와 상권 유형

데이터(개발): 관광빅데이터플랫폼 「제주 지역별 소비」 2026-09 → _datasets.region_spend() (팀 public/ijto_region_spend.csv, B1·B3 공용 로더)
데이터(운영): 카드 이용 현황(읍면동)_v02 (센터 1-08) — 법정동→행정동·42업종→5분류 대응표 확정 후 연결 (TODO)
LLM 에게는 상권 유형·순위 구간 라벨만, 비중·지수·순위 숫자는 화면 표에만.
"""
from pathlib import Path

import pandas as pd

from tools._base import ToolResult, table, tool
from tools import _datasets, _guard, _ui

# 데이터 위치 — 팀 위치(backend/data/<sub>/)를 먼저 찾고, 없으면 개인 폴더. 위치가 바뀌면 이 두 줄만 수정
# (e1 은 _datasets.region_spend() 를 써서 지금은 _data_path 를 부르지 않는다. e2·e3 가 복사하는 기준본으로 둔다 — 노트 §9)
TEAM_DATA_DIR = _datasets.DATA_DIR
MY_DATA_DIR = Path.home() / "choi_work" / "data"
PERSONAL_CAVEAT = "개발용 개인 데이터 사용"


def _data_path(name: str, sub: str = "public") -> tuple[Path, bool]:
    """(경로, 개인 폴더 여부): TEAM_DATA_DIR/sub/name → MY_DATA_DIR/name 순서로 찾는다. 둘 다 없으면 FileNotFoundError"""
    for p, personal in [(TEAM_DATA_DIR / sub / name, False), (MY_DATA_DIR / name, True)]:
        if p.exists():
            return p, personal
    raise FileNotFoundError(f"{name} 없음 (팀 {sub}/ · 개인 폴더 모두 없음)")   # 개인 경로는 메시지에 넣지 않음

INDUSTRIES = ["음식점업", "소매업", "숙박업", "예술스포츠여가업", "기타서비스업"]
INDUSTRY_ALIASES = {
    "음식": "음식점업", "식당": "음식점업", "카페": "음식점업", "커피": "음식점업", "밥집": "음식점업", "술집": "음식점업",
    "소매": "소매업", "가게": "소매업", "마트": "소매업", "편의점": "소매업", "기념품": "소매업",
    "숙박": "숙박업", "호텔": "숙박업", "펜션": "숙박업", "민박": "숙박업",
    "여가": "예술스포츠여가업", "스포츠": "예술스포츠여가업", "레저": "예술스포츠여가업", "골프": "예술스포츠여가업",
    "서비스": "기타서비스업",
}
LOCAL_HIGH, LOCAL_LOW = 1.2, 0.8          # 상권 유형 기준 (초기값)
MIN_AMOUNT = 10_000_000                   # 표본 기준: 읍면동×업종 한 달 소비 합계(원)가 이보다 적으면 판단 불가 (초기값)
SMALL = "판단 불가(표본 부족)"
DATASET = "관광빅데이터플랫폼 제주 지역별 소비 (BC카드 개인)"
CAVEATS = [
    "카드 결제만 집계한 결과라 현금·다른 결제수단은 빠져 있습니다.",
    "읍면동·업종 평균이라 개별 가게의 손님 구성과 다를 수 있습니다.",
    f"상권 유형 기준값({LOCAL_HIGH}/{LOCAL_LOW})은 초기값입니다.",
]
CALC_NOTE = ("계산 방법: 이 동네 같은 업종 카드 소비 중 현지인 손님 비중을 제주 같은 업종 평균과 비교합니다. "
             "평균보다 뚜렷이 높으면 현지인 단골 동네, 뚜렷이 낮으면 관광객이 많은 동네, 그 사이면 현지인·관광객 섞인 동네로 봅니다.")


MISSING = {"오류": "지역별 소비 자료가 없음",
           "안내": "관광빅데이터플랫폼 「제주 지역별 소비」 정리본(public/ijto_region_spend.csv)이 없어 로컬 지수를 계산할 수 없습니다."}


def _load() -> pd.DataFrame | None:
    """개발 데이터 (ym, emd, tour_gb, industry, amount). 없으면 None.
    _datasets 의 캐시된 표이므로 in-place 수정하지 않는다 (attrs 도 쓰지 않음). 운영 시 센터 로더 + 대응표로 같은 형태로 변환한다."""
    return _datasets.region_spend()


def _norm_industry(q: str) -> str | None:
    q = (q or "").strip()
    if q in INDUSTRIES:
        return q
    for key, val in INDUSTRY_ALIASES.items():
        if key in q:
            return val
    return None


def _match_emd(q: str, names: list[str]) -> list[str]:
    q = (q or "").strip().replace(" ", "")
    if not q:
        return []
    if q in names:
        return [q]
    return [n for n in names if q in n]


def _local_label(x: float) -> str:
    return "도민 상권" if x >= LOCAL_HIGH else "관광객 상권" if x < LOCAL_LOW else "혼합"


def _rank_band(rank: int, n: int) -> str:
    return "상위" if rank <= round(n / 3) else "중위" if rank <= round(n * 2 / 3) else "하위"


# ── 화면(ui) 문구 — 표 여러 개는 _ui.report 블록에 팀 table() 을 담는다. llm 의 상권_유형 값(도민 상권/혼합/관광객 상권)은 그대로 ──
# 표 셀에 색을 넣는 방식이 팀 화면(ResultView 의 table)에 없어 색 자리에 이모지 동그라미만 쓴다 (🟢 초록 · 🟠 주황 · ⚪ 회색 · 🔴 빨강)
POSITIONS = ["관광객 상권", "혼합", "도민 상권"]                        # 표1 열 순서 (왼쪽 관광객 → 오른쪽 도민)
UI_LABEL = {"도민 상권": "현지인 단골 동네", "혼합": "현지인·관광객 섞인 동네", "관광객 상권": "관광객이 많은 동네"}
DOT = {"도민 상권": "🟢", "혼합": "⚪", "관광객 상권": "🟠"}
HEADLINE = {"도민 상권": "현지인 손님이 많은 편이에요", "혼합": "비슷한 편이에요", "관광객 상권": "관광객 손님이 많은 편이에요"}
TYPE_DESC = {"도민 상권": "현지인 손님 비중이 제주 평균보다 높은 곳", "혼합": "현지인 손님 비중이 제주 평균과 비슷한 곳",
             "관광객 상권": "현지인 손님 비중이 제주 평균보다 낮은 곳"}
FIT_EVENT = {"도민 상권": "단골 위주", "관광객 상권": "관광객 대상", "혼합": "둘 다 (단골 위주 + 관광객 대상)"}


def ui_type(label: str) -> str:
    """화면용 상권 유형 표기 (e2 도 같이 쓴다): '🟢 현지인 단골 동네'. 판단 불가 등은 그대로"""
    return f"{DOT[label]} {UI_LABEL[label]}" if label in UI_LABEL else label


def _share_text(x: float) -> str:
    """현지인 손님 비중 행: 로컬 지수(제주 같은 업종 평균 대비 배수)를 문장으로"""
    return f"제주 같은 업종 평균보다 현지인 손님이 {x:.1f}배 많아요" if x >= 1 else f"제주 같은 업종 평균의 {x:.1f}배예요"


@tool(
    name="e1_local_index",
    title="로컬 지수 (도민 상권 진단)",
    description=(
        "우리 동네 이 업종에 현지인(도민) 손님이 많은지, 관광객 위주인지 판정한다. "
        "읍면동·업종의 도민 비중을 제주 전체 같은 업종과 비교해 상권 유형(도민 상권/혼합/관광객 상권)과 "
        "43개 읍면동 중 순위 구간(상위/중위/하위)을 알려준다. "
        "'우리 동네 이 업종, 현지인도 찾는 곳이야?', '애월 식당은 관광객 장사야?' 같은 질문에 사용한다. "
        "상세 비중·지수·순위 숫자는 화면 표에만 표시된다. "
        "업종끼리의 매출 순위는 c2_industry_ranking 을 쓴다."
    ),
    params={
        "emd": {"type": "string", "description": "읍면동 이름 (제주 43개 행정동, 예: 애월읍, 이도2동)"},
        "industry": {"type": "string", "enum": INDUSTRIES,
                     "description": "업종 5분류. 식당·카페·주점→음식점업, 마트·편의점→소매업, 호텔·펜션→숙박업"},
    },
    required=["emd", "industry"],
)
def run(emd: str = "", industry: str = "음식점업") -> ToolResult:
    df = _load()
    dummy = False                                                         # 실제 공개(팀 수집) 자료, 더미 없음
    if df is None:
        return ToolResult(llm=dict(MISSING), ui=None, dummy=dummy)
    emds = sorted(df["emd"].unique())

    ind = _norm_industry(industry)
    if ind is None:
        return ToolResult(llm={"오류": f"'{industry}' 업종을 알 수 없음", "선택_가능한_업종": INDUSTRIES}, ui=None, dummy=dummy)
    hits = _match_emd(emd, emds)
    if len(hits) != 1:
        msg = f"'{emd}' 읍면동이 여러 곳과 겹침: {', '.join(hits)}" if hits else f"'{emd}' 읍면동 데이터가 없음"
        return ToolResult(llm={"오류": msg, "선택_가능한_읍면동": hits or emds}, ui=None, dummy=dummy)
    target = hits[0]

    sub = df[df["industry"] == ind]
    ym = sorted(sub["ym"].unique())[-1]                                   # 개발 데이터는 1개월(2026-09)
    sub = sub[sub["ym"] == ym]
    pv = sub.pivot_table(index="emd", columns="tour_gb", values="amount", aggfunc="sum", fill_value=0)
    pv = pv.reindex(emds, fill_value=0)                                   # 기록 없는 읍면동은 합계 0
    total = pv.sum(axis=1)
    local = pv.get("도민", pd.Series(0, index=pv.index))
    jeju_share = local.sum() / total.sum() if total.sum() else float("nan")   # 제주 평균은 전체 읍면동 금액 가중
    share = (local / total).where(total > 0)
    ok = total >= MIN_AMOUNT                                              # 표본 기준 이상만 판정·순위
    idx = (share[ok] / jeju_share).dropna()
    n_small = int((~ok).sum())
    period = f"{ym[:4]}-{ym[4:]}"
    evidence = [{"dataset": DATASET + (" [DUMMY]" if dummy else ""), "period": period,
                 "filter": f"읍면동={target}, 업종={ind} (순위는 같은 업종 {len(idx)}개 읍면동"
                           + (f", 한 달 합계 {MIN_AMOUNT // 10_000:,}만 원 미만 {n_small}곳 제외)" if n_small else ")"),
                 "rows": int(len(sub))}]
    caveats = (["가상(더미) 데이터 기준 결과입니다."] if dummy else []) + CAVEATS + [f"{period} 한 달 데이터 기준입니다.", CALC_NOTE]
    if n_small:
        caveats.append(f"{ind} 한 달 소비 합계가 {MIN_AMOUNT // 10_000:,}만 원 미만인 읍면동 {n_small}곳은 표본 부족으로 판정·순위에서 뺐습니다.")

    if not ok[target]:
        why = ("해당 업종 소비 기록이 없음" if total[target] == 0
               else f"한 달 소비 합계가 표본 기준({MIN_AMOUNT // 10_000:,}만 원)보다 적음")
        return ToolResult(
            llm={"읍면동": target, "업종": ind, "기준": period, "상권_유형": SMALL, "이유": why},
            ui=_ui.report("판단하기엔 거래가 적어요", [
                table(["항목", "내용"], [["상권 유형", f"{SMALL} · {why}"]], title="한눈에 보기",
                      note=f"한 달 카드 소비 합계가 {MIN_AMOUNT // 10_000:,}만 원 이상이어야 판단합니다 · "
                           f"기준 미만 {n_small}곳은 순위에서 제외, 순위는 나머지 {len(idx)}개 동네 기준"),
            ], summary=f"{target} {ind} · {period} 카드 소비 기준"),
            evidence=evidence, caveats=caveats, dummy=dummy)

    n = len(idx)
    rank = int(idx.rank(ascending=False, method="min")[target])
    x = float(idx[target])
    label, band = _local_label(x), _rank_band(rank, n)

    return ToolResult(
        llm={"읍면동": target, "업종": ind, "기준": period, "상권_유형": label, "순위_구간": band},
        ui=_ui.report(f"{target} {ind}, {HEADLINE[label]}", [
            table([""] + [UI_LABEL[p] for p in POSITIONS],
                  [["우리 동네 손님"] + [f"{DOT[p]} 우리 가게" if p == label else "" for p in POSITIONS]], title="우리 가게 위치",
                  note="왼쪽일수록 관광객 손님, 오른쪽일수록 현지인 손님이 많은 동네"),
            table(["항목", "내용"], [
                ["상권 유형", f"{ui_type(label)} ({TYPE_DESC[label]})"],
                ["제주 안 위치", f"{n}개 동네 중 {rank}위, {band}권"],
                ["현지인 손님 비중", _share_text(x)],
                ["맞는 이벤트", FIT_EVENT[label]],
            ], title="한눈에 보기",
                note="순위는 현지인 손님 비중이 높은 순 · 카드 결제 금액 기준"
                     + (f" · 한 달 합계 {MIN_AMOUNT // 10_000:,}만 원 미만 {n_small}곳은 순위 제외" if n_small else "")),
        ], summary=f"{period} 카드 소비 기준"),
        evidence=evidence, caveats=caveats, dummy=dummy,
    )
