"""B1 매출 진단 — 우리 가게 매출이 동네 · 동종 점포당 평균 대비 어느 수준인지, 왜 차이가 나는지 분해한다.

순서: 상권 · 업종 거르기 → 점포당 평균(벤치마크) · 추정 백분위 → 객수 × 객단가 · 시간대 · 요일 · 고객층 갭 분해 → 원인 Top3
데이터: 외식업 포스 이용 현황(읍면동) · 카드 이용 현황(읍면동 · 요일별 · 시간대)_v02 · 업종별 매장 수 · 소상공인 경기동향(BSI)
LLM 에게는 수준 · 순위 라벨만, 상세 수치는 화면에만.
"""
import math

from tools import _glance
from tools._base import ToolResult, table, tool
from tools import _datasets, _guard, _hubdata, _scope, _ui

TIMES = ["오전", "점심", "오후", "저녁", "밤"]
TIME_PARAMS = {t: {"type": "number", "description": f"{t} 매출 비중(%)"} for t in TIMES}

STORE_PARAMS = {
    "biz": {"type": "string", "description": "우리 가게 업종 (예: 카페, 한식, 횟집, 고깃집, 베이커리, 기념품, 편의점)"},
    "bjd": {"type": "string", "description": "가게가 있는 법정동 (예: 애월읍, 노형동). 비우면 제주 전체와 비교"},
    "monthly_sales": {"type": "number", "description": "우리 가게 최근 월평균 매출 (단위: 만원)"},
    "monthly_cnt": {"type": "number", "description": "우리 가게 월평균 결제 건수(손님 수). 모르면 비움"},
    "time_shares": {"type": "object", "description": "우리 가게 시간대별 매출 비중(%). 모르면 비움", "properties": TIME_PARAMS},
    "weekend_share": {"type": "number", "description": "우리 가게 매출 중 토 · 일 비중(%). 모르면 비움"},
    "tourist_share": {"type": "number", "description": "우리 가게 매출 중 관광객 비중(%). 모르면 비움"},
}


def _share_label(part: float, whole: float) -> str:
    r = part / whole if whole > 0 else 0
    return "큼" if r >= 0.4 else "중간" if r >= 0.15 else "작음"


def _num(v) -> float:
    try:
        x = float(v)
        return 0.0 if math.isnan(x) else x
    except (TypeError, ValueError):
        return 0.0


