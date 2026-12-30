"""앱 설정 API — LLM 연결 방식 · 본인 Gemini 키 (server/main.py 가 붙인다).

  GET  /api/settings/llm        {mode, base_url, has_key, key_source, editable, model}   키 값은 절대 돌려주지 않는다
  PUT  /api/settings/llm        {mode?: direct|endpoint, api_key?: "새 키" | "" (지움)}
  POST /api/settings/llm/test   지금 설정으로 아주 짧은 호출 → {ok, reply | error}
  GET · PUT /api/settings/privacy   {purge_on_exit} 앱을 끌 때(그리고 다음에 켤 때) 결과 · 대화 · 가게 정보를 지울지
  POST /api/settings/purge          지금 바로 지우기 (설치형 앱 · SQLite 에서만, server/purge.py)

바꾸기(PUT)는 설치형 앱(Electron 이 JEJU_DESKTOP=1 로 백엔드를 띄움)에서 같은 PC 의 요청만 받는다.
로그인 없는 공용 개발 서버는 서버 안의 다른 계정까지 localhost 로 들어올 수 있어 막아 둔다 (열려면 JEJU_SETTINGS_EDITABLE=1).
키는 저장소 밖 사용자 폴더에 저장된다 (agent/user_settings.py).
"""
from __future__ import annotations

import asyncio
import os
import re

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from agent import llm, user_settings
from agent.settings import load_settings
from server import purge as purge_mod

router = APIRouter()
LOCAL = {"127.0.0.1", "::1", "localhost"}
KEY_RE = re.compile(r"^[A-Za-z0-9_\-]{20,200}$")


class LlmSettingsIn(BaseModel):
    mode: str | None = None
    api_key: str | None = None


def _editable(request: Request) -> bool:
    if os.environ.get("JEJU_SETTINGS_EDITABLE") == "1":
        return True
    host = request.client.host if request.client else ""
    return os.environ.get("JEJU_DESKTOP") == "1" and host in LOCAL


def _view(request: Request) -> dict:
    s = load_settings()
    return {"ok": True, "mode": s.llm_mode, "base_url": s.llm_base_url, "has_key": bool(s.api_key), "key_source": s.key_source,
            "editable": _editable(request), "model": s.model}


@router.get("/api/settings/llm")
def get_llm(request: Request):
    return _view(request)


@router.put("/api/settings/llm")
def put_llm(req: LlmSettingsIn, request: Request):
    if not _editable(request):
        return JSONResponse({"ok": False, "error": "공용 개발 서버에서는 바꿀 수 없습니다. 설치형 앱의 설정에서 바꾸세요."}, status_code=403)
    key = None if req.api_key is None else req.api_key.strip()
    if key and not KEY_RE.match(key):
        return JSONResponse({"ok": False, "error": "키 모양이 올바르지 않습니다. Google AI Studio 에서 받은 키를 그대로 붙여 넣으세요."},
                            status_code=400)
    mode = req.mode
    if key and mode is None:
        mode = "direct"                      # 키를 넣으면 그 키로 직접 호출
    try:
        user_settings.save_llm(mode=mode, api_key=key)
    except ValueError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    return _view(request)


@router.post("/api/settings/llm/test")
async def test_llm(request: Request):
    if not _editable(request):              # 공용 개발 서버에서 남이 호출 수를 쓰지 않게
        return JSONResponse({"ok": False, "error": "공용 개발 서버에서는 연결 확인을 할 수 없습니다."}, status_code=403)
    s = load_settings()
    try:
        reply = await asyncio.wait_for(asyncio.to_thread(llm.ping, s), timeout=40)
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if s.api_key:
            msg = msg.replace(s.api_key, "***")
        return {"ok": False, "mode": s.llm_mode, "error": f"{type(e).__name__}: {msg[:300]}"}
    return {"ok": True, "mode": s.llm_mode, "reply": reply}


class PrivacyIn(BaseModel):
    purge_on_exit: bool


@router.get("/api/settings/privacy")
def get_privacy(request: Request):
    return {"ok": True, "purge_on_exit": bool(user_settings.load_privacy().get("purge_on_exit")),
            "editable": _editable(request) and purge_mod.allowed()}


@router.put("/api/settings/privacy")
def put_privacy(req: PrivacyIn, request: Request):
    if not (_editable(request) and purge_mod.allowed()):
        return JSONResponse({"ok": False, "error": "설치형 앱에서만 바꿀 수 있습니다."}, status_code=403)
    return {"ok": True, **user_settings.save_privacy(req.purge_on_exit), "editable": True}


@router.post("/api/settings/purge")
def post_purge(request: Request):
    if not (_editable(request) and purge_mod.allowed()):
        return JSONResponse({"ok": False, "error": "설치형 앱에서만 지울 수 있습니다."}, status_code=403)
    return {"ok": True, **purge_mod.purge()}


# 설치형 앱: '끌 때 지우기'를 켜 두었으면 켤 때도 한 번 지운다 (강제 종료로 못 지운 것까지)
if purge_mod.allowed() and user_settings.load_privacy().get("purge_on_exit"):
    try:
        purge_mod.purge()
    except Exception:  # noqa: BLE001
        pass
