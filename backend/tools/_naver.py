"""네이버 검색 (NAVER API HUB) — 블로그 · 카페글 · 뉴스 · 지식iN.

- 주소: https://naverapihub.apigw.ntruss.com/search/v1/{blog|cafearticle|news|kin}   (2026-07 개발자센터 → API HUB 이관)
- 키: backend/.env 의 NAVER_CLIENT_ID_KEY (→ X-NCP-APIGW-API-KEY-ID), JEJU_CLIENT_SECRET_KEY (→ X-NCP-APIGW-API-KEY)
- 키가 없으면(설치형 앱 · 제출물) 우리 서버의 대리 호출 /ext/naver 로 (tools/_ext.py)
- 한도: 검색 API 합산 월 약 77.5만 회 · 키당 초당 50회 (현재 임시 무료). 같은 검색은 CACHE_SEC 동안 다시 부르지 않는다.
- 이용 조건: 제목 · 요약 · 링크만 보여 주고 원문은 링크로 연결한다 (본문 수집 금지). 화면에 출처 「네이버 검색」 표시.
"""
from __future__ import annotations

import html
import os
import re
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
import threading
import time

import requests

BASE = "https://naverapihub.apigw.ntruss.com/search/v1"
CACHE_SEC = 15 * 60
_cache: dict[tuple, tuple[float, list[dict]]] = {}
_lock = threading.Lock()
LABEL = {"blog": "블로그", "cafearticle": "카페", "news": "뉴스", "kin": "지식iN", "webkr": "웹문서"}


def has_key() -> bool:
    return bool(os.getenv("NAVER_CLIENT_ID_KEY") and os.getenv("JEJU_CLIENT_SECRET_KEY"))


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


def _site(url: str) -> str:
    """뉴스 원문 주소 → 언론사 사이트 이름 (예: www.jejunews.com → jejunews.com)"""
    host = urlparse(url).netloc
    return host[4:] if host.startswith("www.") else host


def _date(it: dict) -> str:
    """블로그 postdate(20261118) · 뉴스 pubDate(RFC 822) → 2026-11-18. 카페 · 지식iN 은 날짜를 주지 않는다"""
    d = it.get("postdate") or ""
    if len(d) == 8:
        return f"{d[:4]}-{d[4:6]}-{d[6:8]}"
    try:
        return parsedate_to_datetime(it["pubDate"]).strftime("%Y-%m-%d") if it.get("pubDate") else ""
    except (TypeError, ValueError):
        return ""


def search(kind: str, query: str, display: int = 100, start: int = 1, sort: str = "date") -> list[dict]:
    """kind: blog | cafearticle | news | kin. 실패하면 RuntimeError (호출한 쪽에서 안내 문구로 바꿈)."""
    key = (kind, query, display, start, sort)
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SEC:
            return hit[1]
    params = {"query": query, "display": display, "start": start, "sort": sort}
    if has_key():
        r = requests.get(f"{BASE}/{kind}", timeout=10, params={**params, "format": "json"},
                         headers={"X-NCP-APIGW-API-KEY-ID": os.environ["NAVER_CLIENT_ID_KEY"],
                                  "X-NCP-APIGW-API-KEY": os.environ["JEJU_CLIENT_SECRET_KEY"]})
        if r.status_code != 200:
            raise RuntimeError(f"네이버 검색 응답 {r.status_code}: {r.text[:120]}")
        data = r.json()
    else:
        from tools import _ext
        data = _ext.get(f"naver/{kind}", params)
        if not isinstance(data, dict) or "items" not in data:
            raise RuntimeError("네이버 검색을 불러오지 못했습니다 (키가 없고 대리 호출도 실패).")
    items = []
    for it in data.get("items", []):
        items.append({
            "source": LABEL.get(kind, kind),
            "title": _clean(it.get("title")), "summary": _clean(it.get("description")), "link": it.get("link", ""),
            "writer": _clean(it.get("bloggername") or it.get("cafename") or "") or _site(it.get("originallink") or ""),
            "date": _date(it),
        })
    with _lock:
        if len(_cache) > 300:
            _cache.clear()
        _cache[key] = (time.time(), items)
    return items
