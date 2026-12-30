"""C1 트렌드 품목 — 메뉴 · 상품 매출의 전년 대비 증감과 최근 3개월 상승세로 뜨는 품목 Top10 을 찾고 적정 판매단가 범위를 낸다.

순서: 메뉴 시계열(매출 · 건수 · 단가) → 상승 탐지(전년 대비 + 최근 3개월) → 검색 트렌드 교차 확인 → 판매단가 범위
데이터: 외식업 포스 메뉴 매출(세분류) · 외식업 포스 메뉴 이용 현황(읍면동) · 온라인 카드 이용 현황(제주기업) · VISIT JEJU 검색어 트렌드
"""
import re

import numpy as np
import pandas as pd

from tools import _glance
from tools._base import ToolResult, table, tool
from tools import _datasets, _guard, _hubdata, _scope, _ui

ONLINE_WORDS = ("기념품", "선물", "특산", "온라인", "소품", "굿즈", "택배")


def _growth(s: pd.Series, a: list[str], b: list[str]) -> float | None:
    return _scope.pct_change(s.reindex(a).sum(), s.reindex(b).sum()) if b else None


def _search_growth() -> dict[str, float | None]:
    st = _datasets.search_trend()
    months = sorted(st["base_year_month"].unique())
    r3, y3 = months[-3:], months[-15:-12]
    piv = st.pivot_table(index="keyword", columns="base_year_month", values="search_idx", aggfunc="sum")
    return {k: _scope.pct_change(row.reindex(r3).sum(), row.reindex(y3).sum()) if len(y3) == 3 else None for k, row in piv.iterrows()}


def _season_index(row: pd.Series) -> pd.Series:
    """성장 추세를 걷어 낸 달별 지수 (평균 = 1). 추세 때문에 최근 달이 성수기로 잡히는 것을 막는다."""
    y = np.log(row.to_numpy(dtype=float) + 1)
    t = np.arange(len(y))
    resid = y - np.polyval(np.polyfit(t, y, 1), t) if len(y) >= 6 else y - y.mean()
    return pd.Series(np.exp(resid), index=row.index.str[4:6]).groupby(level=0).mean()


def _price(i: dict) -> str:
    if i.get("price_lo") and i.get("price_hi"):
        return f'{i["price_lo"]:,.0f}~{i["price_hi"]:,.0f}원'
    return f'착한가격 중앙 {i["good_price"]:,.0f}원' if i.get("good_price") else "-"


def _cross(sales_g: float | None, search_g: float | None) -> str:
    if search_g is None:
        return "검색 자료 없음"
    if search_g >= 10:
        return "검색도 상승" if (sales_g or 0) >= 5 else "검색만 상승"
    if search_g <= -10:
        return "검색은 하락"
    return "검색은 보합"


FOOD_MID = [  # 업종 말 → 업종별 성별 외식업 이용 정보(허브 1047)의 중분류
    (r"카페|커피|음료|디저트|빙수", "커피/음료"), (r"빵|베이커리|제과|케이크|케익|떡", "제과/제빵/떡/케익"),
    (r"고기|흑돼지|삼겹|갈비|돼지", "고기요리"), (r"횟집|회|일식|초밥|수산|해산물", "일식/수산물"), (r"중식|중국|짜장|짬뽕", "중식"),
    (r"양식|파스타|피자|레스토랑|스테이크", "양식"), (r"치킨|닭|오리", "닭/오리요리"), (r"분식|김밥|떡볶이", "분식"),
    (r"술집|주점|호프|이자카야|포차", "간이주점"), (r"버거|햄버거|패스트", "패스트푸드"), (r"뷔페|부페", "부페"),
    (r"한식|식당|밥|국밥|해장|국수|고기국수|백반", "한식"),
]


