"""팀 서버 연결 상태 확인 · 직접 쓸 열쇠(API 키) 받기 (설치형 앱 전용).

설치 파일은 AI 답변 · 바깥 API 를 팀 서버 중계로 쓴다. 서버가 살아 있으면(심사 기간이 늘어난 경우 포함) 날짜와 상관없이 계속 중계로 쓰고,
서버가 닫혔으면(연결 불가 · 기간 끝남) 화면이 열쇠 입력 창을 띄운다. 입력한 열쇠는 이 PC 의 사용자 폴더(.env, 권한 600)에만 저장된다.

  GET  /api/connection/status   {"mode": "proxy" | "direct", "dead": bool, "reason": "", "have_keys": bool}
  POST /api/connection/keys     {"gemini": "...", "openai": "...", "naver_id": "", "naver_secret": "", "kakao_rest": "", "kakao_js": "",
                                 "kma": "", "data_go": ""}  비어 있는 칸은 건드리지 않는다
"""
from __future__ import annotations

import os
import time
import urllib.request
import json
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()
_cache: dict = {"at": 0.0, "val": None}
TTL = 60
CHECKS = 10          # 닫힌 것으로 보기 전에 확인하는 횟수 (일시적인 오류 방지)


def _base() -> str:
    return (os.environ.get("JEJU_LLM_BASE_URL") or "").strip().rstrip("/")


def _check() -> dict:
    base = _base()
    try:
        from agent.user_settings import load_llm
        have = bool(load_llm().get("api_key")) or bool(os.environ.get("_JEJU_USER_KEYS"))
    except Exception:  # noqa: BLE001
        have = bool(os.environ.get("_JEJU_USER_KEYS"))
    if have:                                                  # 사용자가 열쇠를 넣어 둔 PC 는 직접 연결 (팀 서버가 닫혀도 묻지 않는다)
        return {"mode": "direct", "dead": False, "reason": "", "have_keys": True}
    if os.environ.get("JEJU_DESKTOP") != "1" or not base or os.environ.get("JEJU_LLM_MODE") == "direct":
        return {"mode": "direct", "dead": False, "reason": "", "have_keys": True}
    # 일시적인 오류로 닫힌 것으로 잘못 판단하지 않도록 최대 10번 확인한다. 한 번이라도 정상이면 살아 있는 것이고,
    # 10번 모두 연결되지 않거나 준비되지 않았을 때만 닫힌 것으로 본다. 서버가 직접 「이용 기간 끝남」이라고 답하면 바로 닫힌 것이다.
    reason = "서버에 연결할 수 없어요"
    for i in range(CHECKS):
        try:
            with urllib.request.urlopen(f"{base}/healthz", timeout=3) as r:
                d = json.loads(r.read().decode("utf-8"))
                code = r.status
            if code == 200 and d.get("ok"):
                if d.get("expired"):
                    return {"mode": "proxy", "dead": True, "reason": "서버 이용 기간이 끝났어요", "have_keys": have}
                return {"mode": "proxy", "dead": False, "reason": "", "have_keys": have}
            reason = "서버가 준비되지 않았어요"
        except Exception:  # noqa: BLE001
            reason = "서버에 연결할 수 없어요"
        if i < CHECKS - 1:
            time.sleep(1)
    return {"mode": "proxy", "dead": True, "reason": reason, "have_keys": have}


@router.get("/api/connection/status")
def status():
    now = time.time()
    if _cache["val"] is None or now - _cache["at"] > TTL:
        _cache.update(at=now, val=_check())
    return {"ok": True, **_cache["val"]}


class Keys(BaseModel):
    gemini: str = ""
    openai: str = ""
    naver_id: str = ""
    naver_secret: str = ""
    kakao_rest: str = ""
    kakao_js: str = ""
    kma: str = ""
    data_go: str = ""


def _env_file() -> Path:
    return Path(os.environ.get("JEJU_ENV_FILE") or (Path(os.environ.get("JEJU_USER_DATA") or ".") / ".env"))


@router.post("/api/connection/keys")
def save_keys(k: Keys):
    if os.environ.get("JEJU_DESKTOP") != "1":
        return {"ok": False, "error": "설치형 앱에서만 바꿀 수 있어요."}
    new: dict[str, str] = {}
    for key, env in (("naver_id", "NAVER_CLIENT_ID_KEY"), ("naver_secret", "JEJU_CLIENT_SECRET_KEY"), ("kakao_rest", "KAKAO_REST_API_KEY"),
                     ("kakao_js", "KAKAO_JS_KEY"), ("kma", "KMA_J_SERVICE_KEY"), ("data_go", "DATA_GO_KR_SERVICE_KEY")):
        v = getattr(k, key).strip()
        if v:
            new[env] = v
    if k.openai.strip():          # OpenAI 키: 그림 · 음성 (AI 답변 모델은 Gemini 만 연결되어 있다)
        o = k.openai.strip()
        new.update(JEJU_IMAGE_BASE_URL="https://api.openai.com/v1", JEJU_IMAGE_API_KEY=o, JEJU_IMAGE_MODEL="gpt-image-1",
                   JEJU_TTS_BASE_URL="https://api.openai.com/v1", JEJU_TTS_API_KEY=o, JEJU_TTS_MODEL="gpt-4o-mini-tts")
    if k.gemini.strip():
        from agent.user_settings import save_llm
        save_llm(mode="direct", api_key=k.gemini.strip())
        os.environ["JEJU_LLM_MODE"] = "direct"
    if new:
        f = _env_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        old = {}
        try:
            for line in f.read_text(encoding="utf-8").splitlines():
                a, _, b = line.partition("=")
                if a.strip() and not a.startswith("#"):
                    old[a.strip()] = b
        except OSError:
            pass
        old.update(new)
        f.write_text("\n".join(f"{a}={b}" for a, b in old.items()) + "\n", encoding="utf-8")
        try:
            f.chmod(0o600)
        except OSError:
            pass
        os.environ.update(new)
        for env in ("JEJU_API_PROXY_URL",):       # 열쇠를 넣었으면 직접 부른다 (중계는 쓰지 않음)
            os.environ.pop(env, None)
    if new or k.gemini.strip():
        os.environ["_JEJU_USER_KEYS"] = "1"
    _cache.update(at=0.0, val=None)
    return {"ok": True, "saved": sorted(new) + (["GEMINI"] if k.gemini.strip() else [])}
