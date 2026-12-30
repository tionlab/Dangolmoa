"""「한눈에」 탭 만들기 — 표 · 그래프만 내던 툴 결과 맨 앞에 숫자 타일(stats) + 결론 카드(cards)를 붙인다.

툴 파일에는 run 바로 위에 한 줄만 붙인다:
    @tool(...)
    @_glance.adds(_glance.e1)
    def run(...):
요약은 툴이 이미 만든 결과(llm · ui 의 표 · 막대)에서 골라 쓰므로 계산은 바뀌지 않는다.
요약을 만들다 오류가 나면 원래 결과를 그대로 돌려준다 (툴이 깨지지 않게).
카드 글 속 「재방문 이벤트」 같은 이름은 화면에서 그 툴로 가는 링크가 된다 (frontend/lib/plain.js 의 TOOL_NAMES).
"""
from __future__ import annotations

import functools
import logging
import re

from tools import _ui

log = logging.getLogger("tools.glance")


def adds(builder):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            r = fn(*args, **kwargs)
            try:
                extra = [b for b in (builder(r) or []) if b]
            except Exception:  # noqa: BLE001
                log.exception("한눈에 요약 실패: %s", fn.__module__)
                extra = []
            if extra and isinstance(r.ui, dict):
                if r.ui.get("kind") == "report":
                    r.ui["blocks"] = extra + list(r.ui.get("blocks") or [])
                else:
                    r.ui = _ui.report(r.ui.get("title") or "결과", extra + [r.ui])
            return r
        return wrapper
    return deco


# ── 결과에서 꺼내 쓰는 도구 ──
def _blocks(r) -> list[dict]:
    ui = r.ui if isinstance(r.ui, dict) else {}
    return list(ui.get("blocks") or []) if ui.get("kind") == "report" else [ui] if ui else []


def _table(r, word: str) -> list[dict]:
    """제목에 word 가 들어간 표 → [{열 이름: 값}]"""
    for b in _blocks(r):
        if b.get("kind") == "table" and word in (b.get("title") or ""):
            return [dict(zip(b.get("columns") or [], row)) for row in b.get("rows") or []]
    return []


def _kv(r, word: str) -> dict:
    """「항목 | 내용」 꼴 표 → {항목: 내용}"""
    return {str(list(x.values())[0]): str(list(x.values())[1]) for x in _table(r, word) if len(x) >= 2}


def _bar(r, word: str) -> dict:
    for b in _blocks(r):
        if b.get("kind") == "bars" and word in (b.get("title") or ""):
            return {i.get("label"): i for i in b.get("items") or []}
    return {}


def _llm(r) -> dict:
    return r.llm if isinstance(r.llm, dict) else {}


def _first(xs, default="-"):
    return xs[0] if isinstance(xs, list) and xs else default


S = _ui.stat


# ── C1 트렌드 품목 ──
def c1(r):
    l = _llm(r)
    if not l or "오류" in l:
        return None
    rising = [x.get("품목") for x in l.get("뜨는_품목") or [] if isinstance(x, dict)]
    holding = [x.get("품목") for x in l.get("덜_줄어든_품목") or [] if isinstance(x, dict)]
    detail = {x.get("품목"): x for x in _table(r, "상세")}
    biz_bar = _bar(r, "세부 업종")
    up_biz = _first(l.get("늘어난_세부_업종"))
    best = _first(rising) if rising else _first(holding)
    stats = _ui.stats([
        S("뜨는 품목", f"{len(rising)}개" if rising else "없음", "", ", ".join(rising[:3]) if rising else "모두 작년보다 줄었어요",
          "good" if rising else "warn"),
        S("가장 잘 버티는 품목" if not rising else "1위 품목", best, "", f'작년보다 {detail.get(best, {}).get("전년 대비", "-")}',
          "good" if rising else "info"),
        S("늘어난 세부 업종", up_biz, "", (biz_bar.get(up_biz) or {}).get("display", ""), "good" if up_biz != "-" else ""),
        S("식는 품목", _first(l.get("식는_품목")), "", "최근 3개월이 더 약해요", "bad"),
    ])
    picks = (rising or holding)[:3]
    cards = _ui.cards("뜨는 품목" if rising else "그나마 잘 버티는 품목 (뜨는 품목이 없을 때)", [
        {"tag": f"{n + 1}위", "title": p,
         "lines": [f'작년보다 {d.get("전년 대비", "-")} · 최근 3개월 {d.get("최근 3개월", "-")}', f'흐름: {d.get("상승세", "-")}'],
         "meta": [["참고 가격", d.get("참고 가격", "-")]], "tone": "good" if n == 0 else ""}
        for n, p in enumerate(picks) for d in [detail.get(p, {})]
    ] + ([{"tag": "참고", "title": "늘어난 세부 업종", "lines": [f'{k} {(biz_bar.get(k) or {}).get("display", "")}'.strip()
                                                           for k in (l.get("늘어난_세부_업종") or [])[:4]]}]
         if l.get("늘어난_세부_업종") else []))
    return [stats, cards]


