"""B3 입지 평가 — 수요 · 상권 매출 · 경쟁 밀도 · 생존율 · 관광 접근성 · 성장성 6지표를 100점으로 환산하고 법정동 순위를 낸다.

데이터: 내국인 유동인구(읍면동)_v02 · 카드 이용 현황(읍면동)_v02 · 카드 이용 현황(500m격자) · 상가(상권) 정보 · 개폐업
       · 관광지별 유입자 수 · 버스 정류소별 이용 현황
점수는 제주 법정동 안에서의 상대 위치(백분위)다.
"""
import pandas as pd

from tools import _glance
from tools._base import ToolResult, table, tool
from tools import _datasets, _guard, _hubdata, _scope, _ui

AXES = ["수요", "상권 매출", "경쟁 여유", "생존율", "관광 접근성", "성장성"]
WEIGHTS = {
    "균형": [20, 20, 15, 15, 15, 15],
    "관광객 중심": [15, 20, 10, 10, 30, 15],
    "도민 중심": [30, 20, 15, 20, 0, 15],
}


def _grade(score: float) -> str:
    return "A" if score >= 75 else "B" if score >= 60 else "C" if score >= 45 else "D"


def _hub_table(emd: pd.DataFrame, biz: str, focus: str) -> dict:
    """공개 데이터 모드: 동네별 카드 매출이 없으므로 유동인구 · 점포 수 · 개폐업 · 관광지 · 버스로 6지표를 낸다.
    상권 매출 지표는 비워 두고(가중치는 나머지 지표에 나눠짐), 경쟁 여유 = 유동인구 ÷ 동종 점포 수, 성장성 = 영업 점포 수 증감."""
    reg = _datasets.bjd_region()
    bjds = sorted(reg["bjd"])
    emd_of = dict(zip(reg["bjd"], reg["city"] + " " + reg["emd"]))
    biz_names = []
    if (biz or "").strip():
        biz_names = sorted(emd[emd["biz_nm"].str.contains(_datasets.biz_pattern(biz), na=False, regex=True)]["biz_nm"].unique())
        if not biz_names:
            raise _scope.ToolInputError(f"'{biz}' 에 맞는 업종이 없습니다.", sorted(emd["biz_nm"].unique()))
    raw = pd.DataFrame(index=bjds)
    # 수요: 행정동의 하루 평균 방문 + 근무 인구 (같은 행정동에 속한 법정동은 같은 값)
    fp = _datasets.float_pop_emd()
    day = fp.assign(pop=fp["visit_pop_cnt"] + fp["work_pop_cnt"]).groupby(["emd_nm", "base_date"])["pop"].sum().groupby("emd_nm").mean()
    raw["수요"] = [day.get(emd_of.get(b), float("nan")) for b in bjds]
    # 상권 매출: 관광빅데이터플랫폼 지역별 소비(행정동 · 대분류 업종)가 있으면 그것을, 없으면 비운다
    rs = _datasets.region_spend()
    spend_note = ""
    if rs is not None and not rs.empty:
        codes = emd[emd["biz_nm"].isin(biz_names)]["biz_cd"].unique() if biz_names else []
        inds = {_datasets.spend_industry(c) for c in codes}
        r = rs[rs["ym"] == rs["ym"].max()]
        r = r[r["industry"].isin(inds)] if inds else r
        by_emd = r.groupby("emd")["amount"].sum()
        emd_only = dict(zip(reg["bjd"], reg["emd"]))
        raw["상권 매출"] = [by_emd.get(emd_only.get(b), float("nan")) for b in bjds]
        spend_note = f"상권 매출은 지역별 소비 자료({r['ym'].max()}, 행정동 · {'·'.join(sorted(inds)) or '전체 업종'})로 계산했습니다."
    else:
        raw["상권 매출"] = float("nan")
    # 동종 업종 법정동 카드 매출 (허브 매쉬업 주제1, 코로나 이전 2019년) — 지역별 소비(행정동 · 대분류)와 백분위를 반씩 섞는다
    lc, sales_disp = _hubdata.card_local(), None
    if not lc.empty:
        l19 = lc[lc["base_year_month"].str[:4] == "2019"]
        l19 = l19[l19["biz_nm"].isin(biz_names)] if biz_names and l19["biz_nm"].isin(biz_names).any() else l19
        local_amt = sales_disp = l19.groupby("bjd")["use_amt"].sum().reindex(bjds)
        if raw["상권 매출"].notna().any():
            raw["상권 매출"] = raw["상권 매출"].rank(pct=True) * 0.5 + local_amt.rank(pct=True) * 0.5
            spend_note += f" 동종 업종({'·'.join(biz_names) or '전체'}) 법정동 카드 매출(2019년, 허브 매쉬업)과 반씩 섞었습니다."
        else:
            raw["상권 매출"] = local_amt
            spend_note = f"상권 매출은 동종 업종 법정동 카드 매출(2019년, 허브 매쉬업)로 계산했습니다."
    # 경쟁 여유: 동종(없으면 전체 외식 · 소매) 점포 1곳당 유동인구
    sb = _datasets.store_bjd()
    same = sb[sb["biz_nm"].isin(biz_names)] if biz_names else sb
    stores = same.groupby("bjd")["store_cnt"].sum().reindex(bjds)
    raw["경쟁 여유"] = raw["수요"] / stores.where(stores > 0)
    # 생존율 · 성장성: 음식점 인허가 · 폐업 (외식업이 아니면 전체 음식점 기준)
    oc = _datasets.biz_open_close()
    oc_b = oc[oc["biz_nm"].isin(biz_names)] if biz_names and oc["biz_nm"].isin(biz_names).any() else oc
    y = oc_b["year"].max()
    oc3 = oc_b[oc_b["year"] >= y - 2].groupby("bjd")[["close_cnt", "active_cnt"]].sum()
    raw["생존율"] = (1 - oc3["close_cnt"] / oc3["active_cnt"].where(oc3["active_cnt"] > 0)).reindex(bjds)
    act = oc_b.groupby(["bjd", "year"])["active_cnt"].sum().unstack()
    if y in act.columns and (y - 1) in act.columns:
        raw["성장성"] = ((act[y] / act[y - 1].where(act[y - 1] > 0) - 1) * 100).reindex(bjds)
    else:
        raw["성장성"] = float("nan")
    ta, bus = _datasets.tour_access().set_index("bjd"), _datasets.bus_usage().set_index("bjd")
    places = ta["place_cnt"].reindex(bjds).rank(pct=True) if "place_cnt" in ta.columns else ta["visitor_cnt"].reindex(bjds).rank(pct=True)
    raw["관광 접근성"] = (ta["visitor_cnt"].reindex(bjds).rank(pct=True) * 0.4 + places * 0.3 + bus["daily_board"].reindex(bjds).rank(pct=True) * 0.3)
    scores = raw.rank(pct=True) * 100
    w = pd.Series(WEIGHTS.get(focus, WEIGHTS["균형"]), index=AXES, dtype=float)
    avail = scores.notna().mul(w, axis=1)
    total = (scores.fillna(0).mul(w, axis=1).sum(axis=1) / avail.sum(axis=1)).round(1)
    rank = total.rank(ascending=False, method="min").astype(int)
    note = (spend_note + " " if spend_note else "공개 데이터에는 동네별 카드 매출이 없어 '상권 매출'은 빼고 계산했습니다. ") + \
        "경쟁 여유는 동종 점포 1곳당 유동인구, 성장성은 영업 점포 수 증감, 관광 접근성은 관광지 유입 · VISIT JEJU 여행장소 수 · 버스 이용(최근 1년)으로 봤습니다. 유동인구 · 소비는 행정동 단위입니다."
    months = sorted(fp["base_date"].astype(str).str[:6].unique())
    return {"raw": raw, "scores": scores, "total": total, "rank": rank, "bjds": bjds, "biz_names": biz_names, "note": note,
            "period": f"유동인구 {_scope.period_text(months)} · 개폐업 {int(y)}년까지", "store_cnt": stores, "active": stores,
            "dummy": False, "focus": focus if focus in WEIGHTS else "균형", "hub": True, "sales_disp": sales_disp}


