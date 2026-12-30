"""음성 합성 (D5 발표 영상 내레이션) — OpenAI Audio Speech 표준 (POST {base_url}/audio/speech).

설정 우선순위: 환경변수 JEJU_TTS_BASE_URL · JEJU_TTS_API_KEY · JEJU_TTS_MODEL → agent/config.yaml 의 tts: → 이미지 설정의 주소 · 키.
OpenAI 호환 음성 합성 엔드포인트(예: VoxCPM2 중계 서버)를 부른다. 목소리는 서버에 저장된 기준 목소리를 따라 읽어
한 영상 안 · 여러 영상 사이에서 같은 목소리가 난다. OpenAI 로 바꿀 때는 model: gpt-4o-mini-tts, voices 를 alloy 등으로.
"""
from __future__ import annotations

import io
import json
import logging
import os
import urllib.request
import wave
from functools import lru_cache

import yaml

from tools._image_gen import BACKEND_DIR
from tools._image_gen import settings as image_settings

log = logging.getLogger("tts")
VOICES = {"여성": "ref:jeju_narrator_f", "남성": "ref:jeju_narrator_m"}


@lru_cache(maxsize=1)
def _file_config() -> dict:
    try:
        return (yaml.safe_load((BACKEND_DIR / "agent" / "config.yaml").read_text(encoding="utf-8")) or {}).get("tts") or {}
    except OSError:
        return {}


def settings() -> dict:
    cfg, img = _file_config(), image_settings()
    pick = lambda env, key, default="": (os.environ.get(env) or str(cfg.get(key) or default)).strip()  # noqa: E731
    return {"base_url": pick("JEJU_TTS_BASE_URL", "base_url", img["base_url"]).rstrip("/"),
            "api_key": (os.environ.get("JEJU_TTS_API_KEY") or img["api_key"] or "").strip(),
            "model": pick("JEJU_TTS_MODEL", "model", "voxcpm2"), "voices": {**VOICES, **(cfg.get("voices") or {})},
            "timeout": float(pick("JEJU_TTS_TIMEOUT", "timeout_sec", "300"))}


def configured() -> bool:
    return bool(settings()["base_url"])


def speak(text: str, voice: str = "여성", seed: int = 7) -> bytes | None:
    """글 → WAV 바이트. 실패하면 None (영상은 그 문장을 소리 없이 글자로만 보여 준다)"""
    cfg = settings()
    if not cfg["base_url"]:
        return None
    body = {"model": cfg["model"], "input": text, "voice": cfg["voices"].get(voice, voice), "response_format": "wav", "seed": seed}
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {cfg['api_key']}"} if cfg["api_key"] else {})}
    for attempt in range(2):
        try:
            req = urllib.request.Request(f"{cfg['base_url']}/audio/speech", data=json.dumps(body).encode(), headers=headers)
            with urllib.request.urlopen(req, timeout=cfg["timeout"]) as res:
                data = res.read()
            if data[:4] == b"RIFF":
                return data
        except Exception as e:  # noqa: BLE001
            log.warning("음성 합성 실패 (%d번째): %s: %s", attempt + 1, type(e).__name__, e)
    return None


def duration(wav_bytes: bytes) -> float:
    with wave.open(io.BytesIO(wav_bytes)) as w:
        return w.getnframes() / float(w.getframerate())
