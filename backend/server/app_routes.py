"""앱 자체에 대한 주소: 버전 · 센터 PC 판별.

  GET  /api/version         버전 · 배포일 · 커밋. 설치형은 묶음의 bundle.json, 서버는 마지막 배포(releases/latest.json) → 없으면 git
  GET  /api/center/mode     센터 PC 여부 (on · off · unset). unset 이면 설치형 첫 실행 때 화면이 판별 단계를 보여 준다
  POST /api/center/mode     {"mode": "on" | "off", "by": "auto" | "user"} 저장 (user 가 고른 off 만 탐색을 멈춘다)
  GET  /api/center/scan     센터 자료 찾기 (파일 이름 · 종류만, 값은 읽지 않음). 찾으면 센터 PC, 일부 컬럼만 받은 파일은 partial
  POST /api/center/dir      {"path": 폴더} 설정에서 고른 센터 자료 폴더를 더한다
"""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()
BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent                       # 설치형: 묶음 폴더 · 서버: 저장소
RELEASES = ROOT / "releases"


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=5).stdout.strip()


@lru_cache(maxsize=1)
def _from_git() -> dict:
    try:
        base = json.loads((ROOT / "electron" / "package.json").read_text(encoding="utf-8")).get("version", "1.0.0")
        major, minor = base.split(".")[:2]
        return {"version": f"{major}.{minor}.{_git('rev-list', '--count', 'HEAD')}", "date": _git("log", "-1", "--format=%cI"),
                "commit": _git("rev-parse", "--short", "HEAD"), "source": "git"}
    except Exception:  # noqa: BLE001
        return {"version": "개발판", "date": "", "commit": "", "source": "none"}


@router.get("/api/version")
def version():
    for p in (ROOT / "bundle.json", RELEASES / "latest.json"):
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                return {"ok": True, "version": d.get("version"), "date": d.get("date"), "commit": d.get("commit"),
                        "desktop": os.environ.get("JEJU_DESKTOP") == "1", "source": p.name}
            except (OSError, ValueError):
                continue
    return {"ok": True, **_from_git(), "desktop": os.environ.get("JEJU_DESKTOP") == "1"}


# ── 센터 PC ──
class Mode(BaseModel):
    mode: str
    by: str = "auto"          # auto: 자동 판별(계속 찾음) · user: 사용자가 「센터 PC 아님」을 고름(찾지 않음)


class Folder(BaseModel):
    path: str


@router.get("/api/center/mode")
def center_mode():
    from tools import _center
    st = _center._state()
    return {"ok": True, "mode": _center.mode(), "by": st.get("by") or "", "dirs": st.get("dirs") or [],
            "desktop": os.environ.get("JEJU_DESKTOP") == "1"}


@router.post("/api/center/mode")
def set_center_mode(m: Mode):
    from tools import _center
    if m.mode not in ("on", "off"):
        return {"ok": False, "error": "on 또는 off"}
    _center.save_mode(m.mode, m.by)
    return {"ok": True, "mode": m.mode, "by": m.by, "at": datetime.now(timezone.utc).isoformat()}


@router.get("/api/center/scan")
def center_scan():
    """판별: 센터 자리(바탕화면 · 다운로드 · 문서 · '요청파일')에서 명세서와 컬럼이 맞는 센터 CSV 를 찾는다"""
    from tools import _center
    found = _center.scan()
    part = _center.partials()            # 일부 컬럼만 받은 파일: 「조회 화면에서 칸을 고르지 말고 다시 받아 주세요」
    return {"ok": True, "found": bool(found), "count": len(found), "kinds": sorted({k for k in found.values() if k}),
            "partial": part[:10]}


@router.post("/api/center/dir")
def center_dir(f: Folder):
    """설정 › 「센터 자료 폴더 고르기」: 그 폴더도 찾고 바로 다시 판별한다"""
    from tools import _center
    if not _center.add_dir(f.path):
        return {"ok": False, "error": "폴더를 찾을 수 없어요."}
    found = _center.scan()
    if found:
        _center.save_mode("on", "auto")
    return {"ok": True, "found": bool(found), "count": len(found), "partial": _center.partials()[:10]}


@router.on_event("startup")
async def _recheck_center() -> None:
    """설치형 앱이 켜질 때: 자동 판별로 「아니요」였는데 그사이 센터 자료가 생겼으면 바로 센터 PC 로 바꾼다
    (앱을 먼저 켜고 나중에 자료를 내려받은 경우). 사용자가 직접 「아니요」를 고른 경우는 건드리지 않는다"""
    import asyncio
    if os.environ.get("JEJU_DESKTOP") != "1":
        return
    from tools import _center

    def run() -> None:
        try:
            if _center.mode() != "on" and not _center.locked_off() and _center.mode() != "unset" and _center.scan():
                _center.save_mode("on", "auto")
        except Exception:  # noqa: BLE001
            pass
    asyncio.get_running_loop().run_in_executor(None, run)