# ── C2 업종 인기 순위 ──
def c2(r):
    l = _llm(r)
    rank = l.get("매출_순위") or []
    if not rank:
        return None
    rows = {x.get("업종"): x for x in _table(r, "인기 순위")}
    growth = _bar(r, "성장률")
    top = rank[0]
    hot = _first(l.get("급상승_업종") or l.get("뜨는_업종"))
    stats = _ui.stats([
        S("매출 1위 업종", top.get("업종", "-"), "", top.get("흐름", ""), "info"),
        S("가장 빨리 크는 업종", hot, "", (growth.get(hot) or {}).get("display") or rows.get(hot, {}).get("성장률", ""), "good"),
        S("우리 업종 위치", "미입력" if "미입력" in str(l.get("우리_업종_위치")) else str(l.get("우리_업종_위치") or "-"), "",
          "가게 업종을 넣으면 순위가 나와요" if "미입력" in str(l.get("우리_업종_위치")) else ""),
        S("우리 동네 1위 (2019)", _first(l.get("동네_인기_업종_2019")), "", l.get("지역", "")),
    ])
    def card(name, tag, tone):
        x = rows.get(name, {})
        g = x.get("성장률") or (growth.get(name) or {}).get("display")
        lines = [" · ".join(t for t in [f"성장 {g}" if g else "", f'관광객 비중 {x["관광객 비중"]}' if x.get("관광객 비중") else ""] if t),
                 f'흐름: {x["흐름"]}' if x.get("흐름") else "상위 순위 밖이라 자세한 수치는 표에 없어요"]
        return {"tag": tag, "title": name, "tone": tone, "lines": [t for t in lines if t],
                "meta": [["매출 순위", f'{x["순위"]}위']] if x.get("순위") else []}
    items = [card(n, "뜨는 업종", "good") for n in (l.get("뜨는_업종") or [])[:2]] + \
            [card(n, "지는 업종", "bad") for n in (l.get("지는_업종") or [])[:2]]
    return [stats, _ui.cards("뜨는 업종 · 지는 업종", items)] if items else [stats]


# ── D2 방문객 예측 ──
def d2(r):
    days = (r.ui or {}).get("days") if isinstance(r.ui, dict) else None
    if not days:
        return None
    more = [d for d in days if d["outlook"] == "more"]
    less = [d for d in days if d["outlook"] == "less"]
    peak = max(days, key=lambda d: d["index"])
    rain = [d for d in days if (d.get("weather") or {}).get("rain") and (d.get("weather") or {}).get("source") != "과거"]
    label = lambda d: f'{d["date"][5:].replace("-", "/")}({d["weekday"]})'  # noqa: E731

    def line(d):
        w = d.get("weather") or {}
        wx = f' · {w.get("sky") or ("비" if w.get("rain") else "")} {w["pop"]}%' if w.get("source") not in (None, "과거") and w.get("pop") is not None else ""
        return f'{label(d)} {"" if d.get("strong") else "조금 "}{"많음" if d["outlook"] == "more" else "적음" if d["outlook"] == "less" else "보통"}{wx} → {d["prep"]}'

    stats = _ui.stats([
        S("손님 많을 것 같은 날", f"{len(more)}일", "", ", ".join(label(d) for d in more[:3]), "good" if more else ""),
        S("손님 적을 것 같은 날", f"{len(less)}일", "", ", ".join(label(d) for d in less[:3]), "bad" if less else ""),
        S("가장 붐빌 날" if more else "그나마 붐빌 날", label(peak), "", peak["headline"], "info"),
        S("비 예보", f"{len(rain)}일", "", ", ".join(label(d) for d in rain[:3]) or "예보 기간 안에 없음", "warn" if rain else ""),
    ])
    cards = [c for c in [
        {"tag": "많음", "title": "손님 많을 것 같은 날", "lines": [line(d) for d in more[:6]], "tone": "good"} if more else None,
        {"tag": "적음", "title": "손님 적을 것 같은 날", "lines": [line(d) for d in less[:6]], "tone": "bad"} if less else None,
        {"tag": "할 일", "title": "이렇게 준비해 보세요", "tone": "info",
         "lines": (["많은 날: 재료 · 일손을 넉넉히, 대표 메뉴 미리 준비"] if more else []) +
                  (["적은 날: 「재방문 이벤트」로 단골 쿠폰 · 평일 세트"] if less else []) +
                  (["비 오는 날: 포장 · 배달 안내를 미리 올리기"] if rain else []) or ["평소대로 준비하세요"]},
    ] if c]
    return [stats, _ui.cards("이번 기간 손님 예보", cards)]


