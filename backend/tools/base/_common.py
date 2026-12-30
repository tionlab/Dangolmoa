"""기본 툴 공용: 작업 폴더 경로 제한 · 비밀값 보호 · 출력 자르기."""
from __future__ import annotations

import os
import re
from pathlib import Path

from agent.settings import BACKEND_DIR, DATA_DIR, WORKSPACE_DIR

WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
CENTER_DIR = DATA_DIR / "center"
READ_ROOTS = [WORKSPACE_DIR, DATA_DIR]
ROOTS = {"workspace": WORKSPACE_DIR, "data": DATA_DIR}

# 비밀값·계정 파일 접근 차단
SECRET_RE = re.compile(r"(\.env\b|id_rsa|id_ed25519|authorized_keys|/etc/shadow|\.ssh|GEMINI_API_KEY|api[_-]?key|secret)", re.I)


def resolve_path(path: str, write: bool = False) -> Path:
    """상대 경로는 작업 폴더(workspace) → backend 순으로 찾는다. 쓰기는 작업 폴더 안에서만."""
    p = Path(path).expanduser()
    if not p.is_absolute():
        candidates = [WORKSPACE_DIR / p] if write else [WORKSPACE_DIR / p, BACKEND_DIR / p]
        p = next((c for c in candidates if c.exists()), candidates[0])
    p = p.resolve()
    roots = [WORKSPACE_DIR.resolve()] if write else [r.resolve() for r in READ_ROOTS]
    if not any(p == r or r in p.parents for r in roots):
        where = "workspace/" if write else "workspace/ 또는 data/"
        raise PermissionError(f"허용되지 않은 경로입니다: {path} ({where} 안에서만 가능)")
    if SECRET_RE.search(str(p)):
        raise PermissionError("비밀값 파일에는 접근할 수 없습니다.")
    return p


def rel(p: Path) -> str:
    for name, root in (("workspace", WORKSPACE_DIR), ("data", DATA_DIR)):
        try:
            return f"{name}/{p.resolve().relative_to(root.resolve())}"
        except ValueError:
            continue
    return str(p)


def is_center(p: Path) -> bool:
    c = CENTER_DIR.resolve()
    return p.resolve() == c or c in p.resolve().parents


def safe_env() -> dict:
    """명령 실행용 환경변수 — 키·토큰·비밀번호는 빼고 넘긴다."""
    return {k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD", k, re.I)}


def clip(text: str, n: int) -> str:
    text = text or ""
    return text if len(text) <= n else text[:n] + f"\n…(이하 {len(text) - n:,}자 생략)"