def food_flow(biz: str) -> dict:
    """외식 세부 업종 흐름 (허브 1047, 제주 전체): 최근 1년 매출 · 전년 대비 · 객단가 · 여성 비중"""
    fs = _hubdata.food_sex()
    mid = next((m for pat, m in FOOD_MID if re.search(pat, biz or "")), None)
    if fs.empty or not mid:
        return {}
    months = sorted(fs["ym"].unique())
    r12, p12 = months[-12:], months[-24:-12]
    sub = fs[fs["biz_mid_nm"] == mid]
    cur = sub[sub["ym"].isin(r12)].groupby("biz_small_nm")[["use_amt", "use_cnt"]].sum()
    pre = sub[sub["ym"].isin(p12)].groupby("biz_small_nm")["use_amt"].sum()
    fem = sub[sub["ym"].isin(r12) & (sub["sex"] == "여성")].groupby("biz_small_nm")["use_amt"].sum()
    rows = [{"name": n, "amt": float(r["use_amt"]), "yoy": _scope.pct_change(r["use_amt"], pre.get(n, 0)),
             "ticket": float(r["use_amt"] / r["use_cnt"]) if r["use_cnt"] else None,
             "female": float(fem.get(n, 0) / r["use_amt"] * 100) if r["use_amt"] else None}
            for n, r in cur[cur["use_cnt"] >= _guard.K_MIN].sort_values("use_amt", ascending=False).iterrows()]
    return {"mid": mid, "rows": rows, "period": _scope.period_text(r12)}