def score_table(biz: str = "", focus: str = "균형") -> dict:
    emd = _datasets.card_usage_emd()
    if not _datasets.area_card(emd) and _datasets.bjd_region() is not None:
        return _hub_table(emd, biz, focus)
    card, biz_names, note = emd, [], None
    if (biz or "").strip():
        sub = emd[emd["biz_nm"].str.contains(_datasets.biz_pattern(biz), na=False, regex=True)]
        if sub.empty:
            raise _scope.ToolInputError(f"'{biz}' 에 맞는 업종이 카드 데이터에 없습니다.", sorted(emd["biz_nm"].unique()))
        card, biz_names = sub, sorted(sub["biz_nm"].unique())
    recent, prev = _scope.split_months(card)
    cur = card[card["base_year_month"].isin(recent)].groupby("bjd")[["use_amt", "use_cnt"]].sum()
    if biz_names and (cur["use_cnt"] < 100).any():
        card, biz_names = emd, []
        cur = card[card["base_year_month"].isin(recent)].groupby("bjd")[["use_amt", "use_cnt"]].sum()
        note = f"'{biz}' 결제 표본이 부족한 동네가 있어 전체 업종 기준으로 평가했습니다."
    pre = card[card["base_year_month"].isin(prev)].groupby("bjd")["use_amt"].sum() if prev else pd.Series(dtype=float)
    bjds = sorted(cur.index)
    raw = pd.DataFrame(index=bjds)

    # 수요: 낮 시간(9~22시) 방문 + 근무 인구의 시간 평균
    fp = _datasets.float_pop_emd()
    fp = fp[pd.to_numeric(fp["time"], errors="coerce").between(9, 22)]
    hourly = fp.assign(pop=fp["visit_pop_cnt"] + fp["work_pop_cnt"]).groupby(["emd_nm", "base_date", "time"])["pop"].sum()
    by_emd = hourly.groupby("emd_nm").mean()
    raw["수요"] = [next((v for k, v in by_emd.items() if _datasets.emd_keyword(b) in k), float("nan")) for b in bjds]
    # 상권 매출
    raw["상권 매출"] = cur["use_amt"]
    # 경쟁 여유: 영업 점포 1곳당 카드 매출 (높을수록 덜 붐빔) · 생존율: 최근 3년 폐업률의 반대
    oc = _datasets.biz_open_close()
    if biz_names:
        oc = oc[oc["biz_nm"].isin(biz_names)]
    last = oc[oc["year"] == oc["year"].max()].groupby("bjd")["active_cnt"].sum()
    raw["경쟁 여유"] = cur["use_amt"] / last.reindex(bjds)
    oc3 = oc[oc["year"] >= oc["year"].max() - 2].groupby("bjd")[["close_cnt", "active_cnt"]].sum()
    raw["생존율"] = (1 - oc3["close_cnt"] / oc3["active_cnt"]).reindex(bjds)
    # 관광 접근성: 관광지 유입자 · 버스 승차의 백분위 평균
    ta, bus = _datasets.tour_access().set_index("bjd"), _datasets.bus_usage().set_index("bjd")
    raw["관광 접근성"] = (ta["visitor_cnt"].reindex(bjds).rank(pct=True) * 0.7 + bus["daily_board"].reindex(bjds).rank(pct=True) * 0.3)
    # 성장성: 전년 대비
    raw["성장성"] = [(_scope.pct_change(cur["use_amt"].get(b, 0), pre.get(b, 0)) if len(pre) else None) for b in bjds]
    raw["성장성"] = pd.to_numeric(raw["성장성"], errors="coerce")

    scores = raw.rank(pct=True) * 100
    w = pd.Series(WEIGHTS.get(focus, WEIGHTS["균형"]), index=AXES, dtype=float)
    avail = scores.notna().mul(w, axis=1)
    total = (scores.fillna(0).mul(w, axis=1).sum(axis=1) / avail.sum(axis=1)).round(1)
    rank = total.rank(ascending=False, method="min").astype(int)
    return {"raw": raw, "scores": scores, "total": total, "rank": rank, "bjds": bjds, "biz_names": biz_names, "note": note,
            "period": _scope.period_text(recent), "store_cnt": last.reindex(bjds), "active": last,
            "dummy": _datasets.any_dummy(emd, fp, oc, ta, bus), "focus": focus if focus in WEIGHTS else "균형"}


