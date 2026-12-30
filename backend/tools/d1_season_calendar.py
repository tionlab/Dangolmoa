"""d1_season_calendar — 월별 입도객 · 공항 이용자 · 관광지 유입 · 방문인구 · 카드 관광객 매출로 12개월 성수기/비수기,
관광객 의존도, 외국인 성수기 · 주력 국적, 방문 목적, 달별 주요 행사를 읽는다.

D1 시즌 캘린더.
데이터: 카드 이용 현황(읍면동)_v02 (센터 1-08, 없으면 허브 업종별 카드 1048 + 동네는 매쉬업 746) · 관광지별 유입자 수(591 · 592)
      · 국내 공항별 운항 통계 이용자(787) · 방문목적별(580) · 국가별(582) 입도객 · 방문 내국인 유동인구(520)
      · 단기체류 외국인 유동인구(527) · VISIT JEJU 축제행사
LLM 에게는 성수기 · 비수기 달과 수준 라벨 · 공개 행사 이름만, 지수 · 비중 숫자는 화면에만.
"""
from tools import _glance
from tools._base import ToolResult, table, tool
from tools import _datasets, _guard, _hubdata, _scope, _ui

PEAK, LOW = 1.12, 0.90                      # 월 지수(연 평균 = 1) 기준 (초기값)
FOREIGN = ["중국", "일본", "동남아", "기타외국"]
FORMS = {"개별여행", "패키지", "부분패키지"}   # 방문목적별 입도객 자료에 섞여 있는 여행 형태
FESTIVAL = r"축제|페스티벌|대회|박람회|엑스포|문화제|축전|콘서트|굿$|불놀이|마라톤|챌린지|쇼$"   # 프로그램 · 교육 · 상설공연은 뺀다
NORMAL_YEARS = ("2017", "2018", "2019")     # 매쉬업 동네 카드 · 외국인 유동인구는 코로나 이전 해로 계절성을 본다
TIPS = {
    "성수기": "재고 · 인력을 늘리고 대기 줄이는 포장 메뉴를 앞에 둔다. 홍보는 2~3주 전에 시작",
    "평수기": "평소 운영. 다음 성수기에 낼 신메뉴 · 홍보물을 준비",
    "비수기": "도민 단골 행사 · 평일 세트로 빈 시간을 채운다. 휴무 · 수리 일정은 이때",
}


def _label(idx: float | None) -> str:
    if idx is None:
        return "자료 없음"
    return "성수기" if idx >= PEAK else "비수기" if idx <= LOW else "평수기"


def _recent(series, n: int):
    """월(yyyymm) 인덱스 시리즈의 최근 n개월"""
    keep = sorted(series.index.astype(str).unique())[-n:]
    return series[series.index.astype(str).isin(keep)], keep


def _local(card, bjd: str, pat: str | None) -> dict:
    """공개 카드가 제주 전체 단위일 때 동네 값: 매쉬업 주제1 (2017~2019) 관광객 매출 지수 · 의존도"""
    if not bjd or _datasets.area_card(card):
        return {}
    lc = _hubdata.card_local()
    if lc.empty:
        return {}
    sub = lc[(lc["bjd"] == bjd) & lc["base_year_month"].str[:4].isin(NORMAL_YEARS)]
    if pat:
        hit = sub[sub["biz_nm"].str.contains(pat, na=False, regex=True)]
        sub = hit if not hit.empty else sub
    tour, person = sub[sub["tour_type"] == "관광객"], sub[sub["tour_type"] != "법인"]
    if tour["use_amt"].sum() <= 0:
        return {}
    return {"idx": _hubdata.month_index(tour.groupby("base_year_month")["use_amt"].sum()),
            "dep": float(tour["use_amt"].sum() / person["use_amt"].sum() * 100), "period": _scope.period_text(sorted(sub["base_year_month"].unique()))}


