"""사용자가 앱 설정 화면에서 바꾼 값 (LLM 연결 방식 · 본인 Gemini 키). 저장소 밖 사용자 폴더에만 둔다.

위치: JEJU_USER_DATA (설치형 앱은 Electron 의 userData 폴더를 넘긴다) → 없으면 ~/.config/jeju-agent
파일: llm.json (권한 600). 작업 폴더(workspace) 밖이라 에이전트의 파일 툴로는 읽을 수 없다.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

MODES = ("direct", "endpoint")


def user_data_dir() -> Path:
    return Path(os.environ.get("JEJU_USER_DATA") or Path.home() / ".config" / "jeju-agent")


def _file() -> Path:
    return user_data_dir() / "llm.json"


def load_llm() -> dict:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_llm(mode: str | None = None, api_key: str | None = None) -> dict:
    """mode: direct | endpoint | None(그대로) · api_key: 새 키, "" 이면 지움, None 이면 그대로"""
    data = load_llm()
    if mode is not None:
        if mode not in MODES:
            raise ValueError(f"mode 는 {' · '.join(MODES)} 중 하나입니다.")
        data["mode"] = mode
    if api_key is not None:
        if api_key:
            data["api_key"] = api_key
        else:
            data.pop("api_key", None)
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)
    return data


# ── 개인정보 · 퇴실 정리 (A3 결과 삭제 ON/OFF) ──
def load_privacy() -> dict:
    try:
        data = json.loads((user_data_dir() / "privacy.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_privacy(purge_on_exit: bool) -> dict:
    data = {**load_privacy(), "purge_on_exit": bool(purge_on_exit)}
    path = user_data_dir() / "privacy.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data
