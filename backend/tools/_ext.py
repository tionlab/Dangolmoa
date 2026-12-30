"""바깥 API 를 부르는 길: 키가 이 PC(.env · 환경변수)에 있으면 직접, 없으면 우리 서버의 대리 호출(JEJU_API_PROXY_URL)로.

설치형 앱 · 대회 제출물에는 외부 API 키가 하나도 없다. 그래서 네이버 검색 · 카카오 로컬 · 기상청 예보 · 국세청 사업자 상태는
대리 호출 서버가 서버에만 있는 키를 붙여 대신 부른다. 개발 서버(키가 .env 에 있음)는 지금처럼 직접 부른다.
보내는 것: 검색어 · 가게 주소 · 좌표 · 예보 격자 · 사업자번호뿐이다. 센터 수치는 보내지 않는다.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

TIMEOUT = 10


def proxy_url() -> str:
    """예: https://<대리 호출 서버>/ext (설치형 앱의 app-config.json 이 넘겨줌)"""
    return (os.environ.get("JEJU_API_PROXY_URL") or "").strip().rstrip("/")


def get(path: str, params: dict | None = None, timeout: float = TIMEOUT) -> dict | list | None:
    """대리 호출 GET. 실패하면 None (부르는 쪽이 키 없음과 같게 처리)"""
    base = proxy_url()
    if not base:
        return None
    q = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v is not None})
    try:
        with urllib.request.urlopen(f"{base}/{path}" + (f"?{q}" if q else ""), timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None


def post(path: str, body: dict, timeout: float = TIMEOUT) -> dict | list | None:
    base = proxy_url()
    if not base:
        return None
    req = urllib.request.Request(f"{base}/{path}", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None
