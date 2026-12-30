"""뉴스룸 썸네일 — 네이버 블로그 · 네이버 뉴스 글의 대표 사진(og:image)을 찾아 대신 받아 준다.

  GET /api/news/thumb?url=<블로그 · 네이버 뉴스 글 주소>   → {"img": "/api/news/img?u=..."} 또는 {"img": null}
  GET /api/news/img?u=<pstatic 사진 주소>     → 사진 (네이버 사진 서버는 다른 사이트에서 바로 띄우면 막는 경우가 있어 서버가 받아서 넘긴다)
설치형 앱에서는 앱 안 로컬 백엔드가 같은 일을 한다 (우리 서버를 거치지 않음). 카페 글은 로그인이 필요해 사진이 없고, 지식iN 은 대표 사진이 없다.
"""
from __future__ import annotations

import asyncio
import re
import urllib.parse
import urllib.request
from functools import lru_cache

from fastapi import APIRouter, Query
from fastapi.responses import Response

router = APIRouter()
_feed_cache: dict[str, tuple[float, dict]] = {}
FEED_TTL = 15 * 60                                     # 소식 목록은 15분 동안 다시 찾지 않는다


def _buzz(topic: str) -> dict:
    from tools import load
    t = load().get("e5_jeju_buzz")
    if t is None:
        return {}
    try:
        r = t.call({"topic": topic, "source": "전체", "limit": 45})
        return r.ui if isinstance(r.ui, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


@router.get("/api/news/feed")
async def feed(topics: str = Query("", max_length=200)):
    """뉴스룸 목록: 제주 전체 · 우리 업종 · 우리 동네로 찾은 블로그 · 카페 · 뉴스 · 지식iN 글을 합쳐 15분 동안 저장해 둔다"""
    import time
    keys = [""] + [t.strip() for t in topics.split("|") if t.strip()][:3]
    key = "|".join(keys)
    hit = _feed_cache.get(key)
    if hit and time.time() - hit[0] < FEED_TTL:
        return {**hit[1], "cached": True}
    uis = await asyncio.gather(*[asyncio.to_thread(_buzz, t) for t in dict.fromkeys(keys)])
    seen, items = set(), []
    for ui in uis:
        for x in ui.get("feed") or []:
            if x.get("link") and x["link"] not in seen:
                seen.add(x["link"])
                items.append(x)
    out = {"ok": bool(items), "feed": items, "keywords": (uis[0] or {}).get("keywords") or [], "at": time.time()}
    if items:
        if len(_feed_cache) > 200:
            _feed_cache.clear()
        _feed_cache[key] = (time.time(), out)
    return out
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
IMG_HOSTS = re.compile(r"^https://([a-z0-9-]+\.)*pstatic\.net/")


@lru_cache(maxsize=2000)
def _og_image(url: str) -> str | None:
    m = re.match(r"^https?://(m\.)?blog\.naver\.com/([^/?#]+)/(\d+)", url or "")
    news = re.match(r"^https://n\.news\.naver\.com/(mnews/)?article/\d+/\d+", url or "")   # 네이버 뉴스에 실린 기사만 (언론사 원문은 안 감)
    if not (m or news):
        return None
    page = f"https://m.blog.naver.com/{m.group(2)}/{m.group(3)}" if m else news.group(0)
    req = urllib.request.Request(page, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            html = r.read(400_000).decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return None
    hit = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html)
    img = hit.group(1) if hit else None
    return img if img and IMG_HOSTS.match(img) and "blog_profile" not in img else None


@router.get("/api/news/thumb")
async def thumb(url: str = Query("", max_length=500)):
    img = await asyncio.to_thread(_og_image, url)
    return {"img": f"/api/news/img?u={urllib.parse.quote(img, safe='')}" if img else None}


@lru_cache(maxsize=500)
def _fetch(u: str) -> tuple[bytes, str] | None:
    """원본(보통 1MB 안팎)을 받아 가로 240px JPEG 로 줄여 둔다"""
    import io

    from PIL import Image
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Referer": "https://m.blog.naver.com/"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            raw = r.read(8_000_000)
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((320, 320))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=80)
        return out.getvalue(), "image/jpeg"
    except Exception:  # noqa: BLE001
        return None


@router.get("/api/news/img")
async def img(u: str = Query("", max_length=1000)):
    if not IMG_HOSTS.match(u):
        return Response(status_code=400)
    got = await asyncio.to_thread(_fetch, u)
    if not got:
        return Response(status_code=404)
    return Response(got[0], media_type=got[1], headers={"Cache-Control": "public, max-age=86400"})
