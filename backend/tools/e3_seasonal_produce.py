"""e3_seasonal_produce — 이번 달 증정할 제주 농산물(당근·마늘·무·양배추·양파·감귤류)을 제철 여부와 평년 대비 도매가로 추천

데이터: 허브 1361 농산물 품종별 일일 거래 통계(공영 도매시장, 16개 품종 → 작물 5개) + 허브 855 신고소별감귤류및만감류출하량통계
LLM 에게는 품목 이름과 라벨(제철/보통/비제철, 평년보다 쌈/보통/비쌈)만, 지수·가격은 화면 표에만.
"""
from datetime import date
from functools import lru_cache
from pathlib import Path

import pandas as pd

from tools._base import ToolResult, table, tool
from tools import _datasets, _ui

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


TOP_N = 3
# 기준값 (초기값)
SEASON_HIGH, SEASON_LOW = 1.2, 0.8          # 제철 지수: ≥1.2 제철 / <0.8 비제철
CHEAP, PRICEY = 0.9, 1.1                    # 가격 수준: ≤0.9 쌈 / ≥1.1 비쌈
OUTLIER_X = 10                              # 품종 중앙값의 10배 초과·1/10 미만 = 이상치
RECENT_DAYS = 30
PAST_YEARS = 5
MIN_RECENT_TON = 1.0                        # 최근 30일 거래량이 이보다 적으면 가격 비교 불가
STALE_DAYS = 45                             # 1361 마지막 날짜가 오늘보다 이만큼 오래되면 가격 비교 안 함
SEASON_YEARS = (2016, 2025)                 # 1361 제철 지수 기간 (완전한 연도)

FILE_1361 = "hub1361_daily.csv"
FILE_855 = "신고소별감귤류및만감류출하량통계.csv"
DS_1361 = "농산물 품종별 일일 거래 통계 (허브 1361)"
DS_855 = "신고소별감귤류및만감류출하량통계 (허브 855)"
DATASET = DS_855                            # (옛 이름 호환)
CROPS = {
    "당근": ["당근(일반)", "세척당근", "흙당근"],
    "마늘": ["깐마늘", "마늘", "저장형 난지", "저장형 남도", "햇마늘 남도"],
    "무": ["세척무", "월동무"],
    "양배추": ["양배추(일반)", "저장양배추"],
    "양파": ["만생양파", "저장양파", "조생양파", "중만생양파"],
}
CROP_OF = {c: k for k, vs in CROPS.items() for c in vs}
MISSING = {"오류": "농산물 거래·출하량 자료가 없음",
           "안내": "제주데이터허브 1361 농산물 거래 통계와 855 감귤류 출하량 파일이 모두 없어 제철 농산물을 계산할 수 없습니다."}
CAVEATS = [
    "채소 가격은 공영 도매시장 거래 기준이라 소매가와 다릅니다.",
    "공영 도매시장 거래 기준으로, 제주산만의 거래인지는 확인되지 않습니다.",
    "감귤류는 가격 자료가 없어 제철 여부만 봅니다.",
    f"제철·가격 기준값(제철 지수 {SEASON_HIGH}/{SEASON_LOW}, 가격 수준 {CHEAP}/{PRICEY}, 이상치 {OUTLIER_X}배)은 초기값입니다.",
]
CAVEAT_855 = "출하일자가 비어 있는 한라봉 1,950행은 빼고 집계해 한라봉이 적게 잡혔을 수 있습니다."


