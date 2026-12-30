"""개발 서버 접근 암호 (선택). 환경변수 DEV_ACCESS_PASSWORD 가 있을 때만 켜지고, 없으면 아무 일도 하지 않는다.

브라우저의 기본 인증 창(사용자 이름은 아무거나, 암호만 맞으면 통과)을 쓰고, 이 서버 안(127.0.0.1 · ::1)에서 오는 요청은 통과한다.
"""
from __future__ import annotations

import base64
import hmac
import os

from starlette.requests import Request
from starlette.responses import Response

LOCAL = {"127.0.0.1", "::1", "localhost"}


def _ok(header: str, password: str) -> bool:
    try:
        scheme, _, token = header.partition(" ")
        if scheme.lower() != "basic":
            return False
        given = base64.b64decode(token).decode("utf-8").partition(":")[2]
    except Exception:  # noqa: BLE001
        return False
    return hmac.compare_digest(given.encode(), password.encode())


async def middleware(request: Request, call_next):
    password = os.environ.get("DEV_ACCESS_PASSWORD", "")
    ip = request.client.host if request.client else ""
    if not password or ip in LOCAL or _ok(request.headers.get("authorization", ""), password):
        return await call_next(request)
    return Response("암호가 필요합니다.", status_code=401, headers={"WWW-Authenticate": 'Basic realm="dev", charset="UTF-8"'})
