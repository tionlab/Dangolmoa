"""이미지 생성 모델 연결 · 글꼴 찾기 (D3 카드뉴스 공용).

이미지 모델은 OpenAI Images API 표준으로 부른다:  POST {base_url}/images/generations
  요청 {"model", "prompt", "n": 1, "size": "864x1088", "response_format": "b64_json"}  →  응답 {"data": [{"b64_json" 또는 "url"}]}
표준을 따르는 제공자라면 설정만 바꿔 쓸 수 있다 (OpenAI · 호환 게이트웨이 · 자체 서버).

설정 (우선순위: backend/.env → agent/config.yaml 의 image:)
  JEJU_IMAGE_BASE_URL   예) https://api.openai.com/v1 또는 OpenAI Images 호환 중계 서버
  JEJU_IMAGE_API_KEY    제공자 키 (config.yaml 에는 적지 않는다)
  JEJU_IMAGE_MODEL      예) krea-2-turbo · gpt-image-1
  JEJU_IMAGE_SIZE       예) 864x1088 · 1024x1536
base_url 이 없거나 시간 안에 못 받으면 None 을 돌려주고, 카드뉴스는 색 배경 템플릿으로 만든다.
모델에는 그림 설명(업종 · 분위기)만 보낸다. 가게 매출 · 센터 수치는 보내지 않는다.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import os
import urllib.request
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv
from PIL import Image, ImageFont

BACKEND_DIR = Path(__file__).resolve().parents[1]
try:                                           # 서버에서는 이미 읽혀 있다. 단독 실행용 (읽을 권한이 없으면 건너뜀)
    load_dotenv(os.environ.get("JEJU_ENV_FILE") or BACKEND_DIR / ".env")
except OSError:
    pass

log = logging.getLogger("image_gen")
FONT_DIR = Path(__file__).resolve().parents[1] / "data" / "fonts"
FONT_FILES = {  # 굵기 → 후보 (앞에서부터 찾는다): 앱에 넣은 글꼴 → Windows 맑은 고딕 → Linux Noto → macOS
    "bold": ["C:/Windows/Fonts/malgunbd.ttf", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
             "/System/Library/Fonts/AppleSDGothicNeo.ttc"],
    "regular": ["C:/Windows/Fonts/malgun.ttf", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                "/System/Library/Fonts/AppleSDGothicNeo.ttc"],
}


@lru_cache(maxsize=1)
def _file_config() -> dict:
    try:
        return (yaml.safe_load((BACKEND_DIR / "agent" / "config.yaml").read_text(encoding="utf-8")) or {}).get("image") or {}
    except OSError:
        return {}


def settings() -> dict:
    """지금 쓰는 이미지 제공자 설정 (환경변수 → config.yaml)"""
    cfg = _file_config()
    pick = lambda env, key, default="": (os.environ.get(env) or str(cfg.get(key) or default)).strip()  # noqa: E731
    return {"base_url": pick("JEJU_IMAGE_BASE_URL", "base_url").rstrip("/"), "api_key": (os.environ.get("JEJU_IMAGE_API_KEY") or "").strip(),
            "model": pick("JEJU_IMAGE_MODEL", "model", "krea-2-turbo"), "size": pick("JEJU_IMAGE_SIZE", "size", "1024x1024"),
            "response_format": pick("JEJU_IMAGE_RESPONSE_FORMAT", "response_format"), "timeout": float(pick("JEJU_IMAGE_TIMEOUT", "timeout_sec", "40"))}


def configured() -> bool:
    return bool(settings()["base_url"])


def font(size: int, weight: str = "bold") -> ImageFont.FreeTypeFont:
    """한글 글꼴. data/fonts/<weight>.ttf(otf) 가 있으면 그것을 먼저 쓴다."""
    bundled = sorted(FONT_DIR.glob(f"{weight}.*")) if FONT_DIR.exists() else []
    for path in [*map(str, bundled), *FONT_FILES[weight]]:
        if Path(path).exists():
            return ImageFont.truetype(path, size, index=1 if path.endswith("NotoSansCJK-Bold.ttc") or path.endswith("NotoSansCJK-Regular.ttc") else 0)
    raise FileNotFoundError("한글 글꼴을 찾지 못했습니다. backend/data/fonts/ 에 bold.ttf · regular.ttf 를 넣어 주세요.")


def generate(prompt: str, size: str = "", timeout: float | None = None) -> Image.Image | None:
    """그림 한 장 (OpenAI Images API 표준). 실패 · 시간 초과 · 미설정이면 None"""
    cfg = settings()
    if not cfg["base_url"]:
        return None
    payload = {"model": cfg["model"], "prompt": prompt, "n": 1, "size": size or cfg["size"]}
    if cfg["response_format"]:                 # gpt-image-1 처럼 이 값을 받지 않는 모델은 설정에서 비운다
        payload["response_format"] = cfg["response_format"]
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {cfg['api_key']}"} if cfg["api_key"] else {})}
    wait = timeout or cfg["timeout"]
    try:
        req = urllib.request.Request(f"{cfg['base_url']}/images/generations", data=json.dumps(payload).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=wait) as res:
            item = (json.loads(res.read()).get("data") or [{}])[0]
        if item.get("b64_json"):
            raw = base64.b64decode(item["b64_json"])
        elif item.get("url"):
            with urllib.request.urlopen(item["url"], timeout=wait) as res:
                raw = res.read()
        else:
            return None
        return Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as e:  # noqa: BLE001
        log.warning("이미지 생성 실패 → 템플릿 배경 사용: %s: %s", type(e).__name__, e)
        return None