def _arrivals() -> dict:
    """입도 흐름: 공항 도착 · 방문 내국인 유동인구 · 외국인 입도객 지수, 방문 목적 · 국적 순위"""
    out = {"air": {}, "visit": {}, "for": {}, "nation": [], "purpose": [], "forms": [], "periods": {}}
    air = _hubdata.air_jeju()
    if not air.empty:
        s, keep = _recent(air.set_index("ym")["arrive"], 36)
        out["air"], out["periods"]["air"] = _hubdata.month_index(s), _scope.period_text(keep)
    vp = _hubdata.visit_pop_trend()
    if not vp.empty:
        s, keep = _recent(vp.groupby("ym")["visit_pop"].sum(), 36)
        out["visit"], out["periods"]["visit"] = _hubdata.month_index(s), _scope.period_text(keep)
    vn = _hubdata.visit_nation()
    if not vn.empty:
        s, keep = _recent(vn.groupby("ym")["visitors"].sum(), 24)          # 2021~22 코로나 회복기는 빼고 최근 2년
        out["for"], out["periods"]["nation"] = _hubdata.month_index(s), _scope.period_text(keep)
        last12 = sorted(vn["ym"].unique())[-12:]
        out["nation"] = [(k, float(v)) for k, v in vn[vn["ym"].isin(last12)].groupby("nation")["visitors"].sum()
                         .sort_values(ascending=False).items() if v > 0]
    pu = _hubdata.visit_purpose()
    if not pu.empty:
        last12 = sorted(pu["ym"].unique())[-12:]
        tot = pu[pu["ym"].isin(last12)].groupby("purpose")["visitors"].sum().sort_values(ascending=False)
        out["purpose"] = [(k, float(v / tot[~tot.index.isin(FORMS)].sum() * 100)) for k, v in tot.items() if k not in FORMS]
        out["forms"] = [(k, float(v / tot[tot.index.isin(FORMS)].sum() * 100)) for k, v in tot.items() if k in FORMS]
        out["periods"]["purpose"] = _scope.period_text(last12)
    return out


def _local_foreign(bjd: str) -> list[tuple[str, float]]:
    """동네(행정동) 외국인 방문 국적 순위 (단기체류 외국인 유동인구, 2018~2019)"""
    emd = _hubdata.emd_of(bjd)
    fv = _hubdata.foreign_visit()
    if not emd or fv.empty:
        return []
    sub = fv[(fv["emd"] == emd) & fv["ym"].str[:4].isin(NORMAL_YEARS) & (fv["nation"] != "기타")]
    tot = sub.groupby("nation")["visit_pop"].sum().sort_values(ascending=False)
    return [(k, float(v / tot.sum() * 100)) for k, v in tot.items()] if tot.sum() else []


def _events() -> dict[int, list[str]]:
    """달별 주요 행사 (최근 3년 안에 열린 것, 같은 행사는 최근 회차 하나)"""
    ev = _hubdata.events()
    if ev.empty:
        return {}
    ev = ev[(ev["year"] >= ev["year"].max() - 2) & ev["name"].str.contains(FESTIVAL, na=False) & ~ev["full_name"].str.contains("취소", na=False)]
    return {int(m): list(g.sort_values("start", ascending=False)["name"].head(6)) for m, g in ev.groupby("month")}