def diagnose(biz: str, bjd: str = "", monthly_sales: float = 0, monthly_cnt: float = 0, time_shares: dict | None = None,
             weekend_share: float | None = None, tourist_share: float | None = None, bc_share: float = 0.17) -> dict:
    """진단 계산 본체. b2_improvement_plan 도 이 결과를 그대로 쓴다. (값은 모두 원 · 건 단위)"""
    emd = _datasets.card_usage_emd()
    wk, tm = _datasets.card_usage_week(), _datasets.card_usage_time()
    if not (biz or "").strip():
        raise _scope.ToolInputError("업종을 알려 주세요.", sorted(emd["biz_nm"].unique()))
    bjd = _scope.find_bjd(bjd)
    pat = _datasets.biz_pattern(biz)
    card = emd[emd["biz_nm"].str.contains(pat, na=False, regex=True)]
    if card.empty:
        raise _scope.ToolInputError(f"'{biz}' 에 맞는 업종이 카드 데이터에 없습니다.", sorted(emd["biz_nm"].unique()))
    biz_names = sorted(card["biz_nm"].unique())
    recent, prev = _scope.split_months(card)
    used, notes, caveats, evidence = [emd], [], [], []

    # ── 1) 벤치마크: 점포당 월평균 매출 · 결제 건수 · 객단가 ──
    pos = _datasets.pos_usage_emd()
    ppat = _datasets.pos_biz_pattern(biz)
    pos_sub = pos[(pos["biz_mid_nm"] + " " + pos["biz_small_nm"]).str.contains(ppat, na=False, regex=True)] if ppat else pos.iloc[0:0]
    if not pos_sub.empty:
        p_recent, _ = _scope.split_months(pos_sub)
        pos_sub = pos_sub[pos_sub["base_year_month"].isin(p_recent)]
        sub, unit, step = _scope.widen(
            pos_sub, bjd, lambda d: d.groupby("base_year_month")["store_cnt"].sum().mean() >= _guard.K_MIN, "bjd_nm")
        m = sub.groupby("base_year_month")[["sale_amt", "store_cnt", "use_cnt"]].sum()
        bench_sales = float((m["sale_amt"] / m["store_cnt"]).mean())
        bench_cnt = float((m["use_cnt"] / m["store_cnt"]).mean())
        sample = float(m["store_cnt"].mean())
        basis = "POS 표본 점포 평균"
        notes.append(_scope.widen_note(bjd, unit, step, "POS 표본 점포"))
        used.append(pos)
        evidence.append({"dataset": "외식업 포스 이용 현황(읍면동)" + (" [DUMMY]" if pos.attrs.get("is_dummy") else ""),
                         "period": _scope.period_text(p_recent), "filter": f"지역={unit}, 업종={'·'.join(sorted(sub['biz_small_nm'].unique()))}",
                         "rows": f"표본 점포 월평균 {sample:.0f}곳", "export": _ui.EXPORT_NOTE})
    else:
        # 외식업이 아니면: 시군구 카드 매출 ÷ 시군구 매장 수 ÷ 카드 점유율(가정)
        sc = _datasets.store_count()
        city = _scope.region_map().get(bjd, ("", ""))[1] if bjd else ""
        c_card = card[card["base_year_month"].isin(recent)]
        c_sc = sc[sc["biz_nm"].isin(biz_names)]
        in_months = c_sc["base_year_month"].isin(recent)
        # 매장 수가 월별이면 같은 달끼리, 스냅샷(허브 상가 정보)이면 가장 최근 것을 쓴다
        c_sc = c_sc[in_months] if in_months.any() else c_sc[c_sc["base_year_month"] == c_sc["base_year_month"].max()]
        if city and not (c_card["city"] == city).any():
            city = ""   # 카드 자료가 제주 전체 단위(허브 공개판)면 시 단위로 거르지 않는다
        if city:
            c_card, c_sc = c_card[c_card["city"] == city], c_sc[c_sc["city"] == city]
        stores = float(c_sc.groupby("base_year_month")["store_cnt"].sum().mean()) if not c_sc.empty else 0
        if stores < _guard.K_MIN:
            raise _scope.ToolInputError(f"'{biz}' 업종은 매장 수 표본이 부족해 점포당 평균을 낼 수 없습니다.")
        n_m = max(1, len(recent))
        bench_sales = float(c_card["use_amt"].sum()) / n_m / stores / bc_share
        bench_cnt = float(c_card["use_cnt"].sum()) / n_m / stores / bc_share
        sample, unit, step = stores, (city or "제주 전체"), (1 if bjd else 0)
        basis = "카드 매출 ÷ 매장 수 추정"
        if bjd:
            notes.append(f"매장 수 데이터가 시군구 단위라 점포당 평균은 '{unit}' 기준입니다." if city else
                         "공개 카드 자료가 제주 전체 단위라 점포당 평균은 '제주 전체' 기준입니다.")
        caveats.append(f"점포당 평균은 카드 매출을 카드사 점유율 {bc_share:.0%}(가정)로 나눠 전체 매출로 환산한 추정값입니다.")
        used.append(sc)
        hub = _datasets.from_hub(sc) or _datasets.from_hub(emd)
        evidence.append({"dataset": ("상가(상권) 정보 · 업종별 성별 카드 이용 정보 (제주데이터허브)" if hub else
                                     "제주도 내 업종별 매장 수 · 카드 이용 현황(읍면동)_v02") + (" [DUMMY]" if sc.attrs.get("is_dummy") else ""),
                         "period": _scope.period_text(recent), "filter": f"지역={unit}, 업종={'·'.join(biz_names)}",
                         "rows": f"매장 {stores:.0f}곳", "export": _ui.EXPORT_NOTE})
    bench_ticket = bench_sales / bench_cnt if bench_cnt else 0

    # ── 2) 상권 구조: 시간대 · 요일 · 고객층 (카드) ──
    enough = lambda d: d["use_cnt"].sum() >= 100  # noqa: E731
    c_sub, c_unit, c_step = _scope.widen(card[card["base_year_month"].isin(recent)], bjd, enough)
    notes.append(_scope.widen_note(bjd, c_unit, c_step, "카드 결제"))

    def structure(df, col):
        d = df[df["biz_nm"].isin(biz_names)]
        if d.empty and (df["biz_nm"] == "전체").any():     # 허브 공개판(502 · 504)은 업종 구분 없는 제주 전체 자료
            d = df[df["biz_nm"] == "전체"]
            d = d[d["base_year_month"].isin(recent)] if d["base_year_month"].isin(recent).any() else d
            notes.append(f"{'시간대' if col == 'time' else '요일'} 구조는 업종 구분 없는 제주 전체 카드 자료 기준입니다.")
        d, _, _ = _scope.widen(d, bjd, enough)
        val = "use_amt" if d["use_amt"].sum() > 0 else "use_cnt"      # 요일 공개판은 금액 없이 건수만 있다
        return d.groupby(col)[val].sum()

    t_amt = structure(tm, "time")
    t_tot = float(t_amt.sum())
    bench_time = {t: float(t_amt.get(t, 0)) / t_tot for t in TIMES} if t_tot else {}
    w_amt = structure(wk, "week")
    w_norm = w_amt[~w_amt.index.astype(str).str.startswith("공")]
    w_end = w_norm[w_norm.index.astype(str).str[0].isin(["토", "일"])].sum()
    bench_weekend = float(w_end / w_norm.sum()) if w_norm.sum() else None
    people = c_sub[c_sub["user_type"] != "법인"]
    p_tot = float(people["use_amt"].sum())
    bench_tourist = float(people[people["user_type"] != "제주도민"]["use_amt"].sum()) / p_tot if p_tot else None
    # 카드가 제주 전체 단위(허브 공개판)면 관광객 비중은 지역별 소비 자료(행정동 · 대분류 업종)로 동네 값을 쓴다
    rs = _datasets.region_spend()
    if bjd and not _datasets.area_card(emd) and rs is not None and not rs.empty:
        reg = _datasets.bjd_region()
        emd_name = dict(zip(reg["bjd"], reg["emd"])).get(bjd) if reg is not None else None
        ind = _datasets.spend_industry(card["biz_cd"].iloc[0])
        r = rs[(rs["ym"] == rs["ym"].max()) & (rs["emd"] == emd_name) & (rs["industry"] == ind)]
        if r["amount"].sum() > 0:
            bench_tourist = float(r[r["tour_gb"] != "도민"]["amount"].sum() / r["amount"].sum())
            notes.append(f"관광객 비중은 {emd_name} {ind} 지역별 소비({rs['ym'].max()}) 기준입니다.")
            evidence.append({"dataset": "제주 지역별 소비 (관광빅데이터플랫폼 · BC카드)", "period": str(rs["ym"].max()),
                             "filter": f"행정동={emd_name}, 업종={ind}"})
    ages = people.dropna(subset=["age"]).groupby("age")["use_amt"].sum()
    main_age = str(ages.idxmax()) if not ages.empty else ""
    if not main_age:                                    # 공개 카드에 연령이 없으면 매쉬업 동네 카드(2019년)로
        la = _hubdata.card_local_age()
        la = la[la["biz_nm"].isin(biz_names)] if not la.empty else la
        la_sub = la[la["bjd"] == bjd] if bjd and (la["bjd"] == bjd).any() else la
        if not la_sub.empty:
            main_age = str(la_sub.groupby("age")["use_amt"].sum().idxmax())
            notes.append(f"주력 연령대는 {bjd if bjd and (la['bjd'] == bjd).any() else '제주 전체'} 2019년 카드 자료(허브 매쉬업) 기준입니다.")
    used += [tm, wk]
    evidence.append({"dataset": ("업종별 성별 카드 이용 정보 (제주데이터허브)" if _datasets.from_hub(emd) else
                                 "카드 이용 현황(읍면동 · 요일별 · 시간대)_v02") + (" [DUMMY]" if emd.attrs.get("is_dummy") else ""),
                     "period": _scope.period_text(recent), "filter": f"지역={c_unit}, 업종={'·'.join(biz_names)}",
                     "rows": int(len(c_sub)), "export": _ui.EXPORT_NOTE})

    # ── 3) 상권 흐름: 전년 대비 · 체감 경기 ──
    scope_all = card[card["bjd"].isin(c_sub["bjd"].unique())]
    growth = _scope.pct_change(scope_all[scope_all["base_year_month"].isin(recent)]["use_amt"].sum(),
                               scope_all[scope_all["base_year_month"].isin(prev)]["use_amt"].sum()) if prev else None
    bsi = _datasets.bsi()
    grp = _datasets.bsi_group(card["biz_cd"].iloc[0])
    b = bsi[bsi["biz_group"] == grp].sort_values("base_year_month").tail(3)
    if b.empty and (bsi["biz_group"] == "제주 전체").any():   # 업종군 자료가 없으면 제주 지역 전체 체감 경기로
        grp = "제주 전체"
        b = bsi[bsi["biz_group"] == grp].sort_values("base_year_month").tail(3)
    bsi_now = float(b["bsi_now"].mean()) if not b.empty else None
    used.append(bsi)
    if bsi_now is not None:
        evidence.append({"dataset": "소상공인 경기동향(BSI)" + (" [DUMMY]" if bsi.attrs.get("is_dummy") else ""),
                         "period": f"최근 3개월 ({b['base_year_month'].iloc[-1]} 기준)", "filter": f"업종군={grp}"})
    market_down = bool((growth is not None and growth <= -5) or (bsi_now is not None and bsi_now < 65))

    # ── 4) 우리 가게와 비교 · 갭 분해 ──
    ours = _num(monthly_sales) * 1e4
    n_o = _num(monthly_cnt)
    out = {
        "biz": biz, "biz_names": biz_names, "bjd": bjd, "unit": unit, "card_unit": c_unit, "basis": basis, "sample": sample,
        "bench_sales": bench_sales, "bench_cnt": bench_cnt, "bench_ticket": bench_ticket, "bench_time": bench_time,
        "bench_weekend": bench_weekend, "bench_tourist": bench_tourist, "main_age": main_age, "growth": growth,
        "bsi_now": bsi_now, "bsi_group": grp, "market_down": market_down, "ours": ours, "our_cnt": n_o,
        "period": _scope.period_text(recent), "notes": [n for n in notes if n], "caveats": caveats, "evidence": evidence,
        "dummy": _datasets.any_dummy(*used), "causes": [], "gap": 0.0, "biz_cd": card["biz_cd"].iloc[0],
    }
    if ours <= 0:
        return out
    gap = bench_sales - ours
    ratio = ours / bench_sales
    out.update(gap=gap, sales_idx=ratio * 100,
               percentile=50 * (1 + math.erf(math.log(ratio) / 0.55 / math.sqrt(2))))   # 점포 매출이 로그정규 분포라는 가정
    cands = []
    if n_o > 0:
        t_o = ours / n_o
        out.update(our_ticket=t_o, cnt_idx=n_o / bench_cnt * 100, ticket_idx=t_o / bench_ticket * 100)
        cands.append({"key": "객수", "label": "손님 수(결제 건수)가 상권 평균보다 적음", "amount": (bench_cnt - n_o) * bench_ticket,
                      "detail": f"월 {n_o:,.0f}건 · 상권 점포당 {bench_cnt:,.0f}건"})
        cands.append({"key": "객단가", "label": "객단가가 상권 평균보다 낮음", "amount": (bench_ticket - t_o) * n_o,
                      "detail": f"{t_o:,.0f}원 · 상권 {bench_ticket:,.0f}원"})
    ts = {k: _num(v) for k, v in (time_shares or {}).items() if k in TIMES}
    if sum(ts.values()) > 0 and bench_time:
        tot = sum(ts.values())
        our_time = {t: ts.get(t, 0) / tot for t in TIMES}
        slot_gap = {t: bench_time[t] * bench_sales - our_time[t] * ours for t in TIMES}
        worst = max(slot_gap, key=slot_gap.get)
        out.update(our_time=our_time, slot_gap=slot_gap)
        cands.append({"key": f"시간대:{worst}", "label": f"{worst} 시간대 매출이 약함", "amount": slot_gap[worst],
                      "detail": f"{worst} 비중 {our_time[worst]:.0%} · 상권 {bench_time[worst]:.0%}"})
    if weekend_share is not None and _num(weekend_share) > 0 and bench_weekend is not None:
        ow = min(_num(weekend_share), 100) / 100
        g_end, g_day = bench_weekend * bench_sales - ow * ours, (1 - bench_weekend) * bench_sales - (1 - ow) * ours
        name = "주말" if g_end >= g_day else "평일"
        out["our_weekend"] = ow
        cands.append({"key": f"요일:{name}", "label": f"{name} 매출이 약함", "amount": max(g_end, g_day),
                      "detail": f"주말 비중 {ow:.0%} · 상권 {bench_weekend:.0%}"})
    if tourist_share is not None and _num(tourist_share) >= 0 and bench_tourist is not None and tourist_share != "":
        ot = min(_num(tourist_share), 100) / 100
        g_t, g_l = bench_tourist * bench_sales - ot * ours, (1 - bench_tourist) * bench_sales - (1 - ot) * ours
        name = "관광객" if g_t >= g_l else "도민"
        out["our_tourist"] = ot
        cands.append({"key": f"고객:{name}", "label": f"{name} 손님 매출이 약함", "amount": max(g_t, g_l),
                      "detail": f"관광객 비중 {ot:.0%} · 상권 {bench_tourist:.0%}"})
    base = gap if gap > 0 else max([c["amount"] for c in cands] + [1])
    causes = sorted([c for c in cands if c["amount"] > 0], key=lambda c: -c["amount"])[:3]
    for i, c in enumerate(causes, start=1):
        c["rank"], c["weight"] = i, _share_label(c["amount"], base)
    out["causes"] = causes
    return out