# ── E1 로컬 지수 ──
_E1_TODO = {
    "관광객 상권": ["처음 온 손님이 다시 오기 어려운 동네예요 → 「재방문 이벤트」의 동네 공동 스탬프",
                "관광 성수기를 미리 챙기세요 → 「시즌 달력」"],
    "도민 상권": ["단골 장사가 중요한 동네예요 → 「재방문 이벤트」로 단골 혜택",
               "평일 · 저녁 손님 흐름을 보세요 → 「손님 예보」"],
}


def e1(r):
    l = _llm(r)
    kv = _kv(r, "한눈에")
    if not l.get("상권_유형") or not kv:
        return None
    kind = l["상권_유형"]
    pos = re.search(r"(\d+)개 동네 중 (\d+)위", kv.get("제주 안 위치", ""))
    share = re.findall(r"([\d.]+)%", kv.get("현지인 손님 비중", ""))
    idx = re.search(r"([\d.]+)", kv.get("로컬 지수", ""))
    tone = "good" if "도민" in kind else "info"
    stats = _ui.stats([
        S("상권 유형", kind, "", f'{l.get("읍면동", "")} · {l.get("업종", "")}', tone),
        S("제주 안 위치", f"{pos.group(2)}위" if pos else kv.get("제주 안 위치", "-"), "",
          f"{pos.group(1)}개 동네 중 · {l.get('순위_구간', '')}권" if pos else "",
          "good" if l.get("순위_구간") == "상위" else "warn" if l.get("순위_구간") == "하위" else ""),
        S("현지인 손님 비중", f"{float(share[0]):.0f}%" if share else "-", "",
          f"제주 같은 업종 평균 {float(share[1]):.0f}%" if len(share) > 1 else "",
          ("good" if float(share[0]) >= float(share[1]) else "warn") if len(share) > 1 else ""),
        S("로컬 지수", idx.group(1) if idx else "-", "", "1.2 이상 도민 · 0.8 미만 관광객"),
    ])
    todo = _E1_TODO.get(kind, _E1_TODO["관광객 상권"][:1] + _E1_TODO["도민 상권"][:1])
    return [stats, _ui.cards("이 결과로 할 일", [{"tag": kind, "title": "우리 동네는 이런 곳이에요",
                                              "lines": [kv.get("상권 유형", kind)] + todo, "tone": tone}])]


# ── E2 재방문 이벤트 ──
def e2(r):
    l = _llm(r)
    events = _table(r, "추천 이벤트")
    if not events:
        return None
    why = _kv(r, "판단 근거")
    stamp = _kv(r, "스탬프")
    gift = why.get("이번 달 제철 농산물", "-").split(":")[0]
    stats = _ui.stats([
        S("상권 유형", l.get("상권_유형", "-"), "", l.get("읍면동", ""), "info"),
        S("손님 적은 요일", l.get("약한_요일", "-"), "", "이 날 이벤트를 걸어 보세요", "warn"),
        S("이번 달 증정 품목", gift, "", "제철 농산물", "good"),
        S("현지인 재방문", (why.get("현지인 1명 월평균 방문", "-").split(" ")[0]), "", "한 달 평균 방문 횟수"),
    ])
    items = [{"tag": f'{e.get("순서", n + 1)}순위', "title": e.get("이벤트", "-"),
              "lines": [e.get("방법", ""), e.get("추천 이유", "")], "tone": "good" if n == 0 else ""}
             for n, e in enumerate(events[:3])]
    if stamp:
        items.append({"tag": "미리보기", "title": stamp.get("카드 이름", "스탬프 카드"), "tone": "info",
                      "lines": [f'{k}: {v}' for k, v in stamp.items() if k != "카드 이름"]})
    return [stats, _ui.cards("추천 이벤트", items)]


# ── E3 제철 농산물 ──
def _price(t: str) -> str:
    return "평년보다 비쌈" if "비쌈" in t else "평년보다 쌈" if ("쌈" in t or "저렴" in t) else "평년 수준" if "비슷" in t else "비교 자료 없음"
def e3(r):
    l = _llm(r)
    picks = _table(r, "추천 품목")
    if not picks:
        return None
    allrows = _table(r, "전체 품목")
    top = picks[0]
    stats = _ui.stats([
        S("이번 달", str(l.get("월", "-")), "", "제철 · 풍년 품목 기준", "info"),
        S("추천 1순위", top.get("품목", "-"), "", top.get("이번 달", ""), "good"),
        S("1순위 가격", _price(str(top.get("가격", ""))), "", str(top.get("가격", "")),
          {"평년보다 쌈": "good", "평년보다 비쌈": "bad"}.get(_price(str(top.get("가격", ""))), "")),
        S("비교한 품목", f"{len(allrows)}개" if allrows else "-", "", "제주 농산물"),
    ])
    items = [{"tag": str(p.get("순위", n + 1)), "title": p.get("품목", "-"), "lines": [p.get("추천 이유", "")],
              "meta": [["이번 달", p.get("이번 달", "-")], ["가격", p.get("가격", "-")]], "tone": "good" if n == 0 else ""}
             for n, p in enumerate(picks[:3])]
    items.append({"tag": "활용", "title": "이렇게 써 보세요", "tone": "info",
                  "lines": [f'방문 손님 증정 · 시식으로 「재방문 이벤트」와 묶기', f'제철 메뉴 한정 판매 → 「홍보 문구」로 알리기']})
    return [stats, _ui.cards("추천 품목", items)]


