"""C2 업종 인기 순위 — 법정동(또는 권역 · 제주 전체)의 업종별 매출 · 성장률 · 객단가 순위와 개 · 폐업 흐름으로 뜨는/지는 업종을 가른다.

데이터: 카드 이용 현황(읍면동)_v02 (센터 1-08) · 상가(상권) 정보 · 개폐업 정리본
LLM 에게는 순위 · 라벨만, 상세 수치는 화면에만.
"""
import math
import re

from tools import _glance
from tools._base import ToolResult, table, tool
from tools import _datasets, _guard, _hubdata, _scope, _ui


def _flow(growth: float | None, net: float | None) -> str:
    """성장률 + 점포 순증감 → 업종 흐름"""
    if growth is None:
        return "판단 보류"
    up, down = growth >= 5, growth <= -5
    more, less = (net or 0) > 0, (net or 0) < 0
    if up and not less:
        return "뜨는 업종"
    if up and less:
        return "재편 중(살아남은 곳에 몰림)"
    if down and more:
        return "과열(점포만 늘어남)"
    if down:
        return "지는 업종"
    return "과열 주의" if more and growth < 2 else "안정"


def local_ranking(bjd: str, customer: str = "전체") -> list[dict]:
    """공개 카드가 제주 전체 단위일 때: 그 법정동의 업종 순위 (허브 매쉬업 주제1, 2019년 · 2018년 대비)"""
    lc = _hubdata.card_local()
    if not bjd or lc.empty or not (lc["bjd"] == bjd).any():
        return []
    sub = lc[lc["bjd"] == bjd]
    sub = sub[sub["tour_type"] == "관광객"] if customer == "관광객" else sub[sub["tour_type"] == "도민"] if customer == "도민" else sub
    y = sub.groupby([sub["base_year_month"].str[:4], "biz_nm"])["use_amt"].sum().unstack(0)
    if "2019" not in y.columns:
        return []
    tour = sub[(sub["base_year_month"].str[:4] == "2019") & (sub["tour_type"] == "관광객")].groupby("biz_nm")["use_amt"].sum()
    out = []
    for i, (biz, amt) in enumerate(y["2019"].dropna().sort_values(ascending=False).items(), start=1):
        prev = y["2018"].get(biz) if "2018" in y.columns else None
        out.append({"rank": i, "biz": biz, "amt": float(amt), "growth": _scope.pct_change(amt, prev or 0),
                    "tour_share": float(tour.get(biz, 0) / amt * 100) if amt else None})
    return out


def ranking(bjd: str = "", months: int = 12, customer: str = "전체", top_n: int = 10, my_biz: str = "") -> dict:
    """업종 순위 계산 본체. c3_product_concepts 도 이 결과를 쓴다."""
    df = _datasets.card_usage_emd()
    bjd = _scope.find_bjd(bjd)
    months = max(1, min(int(months or 12), 12))
    top_n = max(1, min(int(top_n or 10), 42))
    sub, unit, step = _scope.widen(df, bjd, lambda d: d["use_cnt"].sum() >= 100)
    scope_bjds = sorted(sub["bjd"].unique())
    if customer == "관광객":
        sub = sub[sub["user_type"] != "제주도민"]
    elif customer == "도민":
        sub = sub[sub["user_type"] == "제주도민"]
    recent, prev = _scope.split_months(sub, months)
    cur = sub[sub["base_year_month"].isin(recent)].groupby("biz_nm")[["use_amt", "use_cnt"]].sum()
    cur = cur[cur["use_amt"] > 0].sort_values("use_amt", ascending=False)
    pre = sub[sub["base_year_month"].isin(prev)].groupby("biz_nm")["use_amt"].sum() if prev else None
    tour = sub[sub["base_year_month"].isin(recent) & (sub["user_type"] != "제주도민")].groupby("biz_nm")["use_amt"].sum()

    oc = _datasets.biz_open_close()
    in_scope = oc["bjd"].isin(scope_bjds) if unit != "제주 전체" else oc["bjd"].notna()   # 제주 전체면 모든 동네
    oc = oc[in_scope & (oc["year"] == oc["year"].max())].groupby("biz_nm")[["open_cnt", "close_cnt", "active_cnt"]].sum()

    cur["ticket"] = cur["use_amt"] / cur["use_cnt"].where(cur["use_cnt"] > 0)
    ticket_rank = cur["ticket"].rank(ascending=False, method="min")
    growth = {b: (_scope.pct_change(r["use_amt"], pre.get(b, 0)) if pre is not None else None) for b, r in cur.iterrows()}
    g_sorted = sorted([b for b in growth if growth[b] is not None], key=lambda b: -growth[b])
    growth_rank = {b: i for i, b in enumerate(g_sorted, start=1)}

    my_pat = _datasets.biz_pattern(my_biz) if (my_biz or "").strip() else None
    items = []
    for i, (biz, r) in enumerate(cur.iterrows(), start=1):
        net = float(oc.loc[biz, "open_cnt"] - oc.loc[biz, "close_cnt"]) if biz in oc.index else None
        items.append({
            "rank": i, "biz": biz, "amt": float(r["use_amt"]), "cnt": float(r["use_cnt"]), "ticket": float(r["ticket"]),
            "ticket_rank": int(ticket_rank[biz]) if not math.isnan(ticket_rank[biz]) else None, "growth": growth[biz],
            "growth_rank": growth_rank.get(biz), "tour_share": float(tour.get(biz, 0) / r["use_amt"] * 100) if r["use_amt"] else math.nan,
            "open": float(oc.loc[biz, "open_cnt"]) if biz in oc.index else None,
            "close": float(oc.loc[biz, "close_cnt"]) if biz in oc.index else None, "net": net, "flow": _flow(growth[biz], net),
            "mine": bool(my_pat and re.search(my_pat, biz)),
        })
    shown = items[:top_n] + [x for x in items[top_n:] if x["mine"]]
    local = local_ranking(bjd, customer) if bjd and not _datasets.area_card(df) else []
    return {"bjd": bjd, "unit": unit, "note": _scope.widen_note(bjd, unit, step, "카드 결제"), "customer": customer, "local": local,
            "period": _scope.period_text(recent), "has_prev": bool(prev), "items": items, "shown": shown, "rows": int(len(sub)),
            "mine": next((x for x in items if x["mine"]), None), "n_biz": len(items),
            "dummy": _datasets.any_dummy(df, _datasets.biz_open_close())}