# ---------- 데이터 읽기 ----------
@lru_cache(maxsize=None)
def _load_1361() -> pd.DataFrame:
    """정제한 1361. attrs: is_personal, n_raw, n_bad_vol, n_neg_amt, n_outlier. 캐시되므로 in-place 수정 금지"""
    path, personal = _data_path(FILE_1361, "hub/raw")
    df = pd.read_csv(path, dtype={"base_date": str})
    n_raw = len(df)
    bad_vol, neg_amt = df["volume"] <= 0, df["amount"] < 0
    df = df[~(bad_vol | neg_amt)]
    med = df.groupby("cultivar")["avg_price"].transform("median")
    out = (df["avg_price"] > med * OUTLIER_X) | (df["avg_price"] < med / OUTLIER_X)
    df = df[~out]
    d = pd.to_datetime(df["base_date"], format="%Y%m%d")
    df = df.assign(date=d, year=d.dt.year, month=d.dt.month, crop=df["cultivar"].map(CROP_OF),
                   pv=df["avg_price"] * df["volume"])
    df = df[df["crop"].notna()]
    df.attrs.update(is_personal=personal, n_raw=n_raw, n_bad_vol=int(bad_vol.sum()), n_neg_amt=int(neg_amt.sum()),
                    n_outlier=int(out.sum()))
    return df


@lru_cache(maxsize=None)
def _load_855() -> pd.DataFrame:
    """출하일자 결측 제외, 출하량(톤) 숫자 변환, 월 컬럼 추가. 캐시되므로 in-place 수정 금지"""
    path, personal = _data_path(FILE_855, "hub/raw")
    df = pd.read_csv(path, encoding="cp949", dtype=str)
    df = df[df["출하일자"].notna()].copy()
    df["출하량"] = pd.to_numeric(df["출하량"].str.replace(",", "", regex=False), errors="coerce").fillna(0)
    d = pd.to_datetime(df["출하일자"], errors="coerce")
    df = df[d.notna()].assign(month=d.dt.month, year=d.dt.year)
    df.attrs["is_personal"] = personal
    return df


def _try(loader):
    try:
        return loader()
    except FileNotFoundError:
        return None


# ---------- 계산 ----------
def _season_label(x: float) -> str:
    return "제철" if x >= SEASON_HIGH else ("비제철" if x < SEASON_LOW else "보통")


def _price_label(x) -> str:
    if x is None:
        return "비교 불가"
    return "평년보다 쌈" if x <= CHEAP else ("평년보다 비쌈" if x >= PRICEY else "가격 보통")


@lru_cache(maxsize=None)
def _veg_season() -> pd.DataFrame:
    """작물 × 월 제철 지수 (SEASON_YEARS). 분모 = 연·월 시장 거래일 수(전 작물 공통), 거래 없는 연·월은 0"""
    df = _load_1361()
    b = df[df["year"].between(*SEASON_YEARS)]
    days = b.groupby(["year", "month"])["date"].nunique()
    vol = b.groupby(["crop", "year", "month"])["volume"].sum().unstack("crop").reindex(days.index).fillna(0)
    daily = vol.div(days, axis=0)                                   # (연, 월) × 작물
    by_m = daily.groupby(level="month").mean()                      # 월 × 작물 (같은 달 연평균)
    return (by_m / by_m.mean()).T                                   # 작물 × 월