# ── 강조 색 칠하기 (이미 「한눈에」 가 있는 툴) ─────────────────────────────
# 툴 run 위에 @_glance.tints("a1") 한 줄. tone 이 비어 있는 타일 · 카드 · 막대에만 색을 넣는다 (툴이 정한 색은 그대로).
# 색 뜻: good 좋음 · bad 주의 · warn 살필 것/기회 · info 핵심 정보 · muted 참고 (frontend/app/styles/tone.css)
def _num(v) -> float:
    m = re.search(r"-?[\d,.]+", str(v))
    try:
        return float(m.group().replace(",", "")) if m else 0.0
    except ValueError:
        return 0.0


def _flow(s):
    v = str(s.get("value"))
    return "good" if any(w in v for w in ("상승", "성장", "증가")) else "bad" if any(w in v for w in ("하락", "감소", "과열")) else "info"


# stats: {타일 이름: 색 | 함수(타일)→색}   cards: [(카드 제목에 든 말 | "#순번" | "*", 색)]   bars: {막대 제목에 든 말: (위 몇 개, 그 색, 나머지 색)}
TINTS = {
    "a1": {"stats": {"가장 가까운 경쟁 가게": "warn", "1km 안 관광명소": "good", "500m 안 주차장": "info"},
           "cards": [("한산", "warn"), ("약함", "warn"), ("많음", "warn")], "bars": {"거리별": (0, None, "info")}},
    "a2": {"stats": {"필요한 센터 데이터": "info", "찾은 데이터": "good",
                     "빠진 데이터": lambda s: "bad" if _num(s.get("value")) > 0 else "good"}},
    "a4": {"stats": {"담은 분석": "info", "근거 데이터": "good"}},
    "b1": {"stats": {"우리 가게 월매출": "info", "추정 위치": "info"}, "cards": [("*", "warn")]},
    "b2": {"stats": {"상권 평균과의 차이": "warn", "이익 증가 추정": "good"}, "cards": [("#1", "info"), ("#2", "info")],
           "bars": {"되찾았을": (0, None, "good")}},
    "b3": {"stats": {"순위": "info", "강점": "good"}},
    "c3": {"stats": {"우리 업종 흐름": _flow, "가장 큰 고객층": "info", "가장 빨리 크는 층": "good"}},
    "d1": {"stats": {"관광객 의존도": "info", "외국인 성수기": "info"}, "bars": {"방문 목적": (3, "info", None)}},
    "d2_promo": {"stats": {"알릴 대상": "info", "이달의 키워드": "good"}, "cards": [("#0", "info")],
                 "bars": {"검색어": (3, "good", None), "MZ": (3, "info", None)}},
    "e4": {"stats": {"조건에 맞는 후보": "info", "같은 업종이라 뺀 곳": "muted", "쿠폰 사용 기간": "warn"},
           "cards": [("#0", "info")]},
    "e5": {"bars": {"많이 나오는": (3, "warn", "info")}},
}


def _tint(r, rule: dict) -> None:
    for b in _blocks(r):
        kind = b.get("kind")
        if kind == "stats":
            for s in b.get("items") or []:
                t = rule.get("stats", {}).get(s.get("label"))
                if t and not s.get("tone"):
                    s["tone"] = t(s) if callable(t) else t
        elif kind == "cards":
            for i, c in enumerate(b.get("items") or []):
                if c.get("tone"):
                    continue
                for key, t in rule.get("cards", []):
                    if key == "*" or key == f"#{i}" or (not key.startswith("#") and key in (c.get("title") or "")):
                        c["tone"] = t
                        break
        elif kind == "bars":
            for word, (top, t_top, t_rest) in rule.get("bars", {}).items():
                if word in (b.get("title") or ""):
                    for i, it in enumerate(b.get("items") or []):
                        t = t_top if i < top else t_rest
                        if t and not it.get("tone"):
                            it["tone"] = t


def tints(name: str):
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            r = fn(*args, **kwargs)
            try:
                _tint(r, TINTS.get(name, {}))
            except Exception:  # noqa: BLE001
                log.exception("강조 색 실패: %s", fn.__module__)
            return r
        return wrapper
    return deco