@tool(
    name="c2_industry_ranking",
    title="업종 인기 순위",
    description=(
        "법정동(또는 제주 전체)의 업종별 카드 매출 · 성장률 · 객단가 순위, 관광객 의존도, 개 · 폐업 흐름으로 뜨는 업종과 지는 업종을 가른다. "
        "'같은 업종의 현재 인기 순위는', '우리 동네에서 잘 되는 업종', '뜨는 업종 · 지는 업종' 질문에 사용한다. "
        "my_biz 를 주면 우리 업종의 위치를 함께 표시한다. 순위와 수준 라벨을 돌려주며 상세 수치는 화면에만 표시된다."
    ),
    params={
        "bjd": {"type": "string", "description": "법정동 이름 (예: 노형동, 애월읍). 비우면 제주 전체"},
        "months": {"type": "integer", "description": "최근 몇 개월을 볼지 (기본 12, 최대 12)"},
        "customer": {"type": "string", "enum": ["전체", "관광객", "도민"], "description": "고객 구분 (기본 전체)"},
        "top_n": {"type": "integer", "description": "보여줄 업종 수 (기본 10)"},
        "my_biz": {"type": "string", "description": "우리 가게 업종 (예: 카페). 주면 순위표에서 우리 업종 위치를 표시"},
    },
    required=[],
)
@_glance.adds(_glance.c2)   # 「한눈에」 탭: 숫자 타일 + 결론 카드 (_glance.py)
def run(bjd: str = "", months: int = 12, customer: str = "전체", top_n: int = 10, my_biz: str = "") -> ToolResult:
    try:
        r = ranking(bjd, months, customer, top_n, my_biz)
    except _scope.ToolInputError as e:
        return ToolResult(llm={"오류": str(e), "선택_가능한_법정동": e.options[:80]},
                          ui=_ui.report("입력 확인", [_ui.notice(str(e), "warn")]))
    area = r["bjd"] or "제주 전체"
    dummy = r["dummy"]
    rows = [[x["rank"], ("★ " if x["mine"] else "") + x["biz"], f'{x["amt"] / 1e6:,.1f}',
             f'{int(x["cnt"]):,}' if x["cnt"] >= _guard.K_MIN else "<10", f'{x["ticket"]:,.0f}',
             x["ticket_rank"] or "-", _ui.pct(x["growth"]), x["growth_rank"] or "-", f'{x["tour_share"]:.0f}%',
             "-" if x["net"] is None else f'{x["net"]:+.0f}', x["flow"]] for x in r["shown"]]
    top = r["shown"]
    blocks = [_ui.notice(r["note"], "info")]
    mine = r["mine"]
    if mine:
        blocks.append(_ui.stats([
            _ui.stat("우리 업종 매출 순위", f'{mine["rank"]}', f'위 / {r["n_biz"]}개', mine["biz"]),
            _ui.stat("성장률 순위", f'{mine["growth_rank"] or "-"}', "위", _ui.pct(mine["growth"]),
                     "good" if (mine["growth"] or 0) >= 5 else "warn" if (mine["growth"] or 0) <= -5 else ""),
            _ui.stat("객단가 순위", f'{mine["ticket_rank"] or "-"}', "위", f'{mine["ticket"]:,.0f}원'),
            _ui.stat("업종 흐름", mine["flow"], "", "성장률 + 점포 증감"),
        ]))
    blocks += [
        _ui.bars("업종별 카드 매출 (백만원)", [
            {"label": x["biz"], "value": x["amt"] / 1e6, "display": f'{x["amt"] / 1e6:,.0f}', "tone": "good" if x["mine"] else ""}
            for x in top]),
        _ui.bars("업종별 성장률 (직전 같은 기간 대비)", [
            {"label": x["biz"], "value": x["growth"], "display": _ui.pct(x["growth"]), "tone": "good" if x["mine"] else ""}
            for x in sorted([x for x in top if x["growth"] is not None], key=lambda x: -x["growth"])]) if r["has_prev"] else None,
        table(["순위", "업종", "매출(백만원)", "결제 건수", "객단가(원)", "객단가 순위", "성장률", "성장 순위", "관광객 비중", "점포 순증", "흐름"],
              rows, title=f"{r['unit']} 업종 인기 순위 ({r['period']}, 고객: {r['customer']})",
              note="성장률: 직전 같은 길이 기간 대비 · 점포 순증 = 최근 1년 개업 − 폐업 · 10 미만 값은 <10 으로 가림 · ★ 우리 업종"),
    ]
    my_pat = _datasets.biz_pattern(my_biz) if (my_biz or "").strip() else None
    loc = r["local"]
    my_local = next((x for x in loc if my_pat and re.search(my_pat, x["biz"])), None)
    if loc:
        blocks.append(table(["순위", "업종", "매출(백만원)", "2018년 대비", "관광객 비중"],
                            [[x["rank"], ("★ " if x is my_local else "") + x["biz"], f'{x["amt"] / 1e6:,.0f}', _ui.pct(x["growth"]),
                              "-" if x["tour_share"] is None else f'{x["tour_share"]:.0f}%'] for x in loc[:top_n]],
                            title=f"{area} 동네 업종 순위 (2019년, 허브 매쉬업 · 코로나 이전)",
                            note="공개 카드 최신 자료는 제주 전체 단위라 동네 순위는 2019년 법정동 카드 자료로 따로 보여 줍니다."))
    rank_llm = [{"순위": x["rank"], "업종": x["biz"], "성장": _guard.growth_label(x["growth"]), "객단가_순위": x["ticket_rank"],
                 "관광객_의존도": _guard.level(x["tour_share"], 30, 60), "흐름": x["flow"], **({"우리_업종": True} if x["mine"] else {})}
                for x in r["shown"]]
    return ToolResult(
        llm={
            "지역": area, "분석_단위": r["unit"], "기간": r["period"], "고객": r["customer"],
            "매출_순위": rank_llm,
            "급상승_업종": [x["업종"] for x in rank_llm if x["성장"] == "급상승"],
            "하락_업종": [x["업종"] for x in rank_llm if x["성장"] in ("하락", "급하락")],
            "뜨는_업종": [x["biz"] for x in r["items"] if x["flow"] == "뜨는 업종"],
            "지는_업종": [x["biz"] for x in r["items"] if x["flow"] == "지는 업종"],
            "우리_업종_위치": ({"업종": mine["biz"], "매출_순위": f'{mine["rank"]}위 / {r["n_biz"]}개', "성장_순위": mine["growth_rank"],
                           "객단가_순위": mine["ticket_rank"], "흐름": mine["flow"]} if mine else "우리 업종 미입력"),
            "비교_기준": "직전 같은 길이 기간 대비" if r["has_prev"] else "비교 기간 없음",
            **({"동네_인기_업종_2019": [x["biz"] for x in loc[:5]],
                "우리_업종_동네_순위_2019": f'{my_local["rank"]}위 / {len(loc)}개' if my_local else "해당 없음"} if loc else {}),
        },
        ui=_ui.report(f"{area} 업종 인기 순위", blocks, summary=f'{r["period"]} · 고객 {r["customer"]} · 단위 {r["unit"]}'),
        evidence=[{"dataset": ("업종별 성별 카드 이용 정보 (제주데이터허브)" if _datasets.from_hub(_datasets.card_usage_emd()) else
                               "카드 이용 현황(읍면동)_v02") + (" [DUMMY]" if dummy else ""), "period": r["period"],
                   "filter": f"지역={r['unit']}, 고객={r['customer']}", "rows": r["rows"], "export": _ui.EXPORT_NOTE},
                  {"dataset": ("제주특별자치도 음식점 목록(통합) (제주데이터허브)" if _datasets.from_hub(_datasets.biz_open_close()) else
                               "상가(상권) 정보 · 개폐업") + (" [DUMMY]" if dummy else ""), "filter": "최근 1년 개업 · 폐업 · 영업 점포 수"}]
                 + ([{"dataset": "매쉬업 주제1 업종별 카드 매출과 매장수 (제주데이터허브)", "period": "2018~2019", "filter": f"법정동={area}"}] if loc else []),
        caveats=(["가상(더미) 데이터 기준 결과입니다."] if dummy else []) + ["카드사 결제 표본 기준이라 전체 매출과 다를 수 있습니다."],
        dummy=dummy,
    )