def calendar(biz: str = "", bjd: str = "") -> dict:
    """시즌 계산 본체. d2_promo_copy 도 이 결과를 쓴다."""
    tm = _datasets.tour_monthly()
    card = _datasets.card_usage_emd()
    bjd = _scope.find_bjd(bjd)
    sub, unit, step = _scope.widen(card, bjd, lambda d: d["use_cnt"].sum() >= 100)
    pat = _datasets.biz_pattern(biz) if (biz or "").strip() else None
    if pat:
        hit = sub[sub["biz_nm"].str.contains(pat, na=False, regex=True)]
        sub = hit if not hit.empty else sub
    months = sorted(sub["base_year_month"].dropna().unique())[-36:]      # 최근 3년 평균으로 계절성을 본다
    sub = sub[sub["base_year_month"].isin(months)]
    tour = sub[sub["tour_type"] == "관광객"]
    total_idx = _hubdata.month_index(sub.groupby("base_year_month")["use_amt"].sum())
    tour_idx = _hubdata.month_index(tour.groupby("base_year_month")["use_amt"].sum())
    frn = tour[tour["user_type"].isin(FOREIGN)]
    for_card = _hubdata.month_index(frn.groupby("base_year_month")["use_amt"].sum())
    kor_spot = _hubdata.month_index(tm.groupby("base_year_month")["kor_cnt"].sum())
    local, arr = _local(card, bjd, pat), _arrivals()
    tour_used = local.get("idx") or tour_idx

    person = sub[sub["tour_type"] != "법인"]                                # 관광객 비중은 개인 결제(도민 + 관광객) 안에서 본다
    amt_all = person.groupby(person["base_year_month"].str[4:6].astype(int))["use_amt"].sum()
    amt_tour = tour.groupby(tour["base_year_month"].str[4:6].astype(int))["use_amt"].sum()
    share = {m: float(amt_tour.get(m, 0) / amt_all[m] * 100) for m in amt_all.index if amt_all[m]}
    card_nation = [(k, float(v)) for k, v in frn.groupby("user_type")["use_amt"].sum().sort_values(ascending=False).items() if v > 0]
    events = _events()
    rows = []
    for m in range(1, 13):
        parts = [x for x in (tour_used.get(m), kor_spot.get(m), arr["air"].get(m), arr["visit"].get(m)) if x is not None]
        season = sum(parts) / len(parts) if parts else None
        rows.append({"month": m, "season": season, "label": _label(season), "sales": total_idx.get(m), "tour_card": tour_used.get(m),
                     "spot": kor_spot.get(m), "air": arr["air"].get(m), "visit": arr["visit"].get(m),
                     "foreign": arr["for"].get(m) or for_card.get(m) or _hubdata.month_index(tm.groupby("base_year_month")["for_cnt"].sum()).get(m),
                     "share": share.get(m), "events": events.get(m, [])})
    dep = local.get("dep") if local else (float(amt_tour.sum() / amt_all.sum() * 100) if amt_all.sum() else None)
    return {"bjd": bjd, "unit": unit, "note": _scope.widen_note(bjd, unit, step, "카드 결제"), "biz": biz, "rows": rows, "dependency": dep,
            "nation": arr["nation"] or card_nation, "local_nation": _local_foreign(bjd), "purpose": arr["purpose"], "forms": arr["forms"],
            "local": local, "periods": arr["periods"], "period": _scope.period_text(months),
            "spot_period": _scope.period_text(sorted(tm["base_year_month"].unique())) if not tm.empty else "-",
            "has_card": not sub.empty, "has_spot": not tm.empty or bool(arr["air"]),
            "dummy": _datasets.any_dummy(card, tm), "hub": _datasets.from_hub(card)}


def _f(x) -> str:
    return "-" if x is None else f"{x:.2f}"


def _evidence(r: dict, who: str) -> list[dict]:
    p = r["periods"]
    card_name = ("업종별 성별 카드 이용 정보 (제주데이터허브)" if r["hub"] else "카드 이용 현황(읍면동)_v02") + (" [DUMMY]" if r["dummy"] else "")
    ev = [{"dataset": card_name, "period": r["period"], "filter": f"지역={r['unit']}, 업종={who}", "export": _ui.EXPORT_NOTE},
          {"dataset": "관광지별 내국인 · 외국인 유입자 수 (제주데이터허브)", "period": r["spot_period"], "filter": "관광지 합계 · 월별 여러 해 평균"}]
    if r["local"]:
        ev.append({"dataset": "매쉬업 주제1 업종별 카드 매출 (제주데이터허브)", "period": r["local"]["period"], "filter": f"법정동={r['bjd']}, 업종={who}, 관광객"})
    for key, name in (("air", "국내 공항별 운항 통계(이용자) · 제주공항 도착"), ("visit", "제주도 방문 내국인 유동인구 추이"),
                      ("nation", "국가별 입도객 현황"), ("purpose", "방문목적별 입도객 현황")):
        if key in p:
            ev.append({"dataset": f"{name} (제주데이터허브)", "period": p[key], "filter": "제주 전체 · 월별"})
    if r["local_nation"]:
        ev.append({"dataset": "제주도 단기체류 방문 외국인 유동인구 추이 (제주데이터허브)", "period": "2018~2019", "filter": f"행정동={_hubdata.emd_of(r['bjd'])}"})
    if any(x["events"] for x in r["rows"]):
        ev.append({"dataset": "제주특별자치도 주요 행사 정보 (VISIT JEJU 축제행사)", "filter": "최근 3년 개최 행사 · 시작 월"})
    return ev