@lru_cache(maxsize=None)
def _citrus_season() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(품종 × 월 제철 지수, 품종 × 월 일평균 출하량). 일평균 = 월 출하량 합 ÷ 월 출하일 수(전 품종 공통)"""
    df = _load_855()
    days = df.groupby("month")["출하일자"].nunique()
    s = df.groupby(["품종소분류", "month"])["출하량"].sum().unstack("month").reindex(columns=range(1, 13)).fillna(0)
    daily = s.div(days.reindex(range(1, 13)), axis=1).fillna(0)
    return daily.div(daily.mean(axis=1), axis=0), daily


def _veg_price(m: int) -> tuple[dict, dict]:
    """작물별 {"recent": 원/kg, "ratio": 최근/평년 또는 None}, 기간 정보.
    품종마다 일별 평균가의 중앙값(최근 30일 · 평년 같은 달)을 구하고, 두 기간에 모두 있는 품종만 최근 30일 거래량 비중으로 가중"""
    df = _load_1361()
    last = df["date"].max()
    rec = df[df["date"] > last - pd.Timedelta(days=RECENT_DAYS)]
    y0 = date.today().year
    past = df[df["year"].between(y0 - PAST_YEARS, y0 - 1) & (df["month"] == m)]
    out = {}
    for crop in CROPS:
        r = rec[rec["crop"] == crop].groupby("cultivar").agg(volume=("volume", "sum"), price=("avg_price", "median"))
        p = past[past["crop"] == crop].groupby("cultivar").agg(price=("avg_price", "median"))
        both = r.index.intersection(p.index)
        r, p = r.loc[both], p.loc[both]
        vol = r["volume"].sum()
        if vol < MIN_RECENT_TON:
            out[crop] = {"recent": None, "ratio": None}
            continue
        w = r["volume"] / vol                                       # 최근 30일 품종별 거래량 비중
        recent = float((r["price"] * w).sum())
        normal = float((p["price"] * w).sum())
        out[crop] = {"recent": recent, "ratio": recent / normal if normal else None}
    info = {"recent": f"{(last - pd.Timedelta(days=RECENT_DAYS - 1)):%Y-%m-%d}~{last:%Y-%m-%d}",
            "past": f"{y0 - PAST_YEARS}~{y0 - 1}년 {m}월", "last": last, "rows": int(len(rec) + len(past))}
    return out, info


def _parse_month(month) -> tuple[int, str | None]:
    """(1~12 월, 안내 문구). 비우면 이번 달, 범위 밖은 클램프, 숫자가 아니면 이번 달"""
    this = date.today().month
    if month is None or str(month).strip() == "":
        return this, None
    try:
        m = int(float(str(month).strip().rstrip("월")))
    except ValueError:
        return this, f"'{month}'는 월로 읽을 수 없어 이번 달({this}월) 기준으로 보여줍니다."
    c = max(1, min(m, 12))
    return c, (None if c == m else f"{m}월은 없는 달이라 {c}월 기준으로 보여줍니다. 1월부터 12월 사이로 입력해 주세요.")


def ranking(month=None) -> dict:
    """다른 툴(e2)용. {"월", "순위": [품목...], "추천": [라벨 문장...], "품목": [dict...], "가격_비교": bool,
    "안내", "notes": [caveat...], "evidence": [...], "is_personal"}. 1361·855 둘 다 없으면 FileNotFoundError"""
    m, notice = _parse_month(month)
    veg, cit = _try(_load_1361), _try(_load_855)
    if veg is None and cit is None:
        raise FileNotFoundError("1361·855 자료 모두 없음")
    items, notes, evidence = [], [], []
    compare = False

    if veg is not None:
        idx = _veg_season()[m]
        compare = m == date.today().month
        prices, info = _veg_price(m) if compare else ({}, None)
        if compare and (pd.Timestamp(date.today()) - info["last"]).days > STALE_DAYS:
            notes.append(f"1361 자료가 {info['last']:%Y-%m-%d} 까지라 오래되어 가격 비교를 하지 않았습니다.")
            compare, prices = False, {}
        for crop in CROPS:
            pr = prices.get(crop, {})
            sub = veg[veg["crop"] == crop]
            items.append({"품목": crop, "구분": "채소", "지수": float(idx[crop]), "제철": _season_label(idx[crop]),
                          "도매가": pr.get("recent"), "비율": pr.get("ratio"),
                          "가격": _price_label(pr.get("ratio")) if compare else None,
                          "기간": f"{sub['date'].min():%Y-%m-%d}~{sub['date'].max():%Y-%m-%d}"})
        a = veg.attrs
        n_out = a["n_bad_vol"] + a["n_neg_amt"] + a["n_outlier"]
        notes.append(f"1361 자료 정제: 거래량 0 이하 {a['n_bad_vol']}행·거래금액 음수 {a['n_neg_amt']}행·"
                     f"가격 이상치 {a['n_outlier']}행, 총 {n_out}행 제외 (전체 {a['n_raw']:,}행)")
        period = f"제철 {SEASON_YEARS[0]}~{SEASON_YEARS[1]}년 {m}월"
        if compare:
            period += f" · 가격 최근 {RECENT_DAYS}일({info['recent']}) vs {info['past']}"
        evidence.append({"dataset": DS_1361, "period": period,
                         "filter": f"지역: 공영 도매시장 전체 (산지 범위 미확인), 16개 품종→5개 작물, 이상치 {n_out}행 제외",
                         "rows": int((veg["year"].between(*SEASON_YEARS) & (veg["month"] == m)).sum())})
    else:
        notes.append("농산물 거래 통계(허브 1361) 자료가 없어 감귤류만 봅니다.")

    if cit is not None:
        cidx, _ = _citrus_season()
        sub = cit[cit["month"] == m]
        years = f"{sub['year'].min()}~{sub['year'].max()}" if len(sub) else "-"
        for v in cidx.index:
            items.append({"품목": v, "구분": "감귤류", "지수": float(cidx.loc[v, m]), "제철": _season_label(cidx.loc[v, m]),
                          "도매가": None, "비율": None, "가격": None, "기간": f"{years}년"})
        notes.append(CAVEAT_855)
        evidence.append({"dataset": DS_855, "period": f"{years}년 {m}월", "filter": "출하일자 결측 제외, 제주 전체 신고소",
                         "rows": int(len(sub))})
    else:
        notes.append("감귤류 출하량(허브 855) 자료가 없어 채소만 봅니다.")

    # 추천 순서: 제철+쌈(가격 수준 낮은 순) → 제철 채소(보통→비쌈→비교 불가, 지수 높은 순) → 감귤류 제철(지수 높은 순)
    price_order = {"평년보다 쌈": 0, "가격 보통": 1, "평년보다 비쌈": 2, "비교 불가": 3, None: 3}

    def key(it):
        if it["구분"] == "채소" and it["가격"] == "평년보다 쌈":
            return (0, it["비율"], -it["지수"])
        if it["구분"] == "채소":
            return (1, price_order[it["가격"]], -it["지수"])
        return (2, 0, -it["지수"])

    picks = sorted([it for it in items if it["제철"] == "제철"], key=key)[:TOP_N]
    for it in picks:
        it["대안"] = False
    # 대안: 제철 품목이 TOP_N 보다 적으면 제철 지수 보통 + 가격이 "평년보다 비쌈"·"비교 불가"가 아닌 품목으로 채움
    #       순서: 평년보다 쌈(가격 수준 낮은 순) → 가격 보통 → 가격 비교 안 함(감귤류, 다른 달 채소), 같으면 지수 높은 순
    alt = [it for it in items if it["제철"] == "보통" and it["가격"] not in ("평년보다 비쌈", "비교 불가")]
    alt = sorted(alt, key=lambda it: ({"평년보다 쌈": 0, "가격 보통": 1}.get(it["가격"], 2),
                                      it["비율"] if it["가격"] == "평년보다 쌈" else 0, -it["지수"]))
    for it in alt[:TOP_N - len(picks)]:
        it["대안"] = True
        picks.append(it)
    rest = sorted([it for it in items if it not in picks], key=lambda it: -it["지수"])
    return {"월": m, "순위": [it["품목"] for it in picks], "추천": [_sentence(it) for it in picks],
            "제철_수": sum(not it["대안"] for it in picks),
            "품목": picks + rest, "가격_비교": compare, "안내": notice, "notes": notes, "evidence": evidence,
            "is_personal": bool((veg is not None and veg.attrs["is_personal"]) or (cit is not None and cit.attrs["is_personal"]))}


def _label(it) -> str:
    return it["제철"] + (f", {it['가격']}" if it["가격"] else "") + (" (감귤류)" if it["구분"] == "감귤류" else "")


def _sentence(it) -> str:
    """추천 문장. 대안은 "양파: 대안 (보통, 가격 보통)" 처럼 제철 품목과 구분"""
    return f"{it['품목']}: 대안 ({_label(it)})" if it.get("대안") else f"{it['품목']}: {_label(it)}"


@tool(
    name="e3_seasonal_produce",
    title="제철·풍년 농산물 증정 추천",
    description=(
        "이번 달(또는 지정한 달) 손님에게 증정할 제주 농산물(당근·마늘·무·양배추·양파·감귤류) 상위 3개를 "
        "제철 여부와 평년 대비 도매가격(이번 달일 때만)으로 추천한다. "
        "'이번 달 손님한테 뭘 증정하면 좋아?', '요즘 제철이고 싼 농산물이 뭐야?', '6월 제철 농산물은?' 같은 질문에 사용한다. "
        "제철 지수·도매가 숫자는 화면 표에만 표시된다."
    ),
    params={"month": {"type": "integer", "description": "월 (1~12). 비우면 이번 달. 가격 비교는 이번 달일 때만"}},
    required=[],
)
def run(month: int | None = None) -> ToolResult:
    try:
        r = ranking(month)
    except FileNotFoundError:
        return ToolResult(llm=dict(MISSING), ui=None, dummy=False)
    m = r["월"]
    rank_of = {it["품목"]: i for i, it in enumerate(r["품목"][:len(r["순위"])], 1)}

    llm = {"월": f"{m}월", "추천_품목": r["추천"],
           "품목별_라벨": {it["품목"]: _sentence(it).split(": ", 1)[1] for it in r["품목"]},
           "가격_비교": "최근 한 달 공영 도매시장 가격 기준" if r["가격_비교"] else "이번 달이 아니라 제철 여부만 봄"}
    caveats = list(CAVEATS) + r["notes"]
    if r["제철_수"] < TOP_N:
        n_alt = len(r["순위"]) - r["제철_수"]
        caveats.append(f"{m}월은 제철 품목이 {r['제철_수']}개뿐이라 "
                       + (f"제철 지수 보통이면서 평년보다 비싸지 않은 대안 {n_alt}개로 채웠습니다." if n_alt else "대안 품목도 없습니다.")
                       + ("" if len(r["순위"]) == TOP_N else f" 추천은 {len(r['순위'])}개입니다."))
        if not r["순위"]:
            llm["안내"] = f"{m}월은 제철 품목과 대안 품목이 없습니다."
    if r["안내"]:
        llm["입력_안내"] = r["안내"]
        caveats.append(r["안내"])
    if r["is_personal"]:
        caveats.append(PERSONAL_CAVEAT)

    picks = r["품목"][:len(r["순위"])]
    veg_season = any(it["구분"] == "채소" and it["제철"] == "제철" for it in r["품목"])
    t1 = [[str(rank_of[it["품목"]]) + (" (대안)" if it.get("대안") else ""), it["품목"], _season_text(it["제철"]),
           _price_text(it), _reason(it, m, veg_season)] for it in picks]
    season12 = _season_12(r["품목"])
    t2 = [[it["품목"]] + [("● 이번 달" if it["제철"] == "제철" else "○ 이번 달") if mo == m
                          else ("●" if season12.get(it["품목"], {}).get(mo, 0) >= SEASON_HIGH else "")
                          for mo in range(1, 13)] for it in picks]
    t3 = [[it["품목"], _season_text(it["제철"]), _price_text(it), _why_not(it)] for it in r["품목"][len(picks):]]
    price_note = "가격은 최근 한 달 공영 도매시장 가격을 평년 같은 달과 비교" if r["가격_비교"] else "이번 달이 아니라 가격 비교 없음"
    citrus_note = "감귤류는 가격 자료가 없어 제철 여부만 봐요"                 # 각주는 가격 열이 처음 나오는 표에 한 번만
    blocks = [
        table(["순위", "품목", "이번 달", "가격", "추천 이유"], t1, title="추천 품목", note=f"{price_note} · {citrus_note}") if t1 else None,
        table(["품목"] + [f"{mo}월" for mo in range(1, 13)], t2, title="언제가 제철인가요",
              note=f"● 제철인 달 · {m}월 칸은 제철이면 ● 이번 달, 아니면 ○ 이번 달") if t2 else None,
        table(["품목", "이번 달", "가격", "추천 안 한 이유"], t3, title="전체 품목 비교",
              note=f"추천 품목은 빼고 나머지만 · {price_note}" + ("" if t1 else f" · {citrus_note}")) if t3 else None,
    ]
    title = f"{m}월 손님 증정 추천: " + (", ".join(r["순위"]) if r["순위"] else "추천할 품목이 없어요")
    return ToolResult(
        llm=llm,
        ui=_ui.report(title, blocks),
        evidence=r["evidence"], caveats=caveats, dummy=False,
    )


# ── 화면(ui) 문구 — 제철 지수·원/kg·데이터 기간은 화면 표에 넣지 않는다 (LLM 에도 가지 않게 evidence 에도 넣지 않음) ──
# 표 셀에 색을 넣는 방식이 팀 화면(ResultView 의 table)에 없어 색 자리에 이모지 동그라미만 쓴다 (🟢 초록 · 🔴 빨강 · ⚪ 회색)
SEASON_WORD = {"제철": "제철", "보통": "보통", "비제철": "제철 아님"}
PRICE_WORD = {"평년보다 쌈": "🟢 평년보다 쌈", "평년보다 비쌈": "🔴 평년보다 비쌈", "가격 보통": "⚪ 평년과 비슷"}


def _season_text(label: str) -> str:
    return "🟢 제철" if label == "제철" else SEASON_WORD[label]


def _price_text(it) -> str:
    """가격 칸: 🟢 평년보다 쌈 / 🔴 평년보다 비쌈 / ⚪ 평년과 비슷 ±x%, 비교 안 했거나 자료가 없으면 '-'"""
    if it["가격"] not in PRICE_WORD or it["비율"] is None:
        return "-"
    return f"{PRICE_WORD[it['가격']]} {(it['비율'] - 1) * 100:+.1f}%"


def _obj(word: str) -> str:
    """목적격 조사: 받침 있으면 을, 없으면 를"""
    c = word[-1]
    return word + ("을" if "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 else "를")


def _reason(it, m: int, veg_season: bool) -> str:
    """추천 이유 한 문장 — ranking() 의 추천 순서 규칙을 쉬운 문장으로"""
    if it.get("대안"):
        why = "가격이 평년보다 싼" if it["가격"] == "평년보다 쌈" else "가격이 안정적인" if it["가격"] == "가격 보통" else "출하가 평소 수준인"
        lack = f"{m}월 제철 채소가 없어" if it["구분"] == "채소" and not veg_season else f"{m}월 제철 품목이 모자라"
        return f"{lack} {why} {_obj(it['품목'])} 골랐어요"
    if it["구분"] == "감귤류":
        return f"{m}월이 제철인 제주 감귤류예요"
    if it["가격"] == "평년보다 쌈":
        return f"{m}월이 제철이고 평년보다 싼 채소예요"
    return f"{m}월이 제철인 채소예요" + (" (가격은 평년보다 비싸요)" if it["가격"] == "평년보다 비쌈" else "")


def _why_not(it) -> str:
    """전체 품목 비교의 '추천 안 한 이유' (추천에서 빠진 품목만)"""
    if it["제철"] == "비제철":
        return "제철 아님"
    if it["제철"] == "제철":
        return "제철이지만 순위 밖"
    if it["가격"] == "평년보다 비쌈":
        return "평년보다 비쌈"
    if it["가격"] == "비교 불가":
        return "가격 자료 없음"
    return "제철 아님 (평소 수준)"


def _season_12(items) -> dict:
    """품목 → {월: 제철 지수} (기존 제철 지수 계산 그대로, 1~12월)"""
    out = {}
    veg, cit = _try(_veg_season), _try(lambda: _citrus_season()[0])
    for it in items:
        src = veg if it["구분"] == "채소" else cit
        if src is not None and it["품목"] in src.index:
            out[it["품목"]] = {int(k): float(v) for k, v in src.loc[it["품목"]].items()}
    return out
