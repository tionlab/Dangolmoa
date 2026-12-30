"""지도 페이지 API (server/main.py 가 붙인다).

  GET /api/map/config                       카카오 지도 JavaScript 키 (브라우저용 공개 키 · 등록된 도메인에서만 동작, 없으면 우리 서버에서 받음)
  GET /api/map/locate?address=..&biz=..     주소 → 좌표 · 법정동, 반경 안의 같은 업종 장소 (카카오 로컬 REST, 키는 서버에만)
"""
from __future__ import annotations

import asyncio
import os

from fastapi import APIRouter, Query

from tools import _kakao

router = APIRouter()


_js_key: list[str] = []


def _kakao_js_key() -> str:
    """지도 JavaScript 키: 이 PC 에 있으면 그것, 없으면(설치형 앱 · 제출물) 우리 서버 대리 호출에서 한 번 받아 둔다"""
    k = os.environ.get("KAKAO_JS_KEY", "").strip()
    if k or _js_key:
        return k or _js_key[0]
    from tools import _ext
    d = _ext.get("kakao-js", timeout=5)
    if isinstance(d, dict) and d.get("key"):
        _js_key.append(str(d["key"]))
        return _js_key[0]
    return ""


@router.get("/api/map/config")
async def map_config():
    return {"ok": True, "kakao_js_key": await asyncio.to_thread(_kakao_js_key), "has_rest": _kakao.available()}


@router.get("/api/map/locate")
async def map_locate(address: str = Query("", max_length=200), biz: str = Query("", max_length=40),
                     radius: int = Query(500, ge=100, le=2000)):
    if not address.strip():
        return {"ok": False, "error": "주소가 비어 있습니다."}
    geo = await asyncio.to_thread(_kakao.geocode, address.strip())
    if not geo:
        return {"ok": False, "error": "주소를 찾지 못했습니다." if _kakao.available() else "카카오 REST 키가 없습니다."}
    near = await asyncio.to_thread(_kakao.nearby, biz, geo["x"], geo["y"], radius) if biz.strip() else []
    return {"ok": True, "geo": geo, "nearby": near, "radius": radius}