@tool(
    name="d1_season_calendar",
    title="시즌 캘린더",
    description=(
        "월별 공항 이용자 · 입도객 · 관광지 유입 · 방문인구 · 카드 관광객 매출로 12개월의 성수기 · 평수기 · 비수기를 가르고, "
        "우리 업종의 관광객 의존도, 외국인 성수기 · 주력 국적, 방문 목적, 달별 주요 축제 · 행사를 알려 준다. "
        "'관광객은 언제 몰릴까', '언제가 성수기야', '비수기에 뭘 해야 해', '홍보는 언제 시작해', '이달에 무슨 축제 있어' 같은 질문에 사용한다. "
        "달마다 운영 · 홍보 시기 제안을 함께 돌려주며 지수 · 비중 숫자는 화면에만 표시된다."
    ),
    params={
        "biz": {"type": "string", "description": "업종 (예: 카페, 한식). 비우면 전체 업종"},
        "bjd": {"type": "string", "description": "법정동 (예: 애월읍). 비우면 제주 전체"},
    },
    required=[],
)
@_glance.tints("d1")   # 강조 색 (_glance.TINTS)
def run(biz: str = "", bjd: str = "") -> ToolResult:
    try:
        r = calendar(biz, bjd)
    except _scope.ToolInputError as e:
        return ToolResult(llm={"오류": str(e), "선택_가능한_법정동": e.options[:80]}, ui=_ui.report("입력 확인", [_ui.notice(str(e), "warn")]))
    if not (r["has_card"] or r["has_spot"]):
        msg = "시즌을 계산할 자료(카드 이용 · 관광지 유입 · 공항 이용자)가 없습니다. 「분석에 필요한 데이터 안내」에서 확인하세요."
        return ToolResult(llm={"오류": msg}, ui=_ui.report("자료 없음", [_ui.notice(msg, "warn")]))
    rows = r["rows"]
    peak = [f'{x["month"]}월' for x in rows if x["label"] == "성수기"]
    low = [f'{x["month"]}월' for x in rows if x["label"] == "비수기"]
    for_rows = [x for x in rows if x["foreign"] is not None]
    for_peak = [f'{x["month"]}월' for x in sorted(for_rows, key=lambda x: -x["foreign"])[:3]]
    area, who = r["bjd"] or "제주 전체", r["biz"] or "전체 업종"
    nations = [k for k, _ in r["nation"][:3]]
    xs = [f"{m}월" for m in range(1, 13)]
    local_txt = f"{area} 관광객 카드 매출({r['local']['period']})" if r["local"] else "관광객 카드 매출"
    blocks = [
        _ui.notice(r["note"], "info"),
        _ui.stats([
            _ui.stat("성수기", " · ".join(peak) or "-", "", f"지수 {PEAK} 이상", "good"),
            _ui.stat("비수기", " · ".join(low) or "-", "", f"지수 {LOW} 이하", "warn"),
            _ui.stat("관광객 의존도", "-" if r["dependency"] is None else f'{r["dependency"]:.0f}', "%" if r["dependency"] is not None else "",
                     f"{who} 카드 매출 중 관광객" + (" (동네 2017~2019)" if r["local"] else "")),
            _ui.stat("외국인 성수기", " · ".join(for_peak) or "-", "", "주력 국적: " + (" · ".join(nations[:2]) or "-")),
        ]),
        _ui.lines("월별 시즌 지수 (연 평균 = 1)", xs, [
            {"label": "시즌 (종합)", "points": [x["season"] for x in rows]},
            {"label": "제주공항 도착", "points": [x["air"] for x in rows]},
            {"label": local_txt, "points": [x["tour_card"] for x in rows]},
            {"label": "외국인 입도", "points": [x["foreign"] for x in rows]},
        ]),
        _ui.cards("달마다 할 일 · 주요 행사", [
            {"tag": x["label"], "title": f'{x["month"]}월', "lines": [TIPS.get(x["label"], "자료가 없어 판단을 미룹니다")] +
             ([f'행사: {" · ".join(x["events"][:3])}'] if x["events"] else []),
             "meta": [["시즌 지수", _f(x["season"])], ["관광객 비중", "-" if x["share"] is None else f'{x["share"]:.0f}%']],
             "tone": "good" if x["label"] == "성수기" else "warn" if x["label"] == "비수기" else ""} for x in rows]),
        table(["월", "구분", "시즌 지수", "공항 도착", "방문인구", "관광지 유입", "관광객 매출", "외국인", "관광객 비중"],
              [[f'{x["month"]}월', x["label"], _f(x["season"]), _f(x["air"]), _f(x["visit"]), _f(x["spot"]), _f(x["tour_card"]),
                _f(x["foreign"]), "-" if x["share"] is None else f'{x["share"]:.0f}%'] for x in rows],
              title=f"{area} · {who} 12개월 시즌 캘린더",
              note="지수: 그 달 값 ÷ 열두 달 평균 · 시즌 지수 = 공항 도착 · 방문인구 · 관광지 유입 · 관광객 카드 매출 지수의 평균"),
        _ui.bars("방문 목적 (최근 12개월 입도객, 여행 형태 제외)", [{"label": k, "value": v, "display": f"{v:.0f}%"} for k, v in r["purpose"]])
        if r["purpose"] else None,
        table(["국적", "입도객 비중"], [[k, f"{v / sum(x for _, x in r['nation']) * 100:.0f}%"] for k, v in r["nation"][:8]],
              title="외국인 입도 국적 (최근 12개월)") if r["nation"] and r["periods"].get("nation") else None,
        table(["국적", "방문 비중"], [[k, f"{v:.0f}%"] for k, v in r["local_nation"][:6]],
              title=f"{area} 외국인 방문 국적 (2018~2019, 행정동 {_hubdata.emd_of(r['bjd'])})") if r["local_nation"] else None,
    ]
    return ToolResult(
        llm={"지역": area, "분석_단위": r["unit"], "업종": who, "성수기": peak, "비수기": low,
             "월별_구분": {f'{x["month"]}월': x["label"] for x in rows},
             "관광객_의존도": _guard.level(r["dependency"], 30, 60) if r["dependency"] is not None else "알 수 없음",
             "외국인_성수기": for_peak, "주력_외국_국적": nations,
             "동네_외국인_국적": [k for k, _ in r["local_nation"][:3]],
             "방문_목적_상위": [k for k, _ in r["purpose"][:3]],
             "달별_주요행사": {f'{x["month"]}월': x["events"][:3] for x in rows if x["events"]},
             "달별_제안": TIPS, "홍보_시작": "성수기 2~3주 전"},
        ui=_ui.report(f"{area} · {who} 시즌 캘린더", [b for b in blocks if b],
                      summary=f'카드 {r["period"]} · 공항 {r["periods"].get("air", "-")} · 단위 {r["unit"]}'),
        evidence=_evidence(r, who),
        caveats=(["가상(더미) 데이터 기준 결과입니다."] if r["dummy"] else []) + [
            "공항 · 입도객 · 방문인구는 제주 전체 값이라 동네 차이는 관광객 카드 매출로만 반영됩니다.",
            "동네 관광객 매출과 외국인 방문 국적은 코로나 이전(2017~2019) 자료라 지금과 다를 수 있습니다." if r["local"] or r["local_nation"] else
            "관광지 유입은 여러 해 평균이라 그해의 연휴 · 날씨 차이는 반영되지 않습니다.",
            "행사 일정은 지난 개최 시기 기준입니다. 올해 일정은 주최 측 공지를 확인하세요.",
            f"성수기 · 비수기 기준({PEAK} / {LOW})은 초기값입니다."],
        dummy=r["dummy"],
    )
