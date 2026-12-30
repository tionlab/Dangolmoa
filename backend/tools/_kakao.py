"""카카오 로컬 API (주소 → 좌표 · 법정동, 주변 장소 검색). 키: KAKAO_REST_API_KEY (backend/.env, 저장소에 넣지 않음)

기획서 PART 5 외부 API 「지도(주소→좌표 · 반경 검색)」. 보내는 것은 가게 주소 · 업종 낱말뿐이고 센터 수치는 보내지 않는다.
키가 없거나 호출이 실패하면 None / 빈 목록을 돌려 툴이 글자 매칭으로 대신한다.
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from functools import lru_cache

BASE = "https://dapi.kakao.com/v2/local"
CATEGORY = {"카페": "CE7", "커피": "CE7", "디저트": "CE7", "편의점": "CS2", "마트": "MT1", "숙박": "AD5", "펜션": "AD5", "호텔": "AD5"}


def key() -> str:
    return os.environ.get("KAKAO_REST_API_KEY", "").strip()


def available() -> bool:
    """키가 있거나, 키 없이 우리 서버 대리 호출(/ext/kakao)을 쓸 수 있으면 True"""
    from tools import _ext
    return bool(key() or _ext.proxy_url())


def _get(path: str, **params) -> dict | None:
    if not key():
        from tools import _ext                         # 설치형 앱 · 제출물: 키가 없으니 우리 서버가 대신 부른다
        d = _ext.get(f"kakao/{path}", params, timeout=6)
        return d if isinstance(d, dict) else None
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Authorization": f"KakaoAK {key()}"})
    try:
        with urllib.request.urlopen(req, timeout=6) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:  # noqa: BLE001 (외부 API 실패는 툴을 멈추지 않는다)
        return None


def _bjd(region3: str) -> str:
    """'애월읍 고내리' → '애월읍', '노형동' → '노형동'"""
    return (region3 or "").split(" ")[0]


@lru_cache(maxsize=256)
def geocode(address: str) -> dict | None:
    """주소(또는 가게 이름 · 동네) → {x, y, address, road_address, bjd, city, emd_h}. 못 찾으면 None"""
    q = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", address or "")          # '(1층)', '(응답 OK)' 같은 꼬리글은 뺀다
    q = re.sub(r"\s+", " ", q).strip()
    if not q:
        return None
    if "제주" not in q:
        q = f"제주 {q}"
    hit = _geocode_one(q)
    words = q.split()
    while hit is None and len(words) > 2:                              # 못 찾으면 뒤에서부터 한 낱말씩 줄여 동네까지
        words = words[:-1]
        hit = _geocode_one(" ".join(words))
    return hit


def _geocode_one(q: str) -> dict | None:
    d = _get("search/address.json", query=q, size=1)
    if d and d.get("documents"):
        doc = d["documents"][0]
        a = doc.get("address") or doc.get("road_address") or {}
        return {"x": float(doc["x"]), "y": float(doc["y"]), "address": a.get("address_name") or doc.get("address_name"),
                "road_address": (doc.get("road_address") or {}).get("address_name", ""), "bjd": _bjd(a.get("region_3depth_name", "")),
                "city": a.get("region_2depth_name", ""), "emd_h": a.get("region_3depth_h_name", ""), "how": "주소 검색"}
    d = _get("search/keyword.json", query=q, size=1)            # 도로명이 불완전하거나 가게 이름일 때
    if d and d.get("documents"):
        doc = d["documents"][0]
        parts = (doc.get("address_name") or "").split()
        bjd = next((p for p in parts[2:4] if p.endswith(("동", "읍", "면"))), "")
        return {"x": float(doc["x"]), "y": float(doc["y"]), "address": doc.get("address_name", ""), "road_address": doc.get("road_address_name", ""),
                "bjd": bjd, "city": parts[1] if len(parts) > 1 else "", "emd_h": "", "how": f"장소 검색({doc.get('place_name', '')})"}
    return None


def nearby(word: str, x: float, y: float, radius: int = 500, limit: int = 45) -> list[dict]:
    """좌표 반경 안의 같은 업종 장소 (카테고리 코드가 있으면 카테고리, 아니면 낱말 검색). 최대 45곳"""
    code = next((c for w, c in CATEGORY.items() if w in (word or "")), None)
    out, page = [], 1
    while len(out) < limit and page <= 3:
        params = {"x": x, "y": y, "radius": radius, "size": 15, "page": page, "sort": "distance"}
        d = _get("search/category.json", category_group_code=code, **params) if code else _get("search/keyword.json", query=word, **params)
        if not d:
            break
        out += [{"name": p["place_name"], "x": float(p["x"]), "y": float(p["y"]), "distance": int(p.get("distance") or 0),
                 "category": p.get("category_name", ""), "url": p.get("place_url", "")} for p in d.get("documents", [])]
        if d.get("meta", {}).get("is_end", True):
            break
        page += 1
    return out[:limit]


def category(code: str, x: float, y: float, radius: int = 1000, size: int = 5) -> tuple[int, list[dict]]:
    """반경 안의 카테고리 장소 (AT4 관광명소 · PK6 주차장 · AD5 숙박 · FD6 음식점 · CE7 카페 · CS2 편의점): (전체 수, 가까운 size 곳)"""
    d = _get("search/category.json", category_group_code=code, x=x, y=y, radius=radius, size=max(1, min(15, size)), sort="distance")
    if not d:
        return 0, []
    items = [{"name": p["place_name"], "distance": int(p.get("distance") or 0), "category": p.get("category_name", "").split(" > ")[-1],
              "url": p.get("place_url", "")} for p in d.get("documents", [])]
    return int(d.get("meta", {}).get("total_count") or len(items)), items
