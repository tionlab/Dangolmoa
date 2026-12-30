"""세션 데이터 지우기 (A3 「결과 삭제 ON/OFF」) — 센터 PC 처럼 여러 사람이 쓰는 PC 에서 퇴실할 때 남은 자료를 지운다.

지우는 것: 작업 폴더의 생성 파일(카드뉴스 · 리포트 등), 대화 기록(메모리), 가게 정보 · 업무 페이지 자료(SQLite 표).
설치형 앱(JEJU_DESKTOP=1 · SQLite)에서만 동작한다. 공용 개발 서버의 MariaDB 는 절대 건드리지 않는다.
브라우저 쪽 사본(localStorage)은 화면이, Electron 저장소는 앱(main.js)이 지운다.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
from pathlib import Path

from agent import sessions
from agent.settings import WORKSPACE_DIR


def allowed() -> bool:
    return os.environ.get("JEJU_DESKTOP") == "1" and os.environ.get("JEJU_DB_ENGINE", "sqlite") == "sqlite"


def _sqlite_file() -> Path:
    p = os.environ.get("JEJU_SQLITE_PATH")
    return Path(p) if p else Path(WORKSPACE_DIR) / "jeju_agent.sqlite3"


def purge() -> dict:
    if not allowed():
        raise PermissionError("설치형 앱에서만 지울 수 있습니다.")
    ws, db = Path(WORKSPACE_DIR), _sqlite_file()
    files = 0
    if ws.exists():
        for p in ws.iterdir():
            if p.resolve() == db.resolve() or p.name.startswith(db.name):     # DB 파일은 열려 있을 수 있어 표만 비운다
                continue
            if p.is_dir():
                files += sum(1 for f in p.rglob("*") if f.is_file())
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
                files += 1
    rows = 0
    if db.exists():
        conn = sqlite3.connect(db, timeout=5)
        try:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            for t in tables:
                rows += conn.execute(f'DELETE FROM "{t}"').rowcount
            conn.commit()
            conn.execute("VACUUM")
        finally:
            conn.close()
    talks = len(sessions._store)
    sessions._store.clear()
    (ws / "public").mkdir(parents=True, exist_ok=True)
    return {"files": files, "rows": rows, "sessions": talks}
