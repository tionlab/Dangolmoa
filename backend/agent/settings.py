"""설정 파일(config.yaml), 시스템 프롬프트(system_prompt.md), 비밀값(.env)을 읽는다."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml
from dotenv import load_dotenv

AGENT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = AGENT_DIR.parent
PROJECT_DIR = BACKEND_DIR.parent
WORKSPACE_DIR = Path(os.environ.get("JEJU_WORKSPACE", BACKEND_DIR / "workspace"))   # 설치형 앱: Electron 이 userData/workspace 로 넘김
DATA_DIR = BACKEND_DIR / "data"

# 설치형 앱은 앱 안에 .env 가 없다. 센터 운영 단계에서 센터 키를 넣는 파일은 JEJU_ENV_FILE (userData/.env) 로 받는다.
load_dotenv(os.environ.get("JEJU_ENV_FILE") or BACKEND_DIR / ".env")

KST = timezone(timedelta(hours=9))


@dataclass
class Settings:
    model: str
    fallback_model: str | None
    include_thoughts: bool
    thinking_level: str
    max_tool_rounds: int
    tool_timeout_sec: int
    per_ip_per_minute: int
    daily_total: int
    exec_enabled: bool = True
    exec_timeout_sec: int = 60
    web_fetch_max_chars: int = 8000
    api_key: str = field(repr=False, default="")
    # LLM 연결 방식 (config.yaml llm:) — direct: Gemini 직접 (api_key) · endpoint: 심사용 엔드포인트 (llm_base_url, 앱에 키 없음)
    llm_mode: str = "direct"
    llm_base_url: str = ""
    llm_key: str = field(repr=False, default="")      # 엔드포인트에 PROXY_KEYS 가 걸려 있을 때만
    key_source: str = ""                              # user (앱 설정 화면) · env (.env) · "" (없음)


def _llm_fields(cfg: dict) -> dict:
    """우선순위: 앱 설정 화면(user_settings) > 환경변수(JEJU_LLM_*) > config.yaml"""
    from .user_settings import load_llm
    llm_cfg, user = cfg.get("llm") or {}, load_llm()
    mode = (user.get("mode") or os.environ.get("JEJU_LLM_MODE") or llm_cfg.get("mode") or "direct").strip().lower()
    user_key, env_key = (user.get("api_key") or "").strip(), os.environ.get("GEMINI_API_KEY", "").strip()
    return {"llm_mode": mode if mode in ("direct", "endpoint") else "direct",
            "llm_base_url": (os.environ.get("JEJU_LLM_BASE_URL") or llm_cfg.get("base_url") or "").strip(),
            "llm_key": os.environ.get("JEJU_LLM_KEY", "").strip(), "api_key": user_key or env_key,
            "key_source": "user" if user_key else "env" if env_key else ""}


def load_settings() -> Settings:
    cfg = yaml.safe_load((AGENT_DIR / "config.yaml").read_text(encoding="utf-8")) or {}
    thinking = cfg.get("thinking") or {}
    limits = cfg.get("limits") or {}
    base = cfg.get("base_tools") or {}
    return Settings(
        model=cfg.get("model", "gemini-flash-latest"),
        fallback_model=cfg.get("fallback_model"),
        include_thoughts=bool(thinking.get("include_thoughts", True)),
        thinking_level=str(thinking.get("level", "medium")).lower(),
        max_tool_rounds=int(cfg.get("max_tool_rounds", 8)),
        tool_timeout_sec=int(cfg.get("tool_timeout_sec", 60)),
        per_ip_per_minute=int(limits.get("per_ip_per_minute", 15)),
        daily_total=int(limits.get("daily_total", 2000)),
        exec_enabled=bool(base.get("exec_enabled", True)),
        exec_timeout_sec=int(base.get("exec_timeout_sec", 60)),
        web_fetch_max_chars=int(base.get("web_fetch_max_chars", 8000)),
        **_llm_fields(cfg),
    )


def system_prompt() -> str:
    """시스템 프롬프트 + 오늘 날짜(모델은 오늘 날짜를 모르므로 매 요청마다 붙인다)."""
    base = (AGENT_DIR / "system_prompt.md").read_text(encoding="utf-8")
    today = datetime.now(KST).strftime("%Y-%m-%d (%a)")
    return f"{base}\n\n# 참고\n- 오늘 날짜(KST): {today}\n"