def trend_items(biz: str = "", bjd: str = "", category: str = "", top_n: int = 10) -> dict:
    """뜨는 품목 계산 본체. c3_product_concepts 도 이 결과를 쓴다."""
    bjd = _scope.find_bjd(bjd)
    top_n = max(3, min(int(top_n or 10), 20))
    if not category:
        category = "온라인 상품" if any(w in (biz or "") for w in ONLINE_WORDS) else "외식 메뉴"
    notes, used, hub_menu = [], [], False
    if category == "온라인 상품":
        df = _datasets.online_card_biz()
        if df.empty:                                       # 센터 전용 자료(반출 필요)라 공개 모드에는 없다 → 같은 모양의 가상 자료로 보여 준다
            df = pd.read_csv(_datasets.DATA_DIR / "dummy" / "online_card_jeju_biz_dummy.csv", dtype=str)
            for c in ("user_count", "usage_count", "usage_amount"):
                df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
            df["base_year_month"] = df["base_year_month"].astype(str).str[:6]
            df.attrs.update(is_dummy=True, source="dummy")
            notes.append("온라인 상품 판매 자료는 센터 PC 에서만 열리는 자료라, 여기서는 같은 모양의 가상 자료로 보여 드립니다.")
        g = df.groupby(["goods_small_type", "base_year_month"])[["usage_amount", "usage_count"]].sum().reset_index()
        g = g.rename(columns={"goods_small_type": "item", "usage_amount": "amt", "usage_count": "cnt"})
        g["sample"] = g["cnt"]
        groups = df.drop_duplicates("goods_small_type").set_index("goods_small_type")["goods_medium_type"].to_dict()
        dataset, sample_name = "온라인 카드 이용 현황(제주기업)", "결제 건수"
        used.append(df)
    else:
        df = _datasets.pos_menu_sub()
        pat = _datasets.menu_pattern(biz)
        if pat:
            sub = df[df["menu_large_nm"].str.contains(pat, na=False, regex=True)]
            if not sub.empty:
                df = sub
        elif (biz or "").strip():
            notes.append(f"'{biz}' 에 딱 맞는 메뉴 분류가 없어 전체 외식 메뉴에서 찾았습니다.")
        g = df.rename(columns={"menu_sub_nm": "item", "menu_sub_sale_amt": "amt", "menu_sub_use_cnt": "cnt",
                               "menu_sub_store_cnt": "sample"})[["item", "base_year_month", "amt", "cnt", "sample"]]
        groups = df.drop_duplicates("menu_sub_nm").set_index("menu_sub_nm")["menu_large_nm"].to_dict()
        hub_menu = _datasets.from_hub(df)
        dataset, sample_name = ("메뉴별 외식업 매출액 (제주데이터허브)", "표본 점포") if hub_menu else ("외식업 포스 메뉴 매출(세분류)", "표본 점포")
        used.append(_datasets.pos_menu_sub())

    months = sorted(g["base_year_month"].unique())
    r12, p12 = months[-12:], (months[-24:-12] if len(months) >= 24 else [])
    r3, y3 = months[-3:], (months[-15:-12] if len(months) >= 15 else [])
    amt = g.pivot_table(index="item", columns="base_year_month", values="amt", aggfunc="sum").fillna(0)
    cnt = g.pivot_table(index="item", columns="base_year_month", values="cnt", aggfunc="sum").fillna(0)
    smp = g.pivot_table(index="item", columns="base_year_month", values="sample", aggfunc="sum").fillna(0)
    search = _search_growth()
    used.append(_datasets.search_trend())

    # 동네 판매단가 범위 (외식 메뉴만): 법정동 → 권역 → 제주 전체
    price_unit, pme = "제주 전체", None
    if category == "외식 메뉴":
        pme = _datasets.pos_menu_emd()
        if _datasets.missing(pme):
            pme, price_unit = None, "-"
            notes.append("공개 데이터에는 메뉴별 판매단가가 없어 가격대는 비워 두었습니다.")
        else:
            pme = pme[pme["base_year_month"].isin(sorted(pme["base_year_month"].unique())[-12:])]
            pme, price_unit, step = _scope.widen(pme, bjd, lambda d: d["base_year_month"].nunique() >= 3, "bjd_nm")
            notes.append(_scope.widen_note(bjd, price_unit, step, "메뉴 판매단가"))
            used.append(_datasets.pos_menu_emd())

    items, dropped = [], 0
    for name in amt.index:
        sample = float(smp.loc[name].reindex(r12).mean()) if not hub_menu else None
        if sample is not None and sample < _guard.K_MIN:
            dropped += 1
            continue
        yoy, g3 = _growth(amt.loc[name], r12, p12), _growth(amt.loc[name], r3, y3)
        if yoy is None and g3 is None:
            continue
        score = ((yoy or 0) + (g3 if g3 is not None else (yoy or 0))) / 2
        n_cnt = float(cnt.loc[name].reindex(r12).sum())
        ticket = float(amt.loc[name].reindex(r12).sum() / n_cnt) if n_cnt > 0 else None
        lo = hi = None
        if pme is not None:
            up = pme[pme["menu_sub_nm"] == name]["unit_price"]
            if len(up) >= 3:
                lo, hi = float(up.quantile(0.25)), float(up.quantile(0.75))
        if lo is None and ticket:
            lo, hi = ticket * 0.9, ticket * 1.1
        by_month = _season_index(amt.loc[name])
        peak = int(by_month.idxmax())
        items.append({
            "item": name, "group": groups.get(name, ""), "yoy": yoy, "g3": g3, "score": score, "ticket": ticket,
            "price_lo": round(lo, -2) if lo else None, "price_hi": round(hi, -2) if hi else None, "sample": sample, "search_g": search.get(name),
            "cross": _cross(yoy, search.get(name)), "peak_month": peak,
            "seasonal": bool(by_month.max() / by_month.mean() >= 1.2),
            "momentum": "가속" if (g3 is not None and yoy is not None and g3 > yoy + 5) else
                        "둔화" if (g3 is not None and yoy is not None and g3 < yoy - 5) else "유지",
            "series": [float(v) for v in amt.loc[name].reindex(r12)],
        })
    if not items:
        raise _scope.ToolInputError("조건에 맞는 품목 자료가 없습니다.")
    pr = _datasets.price_ref()
    good = dict(zip(pr["item"], pd.to_numeric(pr["good_price"], errors="coerce"))) if not pr.empty else {}
    for i in items:   # 공개 데이터 모드: 판매단가가 없으면 착한가격업소 같은 분류 중앙값을 참고 가격으로
        g = good.get(i["item"])
        i["good_price"] = float(g) if g == g and g else None
    priced = [i for i in items if i["ticket"]]
    med = pd.Series({i["item"]: i["ticket"] for i in priced}, dtype=float)
    grp_med = med.groupby(pd.Series({i["item"]: i["group"] for i in priced}, dtype=str)).median() if priced else pd.Series(dtype=float)
    for i in items:
        if not i["ticket"]:
            i["price_level"] = f'착한가격업소 중앙 {i["good_price"]:,.0f}원 참고' if i.get("good_price") else "가격 자료 없음"
            continue
        r = i["ticket"] / grp_med[i["group"]] if grp_med.get(i["group"]) else 1
        i["price_level"] = "분류 평균보다 높음" if r > 1.15 else "분류 평균보다 낮음" if r < 0.85 else "분류 평균 수준"
    items.sort(key=lambda i: -i["score"])
    rising = [i for i in items if i["score"] > 0][:top_n]
    falling = sorted([i for i in items if i["score"] <= -5], key=lambda i: i["score"])[:5]
    buzz = [i for i in items if i["cross"] == "검색만 상승"][:5]
    if dropped:
        notes.append(f"{sample_name} 10 미만인 품목 {dropped}개는 제외했습니다.")
    rest = [i for i in items if i not in rising]
    relative = [] if rising else [i for i in sorted(rest, key=lambda i: -i["score"]) if i not in falling[:0]][:min(top_n, 5)]   # 다 줄었을 때: 덜 줄어든 순
    return {"category": category, "bjd": bjd, "biz": biz, "rising": rising, "relative": relative, "falling": falling, "buzz": buzz, "all": items,
            "months": r12, "period": _scope.period_text(r12), "price_unit": price_unit, "dataset": dataset,
            "sample_name": sample_name, "notes": [n for n in notes if n], "food": food_flow(biz) if category == "외식 메뉴" else {}, "dummy": _datasets.any_dummy(*used),
            "compare": "전년 같은 기간 대비" if p12 else "최근 3개월의 전년 동기 대비", "hub": hub_menu,
            "search_name": "VISIT JEJU 검색어 트렌드 (제주데이터허브)" if _datasets.from_hub(_datasets.search_trend()) else "VISIT JEJU 검색어 트렌드"}