def _fail(e: _scope.ToolInputError) -> ToolResult:
    return ToolResult(llm={"오류": str(e), "선택_가능": e.options[:60]}, ui=_ui.report("입력 확인", [_ui.notice(str(e), "warn")]))


@tool(
    name="b1_sales_diagnosis",
    title="매출 진단",
    description=(
        "우리 가게 매출이 같은 동네 · 같은 업종의 점포당 평균 대비 어느 수준인지 진단하고, 차이를 객수 × 객단가 · 시간대 · 요일 · 고객층으로 "
        "분해해 원인 Top3 를 돌려준다. '우리 매출은 동네 · 동종 대비 어느 수준인가, 왜 적은가' 질문에 사용한다. "
        "업종과 월평균 매출이 꼭 필요하고, 결제 건수 · 시간대 비중 · 주말 비중 · 관광객 비중을 주면 원인 분석이 정확해진다."
    ),
    params=STORE_PARAMS,
    required=["biz", "monthly_sales"],
)
@_glance.tints("b1")   # 강조 색 (_glance.TINTS)
def run(biz: str = "", bjd: str = "", monthly_sales: float = 0, monthly_cnt: float = 0, time_shares: dict | None = None,
        weekend_share: float | None = None, tourist_share: float | None = None) -> ToolResult:
    try:
        d = diagnose(biz, bjd, monthly_sales, monthly_cnt, time_shares, weekend_share, tourist_share)
    except _scope.ToolInputError as e:
        return _fail(e)
    area = d["bjd"] or "제주 전체"
    has_own = d["ours"] > 0
    market = {"상권_업종_매출_흐름": _guard.growth_label(d["growth"]),
              "체감_경기": _guard.level(d["bsi_now"], 65, 90, ("위축", "보통", "양호")) if d["bsi_now"] is not None else "알 수 없음",
              "상권_주력_시간대": max(d["bench_time"], key=d["bench_time"].get) if d["bench_time"] else "알 수 없음",
              "상권_관광객_의존도": _guard.level((d["bench_tourist"] or 0) * 100, 30, 60),
              "상권_주력_연령대": f'{d["main_age"]}대' if d["main_age"] else "알 수 없음"}
    llm = {"지역": area, "업종": "·".join(d["biz_names"]), "비교_단위": d["unit"], "비교_기준": d["basis"], "기간": d["period"], **market}

    blocks = [_ui.notice(" ".join(d["notes"]), "info")]
    if has_own:
        llm.update({
            "매출_수준": _guard.level(d["sales_idx"], 80, 120, ("상권 평균보다 낮음", "상권 평균 수준", "상권 평균보다 높음")),
            "추정_위치": "하위권" if d["percentile"] < 30 else "상위권" if d["percentile"] > 70 else "중위권",
            "원인_Top3": [{"순위": c["rank"], "원인": c["label"], "비중": c["weight"]} for c in d["causes"]],
            "외부_요인": "상권 전체가 위축된 영향이 있음" if d["market_down"] else "상권 흐름은 나쁘지 않음(가게 요인 가능성)",
        })
        if "cnt_idx" in d:
            llm["객수_수준"] = _guard.level(d["cnt_idx"], 80, 120, ("적음", "비슷", "많음"))
            llm["객단가_수준"] = _guard.level(d["ticket_idx"], 90, 110, ("낮음", "비슷", "높음"))
        if not d["causes"]:
            llm["안내"] = ("결제 건수 · 시간대 비중 · 주말 비중 · 관광객 비중을 받으면 원인을 분해할 수 있음" if d["gap"] > 0
                         else "상권 평균 이상이라 뚜렷한 약점이 없음")
        blocks.append(_ui.stats([
            _ui.stat("우리 가게 월매출", f'{d["ours"] / 1e4:,.0f}', "만원", "입력값"),
            _ui.stat("상권 점포당 평균", f'{d["bench_sales"] / 1e4:,.0f}', "만원", f'{d["unit"]} · {d["basis"]}'),
            _ui.stat("매출 지수", f'{d["sales_idx"]:.0f}', "", "상권 평균 = 100", "good" if d["sales_idx"] >= 100 else "warn"),
            _ui.stat("추정 위치", f'{"상위" if d["percentile"] >= 50 else "하위"} {min(d["percentile"], 100 - d["percentile"]):.0f}', "%",
                     "점포 분포 가정"),
        ]))
        if "cnt_idx" in d:
            blocks.append(_ui.compare("객수 × 객단가", "우리 가게", "상권 평균", [
                {"label": "월 결제 건수", "a": d["our_cnt"], "b": d["bench_cnt"], "a_display": f'{d["our_cnt"]:,.0f}건',
                 "b_display": f'{d["bench_cnt"]:,.0f}건'},
                {"label": "객단가", "a": d["our_ticket"], "b": d["bench_ticket"], "a_display": f'{d["our_ticket"]:,.0f}원',
                 "b_display": f'{d["bench_ticket"]:,.0f}원'},
            ]))
        if d["causes"]:
            blocks.append(_ui.cards("원인 Top3", [
                {"tag": f'{c["rank"]}순위 · 비중 {c["weight"]}', "title": c["label"], "lines": [c["detail"]],
                 "meta": [["월 차이", _ui.man(c["amount"])]], "tone": "warn" if c["rank"] == 1 else ""} for c in d["causes"]],
                note="원인은 같은 차이를 서로 다른 각도에서 본 것이라 금액을 더하면 안 됩니다."))
    else:
        blocks.append(_ui.stats([
            _ui.stat("상권 점포당 월평균", f'{d["bench_sales"] / 1e4:,.0f}', "만원", f'{d["unit"]} · {d["basis"]}'),
            _ui.stat("점포당 결제 건수", f'{d["bench_cnt"]:,.0f}', "건"),
            _ui.stat("객단가", f'{d["bench_ticket"]:,.0f}', "원"),
        ]))
        llm["안내"] = "우리 가게 월매출을 받으면 수준과 원인을 진단할 수 있음"

    if d["bench_time"]:
        ot = d.get("our_time")
        if ot:
            blocks.append(_ui.compare("시간대별 매출 비중", "우리 가게", "상권", [
                {"label": t, "a": ot[t] * 100, "b": d["bench_time"][t] * 100, "a_display": f"{ot[t]:.0%}",
                 "b_display": f'{d["bench_time"][t]:.0%}'} for t in TIMES], shared=True))
        else:
            blocks.append(_ui.bars("상권 시간대별 매출 비중", [
                {"label": t, "value": d["bench_time"][t] * 100, "display": f'{d["bench_time"][t]:.0%}'} for t in TIMES],
                note="우리 가게 시간대 비중을 넣으면 나란히 비교합니다."))
    rows = [["주말(토 · 일) 비중", f'{d["our_weekend"]:.0%}' if "our_weekend" in d else "-",
             f'{d["bench_weekend"]:.0%}' if d["bench_weekend"] is not None else "-"],
            ["관광객 비중", f'{d["our_tourist"]:.0%}' if "our_tourist" in d else "-",
             f'{d["bench_tourist"]:.0%}' if d["bench_tourist"] is not None else "-"],
            ["주력 연령대", "-", f'{d["main_age"]}대' if d["main_age"] else "-"],
            ["업종 매출 전년 대비", "-", _ui.pct(d["growth"])],
            ["체감 경기(BSI)", "-", f'{d["bsi_now"]:.0f}' if d["bsi_now"] is not None else "-"]]
    blocks.append(table(["항목", "우리 가게", f'상권 ({d["card_unit"]})'], rows, title="요일 · 고객층 · 상권 흐름"))

    return ToolResult(
        llm=llm,
        ui=_ui.report(f'{area} · {biz} 매출 진단', blocks, summary=f'{d["period"]} · 비교 단위 {d["unit"]}'),
        evidence=d["evidence"],
        caveats=(["가상(더미) 데이터 기준 결과입니다."] if d["dummy"] else []) + d["caveats"]
        + ["추정 위치는 점포 매출 분포를 가정해 계산한 참고값입니다.", "카드 구조(시간대 · 요일 · 고객층)는 카드사 결제 표본 기준입니다."]
        + (["공개 데이터에는 시간대 · 요일별 카드 자료가 없어 그 비교는 빠졌습니다."] if not d["bench_time"] else []),
        dummy=d["dummy"],
    )
