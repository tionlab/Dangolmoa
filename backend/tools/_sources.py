"""근거 자료 → 원본 웹 페이지 주소. 툴 결과의 evidence 마다 url 을 붙여 화면에서 바로 열어 볼 수 있게 한다.

제주데이터허브 자료는 목록(data/meta/hub_links.csv, 허브 자료 1,259건의 번호 · 분류 · 이름)에서 이름으로 찾아 자료 페이지로,
그 밖의 출처(VISIT JEJU · 공공데이터포털 · 기상청 · 카카오)는 출처 누리집으로 잇는다.
"""
from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

HUB = "https://www.jejudatahub.net"
CAT_CODE = {"관광, 여행": "TOURISM", "소비, 경제": "CONSUMPTION", "인구, 생활": "POPULATION"}
OTHERS = [(r"VISIT ?JEJU|여행장소|검색어", "https://www.visitjeju.net"), (r"기상청|날씨|관측", "https://data.kma.go.kr"),
          (r"카카오", "https://map.kakao.com"), (r"공공데이터포털|착한가격|국세청", "https://www.data.go.kr"), (r"허브", HUB)]


def _norm(t: str) -> str:
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)|「|」", " ", t or "")
    return re.sub(r"[\s_·,()]", "", t).lower()


@lru_cache(maxsize=1)
def _catalog() -> list[tuple[str, str, str]]:
    try:
        with (Path(__file__).resolve().parents[1] / "data" / "meta" / "hub_links.csv").open(encoding="utf-8") as f:
            return [(r["id"], r["cat"], _norm(r["title"])) for r in csv.DictReader(f) if r.get("title")]
    except OSError:
        return []


# 툴이 쓰는 이름과 허브 자료 이름이 다른 것 (허브 번호 · 분류)
ALIASES = [(r"검색어 ?트렌드", "1350", "관광, 여행"), (r"여행장소", "1349", "관광, 여행"), (r"착한가격", "363", "소비, 경제"),
           (r"공항", "787", "관광, 여행")]


@lru_cache(maxsize=512)
def link_for(dataset: str) -> str:
    for pat, hid, cat in ALIASES:
        if re.search(pat, dataset or ""):
            return f"{HUB}/data/view/data/{CAT_CODE[cat]}/{hid}"
    name = _norm(dataset)
    if len(name) >= 4:
        best = None
        for hid, cat, title in _catalog():
            if len(title) >= 4 and (title in name or name in title):
                score = min(len(title), len(name))
                if best is None or score > best[0]:
                    best = (score, hid, cat)
        if best:
            code = CAT_CODE.get(best[2])
            return f"{HUB}/data/view/data/{code}/{best[1]}" if code else HUB
    return next((url for pat, url in OTHERS if re.search(pat, dataset or "")), "")


def with_links(evidence: list) -> list:
    out = []
    for e in evidence or []:
        if isinstance(e, dict) and not e.get("url"):
            url = link_for(str(e.get("dataset", "")))
            e = {**e, "url": url} if url else e
        out.append(e)
    return out
