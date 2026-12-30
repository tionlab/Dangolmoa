"""E5 제주 요즘 소식 — 네이버 블로그 · 카페의 최신 글에서 제주 이야기만 골라, 지금 많이 나오는 말과 함께 보여 준다.

뉴스룸 페이지 맨 위 「제주 요즘 소식」 이 이 툴을 부른다 (ui["feed"] · ui["keywords"]). 채팅 · 앱스에서도 쓸 수 있다.
데이터: NAVER API HUB 블로그 · 카페글 검색 (tools/_naver.py). 제목 · 요약 · 링크만 쓰고 원문은 링크로 연결.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd

from tools import _glance
from tools import _naver, _ui
from tools._base import ToolResult, tool

# 제주 이야기로 보는 말 (검색어에 '제주' 를 넣어도 '카페' 같은 말 때문에 다른 지역 글이 섞인다)
JEJU_WORDS = ("제주", "서귀포", "애월", "한림", "협재", "성산", "우도", "함덕", "월정리", "표선", "구좌", "조천",
              "한경면", "안덕", "중문", "곽지", "세화", "김녕", "이호테우", "사계리", "모슬포", "올레")
AD_WORDS = ("체험단", "협찬", "원고료", "제공받아", "제공 받아", "소정의", "업체로부터", "무료로 제공", "광고",
            "분양", "급매", "대출", "부업", "코인", "매매", "경매", "부동산", "토지", "임대")
STOP = {"제주", "제주도", "제주시", "서귀포", "서귀포시", "후기", "여행", "내돈내산", "추천", "방문", "리뷰", "정보", "오늘",
        "이번", "그리고", "진짜", "너무", "있는", "하는", "위치", "주차", "메뉴", "가격", "영업시간", "솔직", "다녀온", "가볼만한",
        "곳", "근처", "맛집", "카페", "일상", "기록", "feat", "ft", "주말", "가족", "아이와", "함께", "2박3일", "1박2일", "3박4일",
        "코스", "총정리", "모음", "베스트", "포함", "이용", "예약", "운영", "시간", "사진", "블로그", "후기입니다", "다녀왔어요",
        "내일", "기준", "방법", "위한", "좋은", "정리", "아이", "전국", "어떻게", "하나", "보기", "없는", "가기", "가는", "하기",
        "해야", "그냥", "정말", "이유", "꿀팁", "갈만한곳", "가볼만한곳", "어디", "많이", "같은", "모든", "최고", "완벽", "필수",
        "제주여행", "제주도여행", "제주맛집", "제주카페", "제주살이", "제주도민", "도민", "관광객", "까지", "부터", "에서"}
LOW_VALUE = ("출석", "가입인사", "등업", "인사드립니다", "가입했어요", "반갑습니다", "채용", "구인", "모집합니다", "모집합")
JOSA = ("에서는", "에서", "으로", "에게", "까지", "부터", "이랑", "이에요", "예요", "입니다", "에", "의", "을", "를", "은",
        "는", "이", "가", "도", "로", "와", "과", "랑")
SOURCES = ["전체", "블로그", "카페", "뉴스", "지식iN"]


def _is_jeju(it: dict, extra: tuple = ()) -> bool:
    """제목에 제주 지명(+ 찾는 동네 이름)이 있어야 제주 이야기로 본다 (요약 · 블로그 이름에만 있으면 다른 지역 글이 많이 섞임)"""
    return any(w in it["title"] for w in JEJU_WORDS + extra) and not any(w in it["title"] for w in LOW_VALUE)


@lru_cache(maxsize=1)
def _places() -> frozenset:
    """제주 법정동 · 행정동 이름과 줄임말 (data/public/bjd_region.csv)"""
    p = Path(__file__).resolve().parents[1] / "data" / "public" / "bjd_region.csv"
    if not p.exists():
        return frozenset()
    df = pd.read_csv(p)
    names = set(df["bjd"].dropna()) | set(df["emd"].dropna())
    return frozenset(names | {_stem(n) for n in names})


def _stem(place: str) -> str:
    """노형동 → 노형, 애월읍 → 애월 (제목에는 줄여 쓰는 경우가 많음)"""
    return place[:-1] if len(place) >= 3 and place[-1] in "동읍면리" else place


def _is_ad(it: dict) -> bool:
    text = it["title"] + " " + it["summary"]
    return any(w in text for w in AD_WORDS)


def _words(title: str) -> set[str]:
    out = set()
    for w in re.findall(r"[가-힣A-Za-z][가-힣A-Za-z0-9]+", title):
        for j in JOSA:
            if len(w) > len(j) + 1 and w.endswith(j):
                w = w[: -len(j)]
                break
        if 2 <= len(w) <= 10 and re.search(r"[가-힣]", w) and w not in STOP:
            out.add(w)
    return out


def _fetch(query: str, source: str, extra: tuple = ()) -> tuple[list[dict], dict]:
    jobs = []
    if source in ("전체", "블로그"):
        jobs += [("blog", 1), ("blog", 101)]
    if source in ("전체", "카페"):
        jobs += [("cafearticle", 1)]
    if source in ("전체", "뉴스"):
        jobs += [("news", 1)]
    if source in ("전체", "지식iN"):
        jobs += [("kin", 1)]
    raw, counts = [], {"블로그": 0, "카페": 0, "뉴스": 0, "지식iN": 0}
    for kind, start in jobs:
        try:
            got = _naver.search(kind, query, display=100, start=start, sort="date")
        except RuntimeError:
            if kind in ("blog", "cafearticle"):
                raise
            got = []                                   # 뉴스 · 지식iN 이 막혀도 블로그 · 카페는 보여 준다
        counts[_naver.LABEL[kind]] += len(got)
        raw += got
    seen, kept = set(), []
    for it in raw:
        key = it["link"] or it["title"]
        if key in seen or not _is_jeju(it, extra) or _is_ad(it):
            continue
        seen.add(key)
        kept.append(it)
    return kept, counts


def _mix(items: list[dict]) -> list[dict]:
    """블로그 2 : 뉴스 1 : 카페 1 : 지식iN 1 로 섞어 한쪽만 몰려 보이지 않게 (날짜가 있는 블로그 · 뉴스는 최신 순)"""
    by = {k: [x for x in items if x["source"] == k] for k in ("블로그", "뉴스", "카페", "지식iN")}
    for k in ("블로그", "뉴스"):
        by[k].sort(key=lambda x: x["date"], reverse=True)
    out, take = [], (("블로그", 2), ("뉴스", 1), ("카페", 1), ("지식iN", 1))
    while any(by.values()):
        for k, n in take:
            out += by[k][:n]
            by[k] = by[k][n:]
    return out


@tool(
    name="e5_jeju_buzz",
    title="제주 요즘 소식",
    description="요즘 제주에서 사람들이 무엇을 이야기하는지(뜨는 가게 · 메뉴 · 장소 · 행사), 최신 트렌드를 물을 때 사용. "
                "네이버 블로그 · 카페 · 뉴스 · 지식iN 의 최신 제주 글과 지금 많이 나오는 말을 돌려준다.",
    params={
        "topic": {"type": "string", "description": "관심 주제 (예: 카페, 애월, 흑돼지, 축제). 비우면 제주 전체"},
        "source": {"type": "string", "enum": SOURCES, "description": "어디 글을 볼지 (전체 · 블로그 · 카페 · 뉴스 · 지식iN)"},
        "limit": {"type": "integer", "description": "보여 줄 글 수 (기본 30, 최대 100)"},
    },
    required=[],
)
@_glance.tints("e5")   # 강조 색 (_glance.TINTS)
def run(topic: str = "", source: str = "전체", limit: int = 30) -> ToolResult:
    topic = (topic or "").strip()
    source = source if source in SOURCES else "전체"
    limit = max(1, min(int(limit or 30), 100))
    query = f"제주 {topic}".strip() if "제주" not in topic else topic
    try:
        place = _stem(topic.replace("제주", "").strip())
        items, counts = _fetch(query, source, (place,) if place in _places() else ())   # 제주 동네 이름일 때만 지명으로 인정
    except Exception as e:  # noqa: BLE001 — 키 없음 · 네트워크 · 한도 초과
        msg = f"네이버 검색을 불러오지 못했습니다: {e}"
        return ToolResult(llm={"오류": msg}, ui=_ui.report("제주 요즘 소식", [_ui.notice(msg, "warn")]),
                          caveats=["외부 인터넷 · 네이버 API HUB 키가 필요합니다."])

    if len(place) >= 2:                                # 찾는 말이 제목에 있는 글을 먼저
        hit = [x for x in items if place in x["title"]]
        feed = (_mix(hit) + _mix([x for x in items if place not in x["title"]]))[:limit]
    else:
        feed = _mix(items)[:limit]
    words = Counter(w for it in items for w in _words(it["title"]))
    tw = topic.replace("제주", "").strip()
    keywords = [{"word": w, "count": c} for w, c in words.most_common(30)
                if c >= 2 and not (tw and (tw in w or w in tw))][:12]
    dates = sorted(x["date"] for x in items if x["date"])
    span = f"{dates[0]} ~ {dates[-1]}" if dates else "날짜 정보 없음"
    at = datetime.now().isoformat(timespec="minutes")

    ui = _ui.report(f"제주 요즘 소식 · {topic or '전체'}", [
        _ui.notice(f"네이버 블로그 · 카페 · 뉴스 · 지식iN 에서 「{query}」 최신 글 {sum(counts.values())}개를 받아 제주 이야기 {len(items)}개만 골랐습니다 "
                   f"(광고 · 체험단 글 제외). 날짜가 있는 글(블로그 · 뉴스) {span}."),
        _ui.bars("지금 많이 나오는 말", [{"label": k["word"], "value": k["count"], "display": f"{k['count']}개 글"}
                                     for k in keywords[:10]], note="최근 글 제목에 나온 횟수 (같은 글 안의 중복은 1번)"),
        _ui.cards("최근 글", [{"tag": x["source"], "title": x["title"],
                             "lines": [x["summary"][:90], x["link"]],
                             "meta": [["쓴 곳", x["writer"] or "-"], ["날짜", x["date"] or "-"]]} for x in feed[:12]]),
    ], summary=f"많이 나오는 말: {', '.join(k['word'] for k in keywords[:5]) or '없음'}")
    ui["feed"] = feed
    ui["keywords"] = keywords
    ui["meta"] = {"query": query, "topic": topic, "source": source, "fetched": counts, "kept": len(items),
                  "span": span, "at": at}
    return ToolResult(
        llm={"주제": query, "많이 나오는 말": [k["word"] for k in keywords[:10]],
             "최근 글": [{"제목": x["title"], "출처": x["source"], "날짜": x["date"]} for x in feed[:8]]},
        ui=ui,
        evidence=[{"dataset": "네이버 블로그 검색 (NAVER API HUB)", "query": query, "rows": counts["블로그"], "period": span},
                  {"dataset": "네이버 카페글 검색 (NAVER API HUB)", "query": query, "rows": counts["카페"]},
                  {"dataset": "네이버 뉴스 검색 (NAVER API HUB)", "query": query, "rows": counts["뉴스"]},
                  {"dataset": "네이버 지식iN 검색 (NAVER API HUB)", "query": query, "rows": counts["지식iN"]}],
        caveats=["네이버 검색 결과의 제목 · 요약만 사용합니다. 원문은 링크로 확인하세요.",
                 "광고 · 체험단으로 보이는 글과 제주 이야기가 아닌 글은 뺐습니다(단어 기준이라 완벽하지 않음).",
                 "카페 · 지식iN 글은 네이버가 작성일을 주지 않아 날짜가 비어 있습니다."],
    )