@tool(
    name="b3_location_score",
    title="입지 평가",
    description=(
        "가게가 있는(또는 열려는) 법정동의 입지를 수요(유동인구) · 상권 매출 · 경쟁 여유 · 생존율 · 관광 접근성 · 성장성 6지표로 "
        "100점 환산하고 제주 법정동 중 순위를 낸다. '우리 가게 입지는 어느 정도인가', '어느 동네가 좋은가' 질문에 사용한다. "
        "법정동을 비우면 동네 순위표만 돌려준다."
    ),
    params={
        "bjd": {"type": "string", "description": "평가할 법정동 (예: 애월읍). 비우면 전체 순위표"},
        "biz": {"type": "string", "description": "업종 (예: 카페, 한식). 비우면 전체 업종 기준"},
        "focus": {"type": "string", "enum": list(WEIGHTS), "description": "누구를 주로 받는 가게인지에 따른 가중치 (기본 균형)"},
    },
    required=[],
)
@_glance.tints("b3")   # 강조 색 (_glance.TINTS)
def run(bjd: str = "", biz: str = "", focus: str = "균형") -> ToolResult:
    try:
        bjd = _scope.find_bjd(bjd)
        s = score_table(biz, focus)
    except _scope.ToolInputError as e:
        return ToolResult(llm={"오류": str(e), "선택_가능": e.options[:60]}, ui=_ui.report("입력 확인", [_ui.notice(str(e), "warn")]))
    n = len(s["bjds"])
    biz_label = "·".join(s["biz_names"]) or "전체 업종"
    order = s["total"].sort_values(ascending=False)
    rank_rows = [[int(s["rank"][b]), b, f'{s["total"][b]:.0f}', _grade(s["total"][b]),
                  *[f'{s["scores"].loc[b, a]:.0f}' if pd.notna(s["scores"].loc[b, a]) else "-" for a in AXES]] for b in order.index]
    blocks = [_ui.notice(s["note"], "info")]
    llm = {"업종": biz_label, "기간": s["period"], "가중치": s["focus"], "평가_동네_수": n,
           "상위_동네": [{"순위": int(s["rank"][b]), "법정동": b, "등급": _grade(s["total"][b])} for b in order.index[:5]]}

    if bjd and bjd in s["total"].index:
        sc = s["scores"].loc[bjd]
        strong = [a for a in AXES if pd.notna(sc[a]) and sc[a] >= 67]
        weak = [a for a in AXES if pd.notna(sc[a]) and sc[a] <= 34]
        llm.update({"법정동": bjd, "순위": f'{int(s["rank"][bjd])}위 / {n}곳', "등급": _grade(s["total"][bjd]),
                    "강점_지표": strong, "약점_지표": weak,
                    "지표별_수준": {a: _guard.level(sc[a], 34, 66, ("약함", "보통", "강함")) for a in AXES if pd.notna(sc[a])}})
        blocks.append(_ui.stats([
            _ui.stat("입지 점수", f'{s["total"][bjd]:.0f}', "점", f"가중치: {s['focus']}", "good" if s["total"][bjd] >= 60 else "warn"),
            _ui.stat("순위", f'{int(s["rank"][bjd])}', f"위 / {n}곳", "제주 법정동 중"),
            _ui.stat("등급", _grade(s["total"][bjd]), "", "A 75점 이상 · B 60 · C 45"),
            _ui.stat("강점", " · ".join(strong) or "-", "", f'약점: {" · ".join(weak) or "없음"}'),
        ]))
        blocks.append(_ui.radar(f"{bjd} 입지 레이더", [{"label": a, "value": float(sc[a]) if pd.notna(sc[a]) else 0, "ref": 50}
                                                   for a in AXES], a_label=bjd, b_label="제주 중간값",
                                note="각 지표는 제주 법정동 안에서의 백분위(0~100)입니다."))
        # 동네 안 500m 격자
        grid = _datasets.card_usage_grid()
        g = grid[grid["bjd"] == bjd]
        if s["biz_names"]:
            g = g[g["biz_nm"].isin(s["biz_names"])]
        if not g.empty:
            g_recent, _ = _scope.split_months(g)
            gg = g[g["base_year_month"].isin(g_recent)].groupby("grid_500m")[["use_amt", "use_cnt"]].sum().sort_values("use_amt", ascending=False)
            tot = gg["use_amt"].sum()
            blocks.append(table(["격자", "카드 매출(백만원)", "결제 건수", "동네 안 비중"],
                                [[k, f'{r["use_amt"] / 1e6:,.1f}', _guard.mask_small(int(r["use_cnt"])) if r["use_cnt"] < _guard.K_MIN
                                  else f'{int(r["use_cnt"]):,}', f'{r["use_amt"] / tot:.0%}'] for k, r in gg.head(6).iterrows()],
                                title=f"{bjd} 안 500m 격자별 {biz_label} 매출", note="가게 주소를 넣으면 가게가 있는 격자를 표시합니다."))
    elif bjd:
        blocks.append(_ui.notice(f"{bjd} 은(는) 평가 자료가 없어 순위표만 보여 드립니다.", "warn"))
    blocks.append(table(["순위", "법정동", "점수", "등급", *AXES], rank_rows, title=f"법정동 입지 순위 ({biz_label})",
                        note="점수 = 6지표 백분위의 가중 평균"))
    r = s["raw"]
    sales = s.get("sales_disp") if s.get("sales_disp") is not None else r["상권 매출"]
    blocks.append(table(["법정동", "하루 활동 인구" if s.get("hub") else "낮 시간 활동 인구",
                         "동종 카드 매출(백만원, 2019)" if s.get("sales_disp") is not None else "카드 매출(백만원/년)", "동종 점포" if s.get("hub") else "영업 점포", "3년 생존율", "전년 대비"],
                        [[b, f'{r.loc[b, "수요"]:,.0f}' if pd.notna(r.loc[b, "수요"]) else "-", f'{sales[b] / 1e6:,.0f}' if pd.notna(sales[b]) else "-",
                          _guard.mask_small(int(s["store_cnt"][b])) if pd.notna(s["store_cnt"][b]) else "-",
                          f'{r.loc[b, "생존율"]:.0%}' if pd.notna(r.loc[b, "생존율"]) else "-", _ui.pct(r.loc[b, "성장성"])]
                         for b in order.index], title="지표 원자료"))
    tag = " [DUMMY]" if s["dummy"] else ""
    if s.get("hub"):
        evidence = [
            {"dataset": "읍면동 단위 내국인 유동인구 (제주데이터허브 API)", "period": s["period"], "filter": "하루 평균 방문 + 근무 인구(행정동)"},
            {"dataset": "제주특별자치도 상가(상권) 정보 · 음식점 목록(통합) (제주데이터허브)", "filter": f"업종={biz_label}, 법정동별 점포 · 개폐업",
             "export": _ui.EXPORT_NOTE},
            {"dataset": "관광지별 내 · 외국인 유입자 수 · VISIT JEJU 여행장소 (제주데이터허브)", "filter": "법정동 단위로 묶음"},
            {"dataset": "이용자 유형별 버스정류소 이용 인원 · 버스 정류소 기본 정보 (제주데이터허브)", "period": "최근 1년",
             "filter": "정류소 주소 → 법정동, 하루 평균 이용 인원"},
            {"dataset": "매쉬업 주제1 업종별 카드 매출과 매장수 (제주데이터허브)", "period": "2019", "filter": f"업종={biz_label}, 법정동별 카드 매출"},
        ] + ([{"dataset": "제주 지역별 소비 (관광빅데이터플랫폼 · BC카드)", "filter": "상권 매출, 행정동 · 대분류 업종"}]
             if _datasets.region_spend() is not None else [])
    else:
        evidence = [
            {"dataset": "카드 이용 현황(읍면동)_v02 · 카드 이용 현황(500m격자)" + tag, "period": s["period"], "filter": f"업종={biz_label}",
             "export": _ui.EXPORT_NOTE},
            {"dataset": "내국인 유동인구(읍면동)_v02" + tag, "filter": "9~22시 방문 + 근무 인구 시간 평균"},
            {"dataset": "상가(상권) 정보 · 개폐업 / 관광지별 유입자 수 / 버스 정류소별 이용 현황" + tag, "filter": "법정동 단위 정리본"},
        ]
    return ToolResult(
        llm=llm,
        ui=_ui.report(f'{bjd or "제주"} · {biz or "전체 업종"} 입지 평가', blocks, summary=f'{s["period"]} · 법정동 {n}곳 비교'),
        evidence=evidence,
        caveats=(["가상(더미) 데이터 기준 결과입니다."] if s["dummy"] else [])
        + ["점수는 비교한 법정동 안에서의 상대 위치입니다(절대 평가 아님).", "유동인구는 행정동 단위 자료를 법정동에 맞춰 썼습니다."],
        dummy=s["dummy"],
    )
