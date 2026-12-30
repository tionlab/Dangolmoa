"""설치형 앱(Electron)용 백엔드 실행 진입점 — PyInstaller 가 이 파일을 jeju-backend(.exe) 로 묶는다.

    jeju-backend --host 127.0.0.1 --port 23460 --workspace <쓰기 가능한 폴더>
    jeju-backend script.py          run_python 기본 툴이 sys.executable 로 분석 코드를 돌릴 때 (묶인 pandas 로 실행)

개발 서버는 이 파일을 쓰지 않는다 (uvicorn server.main:app --reload).
경로: 묶인 앱에서는 모듈 __file__ 이 sys._MEIPASS 아래를 가리키므로 data/ · agent/config.yaml 은 그 아래에 함께 넣는다 (jeju_backend.spec).
"""
from __future__ import annotations

import argparse
import os
import runpy
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def _run_script(argv: list[str]) -> bool:
    """`jeju-backend 파일.py` 로 불리면 서버 대신 그 파일을 실행한다 (run_python 툴)."""
    if len(argv) > 1 and argv[1].endswith(".py") and Path(argv[1]).is_file():
        sys.argv = argv[1:]
        runpy.run_path(argv[1], run_name="__main__")
        return True
    return False


def _utf8_stdio() -> None:
    """Windows 파이프는 기본이 CP949 라 한글 로그 · run_python 출력이 깨진다 → UTF-8 로 고정"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _exit_with_parent() -> None:
    """Electron 이 표준 입력 파이프를 쥐고 있다가 어떻게든 끝나면(비정상 종료 포함) 파이프가 닫힌다 → 백엔드도 바로 끝낸다.
    남은 백엔드가 23453 포트를 붙잡아 다음 실행이 다른 포트(카카오 미등록)로 밀리는 일을 막는다."""
    import threading

    def watch() -> None:
        try:
            sys.stdin.buffer.read()
        finally:
            os._exit(0)
    threading.Thread(target=watch, name="parent-watch", daemon=True).start()


def main(argv: list[str]) -> None:
    _utf8_stdio()
    if _run_script(argv):
        return
    ap = argparse.ArgumentParser(description="제주 소상공인 도움 Agent 백엔드 (설치형 앱)")
    ap.add_argument("--host", default=os.environ.get("JEJU_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("JEJU_PORT", "23460")))
    ap.add_argument("--workspace", default=os.environ.get("JEJU_WORKSPACE", ""))
    ap.add_argument("--web-dir", default=os.environ.get("JEJU_WEB_DIR", ""))
    ap.add_argument("--exit-with-stdin", action="store_true", help="표준 입력이 닫히면 종료 (Electron 이 붙여 줌)")
    args = ap.parse_args(argv[1:])
    if args.exit_with_stdin:
        _exit_with_parent()

    # 설정 모듈이 읽기 전에 환경변수를 정한다 (agent.settings 는 import 시점에 값을 읽음)
    if args.workspace:
        os.environ["JEJU_WORKSPACE"] = args.workspace
    elif FROZEN:   # Electron 없이 exe 만 실행해도 쓰기 가능한 곳을 쓰게
        os.environ["JEJU_WORKSPACE"] = str(Path.home() / ".jeju-store-agent" / "workspace")
    if args.web_dir:
        os.environ["JEJU_WEB_DIR"] = args.web_dir
    if FROZEN:
        os.environ.setdefault("JEJU_DB_ENGINE", "sqlite")   # 설치형 앱에는 MariaDB 가 없다
    Path(os.environ.get("JEJU_WORKSPACE") or HERE / "workspace").mkdir(parents=True, exist_ok=True)
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))

    import uvicorn
    from server.main import app

    uvicorn.run(app, host=args.host, port=args.port, log_level="info", access_log=False)


if __name__ == "__main__":
    main(sys.argv)