@tool(
    name="c1_trend_items",
    title="트렌드 품목 탐지",
    description=(
        "메뉴 · 상품별 매출의 전년 대비 증감과 최근 3개월 상승세로 뜨는 품목 Top10 을 찾고, 검색 트렌드로 교차 확인한 뒤 "
        "적정 판매단가 범위를 낸다. '요즘 매출이 많이 나오는 품목은', '뜨는 메뉴 · 식는 메뉴' 질문에 사용한다. "
        "업종을 주면 그 업종에 맞는 메뉴 분류로 좁히고, 기념품 · 특산품은 온라인 상품 자료로 본다."
    ),
    params={
        "biz": {"type": "string", "description": "업종 (예: 카페, 한식, 횟집, 기념품). 비우면 전체 외식 메뉴"},
        "bjd": {"type": "string", "description": "법정동. 판매단가 범위를 동네 기준으로 낼 때 사용. 비우면 제주 전체"},
        "category": {"type": "string", "enum": ["외식 메뉴", "온라인 상품"], "description": "품목 종류. 비우면 업종으로 자동 판단"},
        "top_n": {"type": "integer", "description": "보여줄 품목 수 (기본 10)"},
    },
    required=[],
)
@_glance.adds(_glance.c1)   # 「한눈에」 탭: 숫자 타일 + 결론 카드 (_glance.py)
def run(biz: str = "", bjd: str = "", category: str = "", top_n: int = 10) -> ToolResult:
    try:
        t = trend_items(biz, bjd, category, top_n)
    except _scope.ToolInputError as e:
        return ToolResult(llm={"오류": str(e), "선택_가능": e.options[:60]}, ui=_ui.report("입력 확인", [_ui.notice(str(e), "warn")]))
    area = t["bjd"] or "제주 전체"
    food = t["food"]
    shown, label = (t["rising"], "뜨는 품목") if t["rising"] else (t["relative"], "상대적으로 덜 줄어든 품목")
    risers = [x for x in (food.get("rows") or []) if x["yoy"] is not None and x["yoy"] > 0][:6] if not t["rising"] else []
    hide_group = all(i["group"] == i["item"] or not i["group"] for i in shown)
    hide_price = all(_price(i) == "-" for i in shown)
    hide_sample = all(i["sample"] is None for i in shown)
    head = ["순위", "품목"] + ([] if hide_group else ["분류"]) + ["전년 대비", "최근 3개월", "상승세", "검색 교차"] + ([] if hide_price else [f'판매단가 범위 ({t["price_unit"]})' if t["price_unit"] != "-" else "참고 가격"]) \
        + ([] if hide_sample else [t["sample_name"]])
    rows = [[n, i["item"]] + ([] if hide_group else [i["group"]]) + [_ui.pct(i["yoy"]), _ui.pct(i["g3"]), i["momentum"], i["cross"]]
            + ([] if hide_price else [_price(i)]) + ([] if hide_sample else [f'{i["sample"]:,.0f}' if i["sample"] is not None else "-"])
            for n, i in enumerate(shown, start=1)]
    notes = list(t["notes"])
    if not t["rising"]:
        notes.append("메뉴 분류는 모두 줄어 「뜨는 품목」이 없습니다. 아래는 덜 줄어든 순서이고, 세부 업종 중 늘어난 곳은 따로 보여 드립니다.")
    blocks = [
        _ui.notice(" ".join(dict.fromkeys(n for n in notes if n)), "info"),
        _ui.bars(f"{label} Top{len(shown)} (매출 {t['compare']})", [
            {"label": i["item"], "value": i["yoy"] if i["yoy"] is not None else i["g3"],
             "display": _ui.pct(i["yoy"] if i["yoy"] is not None else i["g3"]), "tone": "good" if i["cross"] == "검색도 상승" else ""}
            for i in shown], note="진한 막대 = 검색 트렌드로도 상승이 확인된 품목") if shown else None,
        _ui.bars(f"뜨는 세부 업종 ({food['mid']}, 전년 대비)", [{"label": x["name"], "value": x["yoy"], "display": _ui.pct(x["yoy"]), "tone": "good"} for x in risers],
                 note="업종별 성별 외식업 이용 정보(허브) · 메뉴 분류가 모두 줄었을 때 늘어난 세부 업종을 보여 줍니다") if risers else None,
        _ui.lines("상위 3개 품목 월별 매출 흐름 (첫 달 = 100)", [m[4:] + "월" for m in t["months"]], [
            {"label": i["item"], "points": [round(v / i["series"][0] * 100, 1) if i["series"][0] else 0 for v in i["series"]]}
            for i in shown[:3]]) if shown else None,
        table(head, rows, title="상세", note="판매단가 범위 = 최근 12개월 판매단가의 가운데 50% 구간") if rows else None,
    ]
    if food:
        blocks.append(table(["세부 업종", "매출(백만원)", "전년 대비", "객단가(원)", "여성 비중"],
                            [[x["name"], f'{x["amt"] / 1e6:,.0f}', _ui.pct(x["yoy"]), f'{x["ticket"]:,.0f}' if x["ticket"] else "-",
                              f'{x["female"]:.0f}%' if x["female"] is not None else "-"] for x in food["rows"][:12]],
                            title=f'{food["mid"]} 세부 업종 흐름 (제주 전체, {food["period"]})',
                            note="업종별 성별 외식업 이용 정보(허브) · 객단가 = 이용금액 ÷ 이용건수 · 이용건수 10 미만 업종은 뺐습니다."))
    if t["falling"]:
        blocks.append(table(["품목", "분류", "전년 대비", "최근 3개월"],
                            [[i["item"], i["group"], _ui.pct(i["yoy"]), _ui.pct(i["g3"])] for i in t["falling"]], title="식는 품목"))
    return ToolResult(
        llm={"지역": area, "업종": biz or "전체", "품목_종류": t["category"], "기간": t["period"], "비교_기준": t["compare"],
             "뜨는_품목": [{"순위": n, "품목": i["item"], "분류": i["group"], "성장": _guard.growth_label(i["yoy"] if i["yoy"] is not None else i["g3"]),
                         "최근_상승세": i["momentum"], "검색_교차": i["cross"], "가격_수준": i["price_level"],
                         "잘_팔리는_달": f'{i["peak_month"]}월' if i["seasonal"] else "계절 영향 작음"}
                        for n, i in enumerate(t["rising"], start=1)],
             **({"안내": "뜨는 품목 없음(메뉴 분류 모두 전년보다 감소). 덜 줄어든 순서만 참고",
                 "덜_줄어든_품목": [{"품목": i["item"], "변화": _guard.growth_label(i["yoy"] if i["yoy"] is not None else i["g3"])} for i in t["relative"]],
                 "늘어난_세부_업종": [x["name"] for x in risers]} if not t["rising"] else {}),
             "식는_품목": [i["item"] for i in t["falling"]],
             "검색만_뜨는_품목": [i["item"] for i in t["buzz"]],
             **({"세부_업종_흐름": [{"업종": x["name"], "성장": _guard.growth_label(x["yoy"]),
                                  "주_고객": "여성" if (x["female"] or 0) >= 55 else "남성" if (x["female"] or 100) <= 45 else "고른 편"}
                                 for x in food["rows"][:6]]} if food else {})},
        ui=_ui.report(f'{area} · {biz or "전체"} 트렌드 품목', blocks, summary=f'{t["period"]} · {t["category"]}'),
        evidence=[{"dataset": t["dataset"] + (" [DUMMY]" if t["dummy"] else ""), "period": t["period"], "filter": f'업종={biz or "전체"}',
                   "rows": f'품목 {len(t["all"])}개', "export": _ui.EXPORT_NOTE},
                  {"dataset": t["search_name"] + (" [DUMMY]" if t["dummy"] else ""), "filter": "최근 3개월의 전년 동기 대비"}]
        + ([{"dataset": "외식업 포스 메뉴 이용 현황(읍면동)" + (" [DUMMY]" if t["dummy"] else ""), "filter": f'판매단가, 지역={t["price_unit"]}'}]
           if t["category"] == "외식 메뉴" and t["price_unit"] != "-" else [])
        + ([{"dataset": "제주특별자치도 제주시_착한가격업소 조회 서비스 (공공데이터포털)", "filter": "판매단가 대신 같은 분류 가격 중앙값 참고"}]
           if any(i.get("good_price") and not i.get("price_lo") for i in t["rising"] + t["falling"]) else [])
        + ([{"dataset": "업종별 성별 외식업 이용 정보 (제주데이터허브)", "period": food["period"], "filter": f'중분류={food["mid"]}'}] if food else []),
        caveats=(["가상(더미) 데이터 기준 결과입니다."] if t["dummy"] else [])
        + (["제주 전체 · 메뉴 대분류 단위 매출이라 개별 메뉴와 동네 판매단가는 나오지 않습니다."] if t["hub"]
           else ["POS 표본 점포 기준이라 전체 시장과 다를 수 있습니다."]) + ["계절 품목은 전년 같은 달과 견줘 판단했습니다."],
        dummy=t["dummy"],
    )
