"""C3 신메뉴 · 상품 방향 — 트렌드 × 우리 강점 × 타깃 고객 × 가격대를 조합해 상품 콘셉트 3안(가격 · 타깃 · 출시 시기 · 근거)을 낸다.

순서: C1 뜨는 품목 · C2 우리 업종 위치 → 타깃 고객층(카드) → 강점(리뷰 키워드) 맞추기 → 가격대(판매단가 · 착한가격) → 콘셉트 3안
데이터: C1 · C2 결과 · 카드 이용 현황(읍면동)_v02 · 음식점 리뷰 분석 · 물가 · 착한가격업소
콘셉트 이름과 소개 문장은 LLM 이 다듬는다. 이 툴은 조합 · 근거 · 가격 계산까지만 한다.
"""
import re

from tools import _glance
from tools._base import ToolResult, table, tool
from tools import _datasets, _guard, _scope, _ui
from tools import c1_trend_items as c1
from tools import c2_industry_ranking as c2

FOREIGN = ("중국", "일본", "동남아", "기타외국")


def _segments(biz: str, bjd: str) -> dict:
    """업종 × 동네의 고객층: 가장 큰 층 · 가장 빨리 크는 층 · 비수기 달"""
    emd = _datasets.card_usage_emd()
    df = emd[emd["biz_nm"].str.contains(_datasets.biz_pattern(biz), na=False, regex=True)] if (biz or "").strip() else emd
    if df.empty:
        df = emd
    df, unit, step = _scope.widen(df, bjd, lambda d: d["use_cnt"].sum() >= 100)
    has_age = df["age"].notna().any()   # 허브 공개판은 연령이 없어 성별 × 고객 구분으로만 나눈다
    df = df[(df["user_type"] != "법인") & (df["age"].notna() if has_age else True) & df["sex"].isin(["남성", "여성"])]
    who = df["user_type"].map(lambda u: "도민" if u == "제주도민" else "외국인 관광객" if u in FOREIGN else "내국인 관광객")
    df = df.assign(seg=(df["age"].astype(str) + "대 " if has_age else "") + df["sex"] + " " + who, who=who)
    recent, prev = _scope.split_months(df)
    cur = df[df["base_year_month"].isin(recent)].groupby("seg")["use_amt"].sum()
    pre = df[df["base_year_month"].isin(prev)].groupby("seg")["use_amt"].sum() if prev else None
    share = (cur / cur.sum()).sort_values(ascending=False)
    grow = {}
    if pre is not None:
        grow = {s: _scope.pct_change(cur[s], pre.get(s, 0)) for s in share.index if share[s] >= 0.03}
        grow = {s: g for s, g in grow.items() if g is not None}
    fastest = max(grow, key=grow.get) if grow else share.index[0]
    locals_ = share[[s for s in share.index if s.endswith("도민")]]
    monthly = df[df["base_year_month"].isin(recent)].groupby(df["base_year_month"].str[4:6])["use_amt"].sum()
    idx = monthly / monthly.mean() * 100
    tour_share = float(df[df["base_year_month"].isin(recent) & (df["who"] != "도민")]["use_amt"].sum() / cur.sum()) if cur.sum() else 0
    return {"top": share.index[0], "top_share": float(share.iloc[0]), "fastest": fastest, "fastest_g": grow.get(fastest),
            "local": locals_.index[0] if len(locals_) else "도민", "unit": unit, "note": _scope.widen_note(bjd, unit, step, "카드 결제"),
            "low_months": [int(m) for m in idx[idx <= 90].index], "peak_months": [int(m) for m in idx[idx >= 112].index],
            "tour_share": tour_share, "period": _scope.period_text(recent), "dummy": emd.attrs.get("is_dummy", False)}


def _strengths(biz: str, strengths: str) -> dict:
    rk = _datasets.review_keywords()
    tag = _datasets.review_tag(biz)
    kw = rk[rk["biz_tag"] == tag].sort_values("mention_share", ascending=False)
    good, bad = kw[kw["sentiment"] == "긍정"], kw[kw["sentiment"] == "부정"]
    tokens = [t.strip() for t in re.split(r"[,·/、\n]+", strengths or "") if len(t.strip()) >= 2]
    matched = [k for k in good["keyword"] if any(t in k or k in t or any(w in t for w in k.split()) for t in tokens)]
    return {"tag": tag, "mine": tokens, "matched": matched, "wanted": list(good["keyword"].head(4)),
            "pain": list(bad["keyword"].head(3)), "rows": [[r.keyword, f"{r.mention_share:.0f}%", r.sentiment] for r in kw.itertuples()],
            "dummy": rk.attrs.get("is_dummy", False)}


def _launch(item: dict, low_months: list[int]) -> tuple[str, str]:
    if item["seasonal"]:
        start = (item["peak_month"] - 3) % 12 + 1
        return f"{start}월 출시", f'{item["peak_month"]}월에 가장 잘 팔리는 품목이라 두 달 앞서 낸다'
    if low_months:
        return "바로 출시", f'계절을 덜 타는 품목이라 비수기({", ".join(f"{m}월" for m in low_months[:3])}) 전에 자리 잡게 한다'
    return "바로 출시", "계절을 덜 타는 품목"


@tool(
    name="c3_product_concepts",
    title="신메뉴 · 상품 방향",
    description=(
        "뜨는 품목(c1) × 우리 가게 강점 × 타깃 고객층 × 가격대를 조합해 신메뉴 · 신상품 콘셉트 3안(가격대 · 타깃 · 출시 시기 · 근거)을 낸다. "
        "'무엇을 새로 팔면 좋을까', '신메뉴 추천' 질문에 사용한다. 안에서 트렌드와 업종 순위를 다시 계산하므로 c1 · c2 를 먼저 부르지 않아도 된다. "
        "돌려받은 조합을 바탕으로 콘셉트 이름과 소개 문장을 지어 준다."
    ),
    params={
        "biz": {"type": "string", "description": "우리 가게 업종 (예: 카페, 한식, 횟집, 기념품)"},
        "bjd": {"type": "string", "description": "가게가 있는 법정동 (예: 애월읍). 비우면 제주 전체"},
        "strengths": {"type": "string", "description": "우리 가게 강점. 쉼표로 구분 (예: 바다 전망, 직접 로스팅, 제주 재료)"},
        "menus": {"type": "string", "description": "지금 파는 주요 메뉴 · 상품. 쉼표로 구분. 이미 파는 품목은 후보에서 뺀다"},
        "target": {"type": "string", "enum": ["자동", "관광객", "도민"], "description": "주로 노리는 손님 (기본 자동: 데이터로 판단)"},
        "price": {"type": "number", "description": "지금 주력 상품 가격(원). 주면 새 상품 가격대와 견준다"},
    },
    required=["biz"],
)
@_glance.tints("c3")   # 강조 색 (_glance.TINTS)
def run(biz: str = "", bjd: str = "", strengths: str = "", menus: str = "", target: str = "자동", price: float = 0) -> ToolResult:
    try:
        bjd = _scope.find_bjd(bjd)
        t = c1.trend_items(biz, bjd, "", 20)
        r = c2.ranking(bjd, 12, "전체", 10, biz)
    except _scope.ToolInputError as e:
        return ToolResult(llm={"오류": str(e), "선택_가능": e.options[:60]}, ui=_ui.report("입력 확인", [_ui.notice(str(e), "warn")]))
    seg = _segments(biz, bjd)
    st = _strengths(biz, strengths)
    pr = _datasets.price_ref().set_index("item")
    have = [m.strip().replace(" ", "") for m in re.split(r"[,·/、\n]+", menus or "") if len(m.strip()) >= 2]
    pool = [i for i in (t["rising"] or t.get("relative") or []) if not any(h in i["item"] or i["item"] in h for h in have)]
    if len(pool) < 3:
        pool += [i for i in t["all"] if i not in pool and not any(h in i["item"] for h in have)]
    if not pool:
        return ToolResult(llm={"오류": "추천할 품목 후보가 없음"}, ui=_ui.report("결과 없음", [_ui.notice("추천할 품목 후보가 없습니다.", "warn")]))

    # 3안 고르기: ① 가장 빨리 크는 품목 ② 검색으로도 확인된 다른 분류 품목 ③ 비수기에 강하거나 값이 낮은 품목
    first = pool[0]
    rest = [i for i in pool if i is not first]
    second = next((i for i in rest if i["cross"] == "검색도 상승" and i["group"] != first["group"]),
                  next((i for i in rest if i["cross"] == "검색도 상승"), rest[0] if rest else first))
    rest2 = [i for i in rest if i is not second]
    third = next((i for i in rest2 if i["seasonal"] and i["peak_month"] in seg["low_months"]),
                 min(rest2, key=lambda i: i["price_lo"] or 0) if rest2 else second)
    want_tour = target == "관광객" or (target == "자동" and seg["tour_share"] >= 0.5)
    main_target = seg["top"] if target == "자동" else (seg["local"] if target == "도민" else
                                                       next((s for s in [seg["top"], seg["fastest"]] if "관광객" in s), "내국인 관광객"))
    first_why = (f'{t["compare"]} 상승 폭이 가장 큰 품목' if first["score"] > 0 else
                 "후보가 모두 하락세라 그중 하락 폭이 가장 작은 품목")
    plans = [
        ("1안 · 주력 강화", first, main_target, 0.5, first_why),
        ("2안 · 새 손님 넓히기", second, seg["fastest"] if target == "자동" else main_target, 0.85,
         "검색 관심도 함께 오르는 품목" if second["cross"] == "검색도 상승" else "상승 품목 중 분류가 다른 품목"),
        ("3안 · 비수기 · 실속", third, seg["local"] if target != "관광객" else main_target, 0.15,
         "비수기에 잘 팔리는 품목" if third["seasonal"] and third["peak_month"] in seg["low_months"] else "가격 부담이 낮은 품목"),
    ]
    edge = next(iter(st["matched"] or st["mine"] or st["wanted"]), "-")
    concepts = []
    for tag, item, who, pos, why in plans:
        lo, hi = item["price_lo"], item["price_hi"]
        price_pt = round(lo + (hi - lo) * pos, -2) if lo and hi else None
        good = float(pr.loc[item["item"], "good_price"]) if item["item"] in pr.index else None
        when, when_why = _launch(item, seg["low_months"])
        basis = [why, f'매출 {_ui.pct(item["yoy"] if item["yoy"] is not None else item["g3"])} · 최근 3개월 {item["momentum"]} · {item["cross"]}',
                 f'타깃 근거: {seg["unit"]} {biz} 결제에서 {"가장 큰 층" if who == seg["top"] else "가장 빨리 크는 층" if who == seg["fastest"] else "도민 주력 층"}',
                 when_why]
        if price_pt is None and item.get("good_price"):
            good = item["good_price"]
            basis.append(f"판매단가 자료가 없어 제주시 착한가격업소의 같은 분류 중앙값 {good:,.0f}원을 가격 하한 참고로 삼음")
        elif good and pos < 0.3:
            basis.append(f"착한가격업소 평균 {good:,.0f}원을 가격 하한 참고로 삼음")
        concepts.append({"tag": tag, "item": item, "target": who, "price": price_pt, "lo": lo, "hi": hi, "when": when, "edge": edge,
                         "basis": basis, "good": good,
                         "level": ("상권 판매단가 범위의 " + ("위쪽" if pos > 0.7 else "아래쪽" if pos < 0.3 else "가운데")) if price_pt
                         else "착한가격업소 중앙값 참고" if good else "가격 자료 없음"})

    dummy = t["dummy"] or r["dummy"] or seg["dummy"] or st["dummy"]
    area = bjd or "제주 전체"
    mine = r["mine"]
    blocks = [
        _ui.notice(" ".join(n for n in [*t["notes"], seg["note"]] if n), "info"),
        _ui.stats([
            _ui.stat("우리 업종 흐름", mine["flow"] if mine else "-", "", f'매출 {mine["rank"]}위 / {r["n_biz"]}개' if mine else "업종 순위 자료 없음"),
            _ui.stat("가장 큰 고객층", seg["top"], "", f'매출의 {seg["top_share"]:.0%}'),
            _ui.stat("가장 빨리 크는 층", seg["fastest"], "", _ui.pct(seg["fastest_g"]) if seg["fastest_g"] is not None else ""),
            _ui.stat("살릴 강점", edge, "", "입력한 강점과 리뷰 키워드가 맞음" if st["matched"] else "리뷰에서 손님이 중시하는 점" if not st["mine"] else "입력한 강점"),
        ]),
        _ui.cards("상품 콘셉트 3안", [
            {"tag": c["tag"], "title": c["item"]["item"], "lines": c["basis"],
             "meta": [["가격", f'{c["price"]:,.0f}원 ({c["lo"]:,.0f}~{c["hi"]:,.0f}원)' if c["price"] else
                               f'착한가격업소 중앙 {c["good"]:,.0f}원 참고' if c["good"] else "가격 자료 없음"], ["타깃", c["target"]], ["출시", c["when"]],
                      ["살릴 강점", c["edge"]]], "tone": "good" if n == 0 else ""} for n, c in enumerate(concepts)],
            note="이름 · 소개 문장은 AI 도우미에게 물어보면 다듬어 드려요."),
        table(["키워드", "언급 비중", "긍부정"], st["rows"], title=f'손님 리뷰 키워드 ({st["tag"]})',
              note=f'손님이 아쉬워하는 점: {" · ".join(st["pain"])}' if st["pain"] else "") if st["rows"] else None,
        table(["품목", "분류", "전년 대비", "최근 3개월", "검색 교차", "판매단가 범위"],
              [[i["item"], i["group"], _ui.pct(i["yoy"]), _ui.pct(i["g3"]), i["cross"], c1._price(i)]
               for i in pool[:8]], title="후보 품목"),
    ]
    if price and price > 0 and all(c["price"] for c in concepts):
        avg = sum(c["price"] for c in concepts) / len(concepts)
        blocks.insert(2, _ui.notice(f"지금 주력 가격 {price:,.0f}원 대비 3안 평균 {avg:,.0f}원 "
                                    f'({"높음 → 객단가를 끌어올리는 구성" if avg > price * 1.1 else "낮음 → 곁들임 · 추가 구매용 구성" if avg < price * 0.9 else "비슷함"})', "info"))
    return ToolResult(
        llm={"지역": area, "업종": biz, "기간": t["period"],
             "우리_업종_흐름": mine["flow"] if mine else "알 수 없음",
             "고객층": {"가장_큰_층": seg["top"], "가장_빨리_크는_층": seg["fastest"], "관광객_의존도": _guard.level(seg["tour_share"] * 100, 30, 60),
                     "비수기_달": [f"{m}월" for m in seg["low_months"]]},
             "강점": {"입력한_강점": st["mine"], "리뷰와_맞는_강점": st["matched"], "손님이_중시하는_점": st["wanted"], "손님이_아쉬워하는_점": st["pain"]},
             "콘셉트_3안": [{"구분": c["tag"], "품목": c["item"]["item"], "분류": c["item"]["group"], "타깃": c["target"], "가격_위치": c["level"],
                         "출시": c["when"], "살릴_강점": c["edge"], "성장": _guard.growth_label(c["item"]["yoy"] if c["item"]["yoy"] is not None else c["item"]["g3"]),
                         "검색_교차": c["item"]["cross"], "근거": [c["basis"][0], c["basis"][3]]} for c in concepts],
             "안내": "가격은 화면 카드에 표시됨. 콘셉트마다 이름과 한 줄 소개를 지어 줄 것"},
        ui=_ui.report(f"{area} · {biz} 신메뉴 · 상품 방향", blocks, summary=f'{t["period"]} · {t["category"]}'),
        evidence=[{"dataset": t["dataset"] + (" [DUMMY]" if dummy else ""), "period": t["period"], "filter": f"업종={biz}", "export": _ui.EXPORT_NOTE},
                  {"dataset": ("업종별 성별 카드 이용 정보 (제주데이터허브)" if _datasets.from_hub(_datasets.card_usage_emd()) else
                               "카드 이용 현황(읍면동)_v02") + (" [DUMMY]" if dummy else ""), "period": seg["period"], "filter": f'지역={seg["unit"]}, 고객층',
                   "export": _ui.EXPORT_NOTE},
                  {"dataset": ("VISIT JEJU 검색어 트렌드 (제주데이터허브)" if st["rows"] == [] else
                               "음식점 리뷰 분석 · 물가 · 착한가격업소 · VISIT JEJU 검색어 트렌드") + (" [DUMMY]" if dummy else ""), "filter": f'업종 태그={st["tag"]}'}]
        + ([{"dataset": "제주특별자치도 제주시_착한가격업소 조회 서비스 (공공데이터포털)", "filter": "같은 메뉴 분류의 가격 중앙값 (가격 참고)"}]
           if any(c["price"] is None and c["good"] for c in concepts) else []),
        caveats=(["가상(더미) 데이터 기준 결과입니다."] if dummy else [])
        + ["콘셉트는 데이터 조합으로 낸 방향이며 원가 · 조리 여건은 따로 따져야 합니다."],
        dummy=dummy,
    )
