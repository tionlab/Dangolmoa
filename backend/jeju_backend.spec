# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 설정 — 백엔드를 jeju-backend(.exe) 폴더 하나로 묶는다 (onedir).

    pyinstaller --noconfirm jeju_backend.spec          (backend 폴더에서, 보통은 scripts/build_backend.* 가 부름)

담는 것: agent · server · tools 코드 전부(툴은 자동 등록이라 새 파일도 다시 빌드하면 들어감), 설정 파일,
         data/{public, meta, dummy, fonts}, 툴 코드가 이름으로 부르는 data/hub/raw 파일만.
안 담는 것: .env · data/center(센터 원본) · data/hub/raw 나머지(900MB) · workspace.
"""
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

BACKEND = Path(SPECPATH).resolve()
DATA_DIRS = ["public", "meta", "dummy", "fonts"]
RAW_MAX_BYTES = 50_000_000          # 툴이 직접 읽는 원본이라도 이보다 크면 넣지 않는다 (정리본을 쓰게)
SKIP = re.compile(r"(__pycache__|\.pyc$|\.py$|\.bak|~$)")


def tree(src: Path, dest: str, skip=SKIP):
    """src 아래 파일 → (파일, 묶음 안 폴더) 목록"""
    out = []
    for p in sorted(src.rglob("*")):
        if p.is_file() and not skip.search(str(p.relative_to(BACKEND))):
            out.append((str(p), str(Path(dest) / p.parent.relative_to(src))))
    return out


def raw_used_by_tools():
    """tools/*.py 안에 파일 이름이 그대로 적힌 허브 원본만 고른다 (e1 · e2 · e3 처럼 원본을 직접 읽는 툴용)."""
    raw = BACKEND / "data" / "hub" / "raw"
    if not raw.is_dir():
        return []
    src = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in (BACKEND / "tools").rglob("*.py"))
    return [(str(p), "data/hub/raw") for p in sorted(raw.iterdir())
            if p.is_file() and p.name in src and p.stat().st_size <= RAW_MAX_BYTES]


datas = []
datas += [(str(BACKEND / "agent" / n), "agent") for n in ("config.yaml", "system_prompt.md")]
datas += [(str(p), "db") for p in sorted((BACKEND / "db").glob("*.sql"))]
# 툴 소스도 함께 넣는다: pkgutil 자동 등록과 e2 처럼 형제 .py 를 경로로 여는 툴이 묶인 앱에서도 그대로 동작하게
datas += tree(BACKEND / "tools", "tools", skip=re.compile(r"__pycache__|\.pyc$"))
for d in DATA_DIRS:
    datas += tree(BACKEND / "data" / d, f"data/{d}")
datas += [(str(BACKEND / "data" / "center" / "README.md"), "data/center")]
datas += raw_used_by_tools()
datas += collect_data_files("holidays")
datas += collect_data_files("imageio_ffmpeg")      # D5 발표 영상용 ffmpeg 실행 파일 (빌드하는 OS 의 것이 들어간다)


def own_modules(pkg: str):
    """우리 패키지는 파일을 훑어 모듈 이름을 만든다 (import 하지 않으니 .env 를 읽지 않고, 팀원이 추가한 툴도 다시 빌드하면 자동 포함)"""
    root = BACKEND / pkg
    return [".".join(p.relative_to(BACKEND).with_suffix("").parts).removesuffix(".__init__")
            for p in sorted(root.rglob("*.py")) if "__pycache__" not in p.parts]


hiddenimports = []
for pkg in ("tools", "agent", "server"):
    hiddenimports += own_modules(pkg)
for pkg in ("uvicorn", "holidays", "google.genai"):
    hiddenimports += collect_submodules(pkg, filter=lambda name: ".tests" not in name)
hiddenimports += ["pymysql", "openpyxl", "pypdf", "PIL.Image", "yaml", "dotenv", "sqlite3", "imageio_ffmpeg"]

a = Analysis(
    [str(BACKEND / "server_entry.py")],
    pathex=[str(BACKEND)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "jupyter", "notebook", "pytest", "PyQt5", "PySide6"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [("X utf8_mode=1", None, "OPTION")],
    exclude_binaries=True,
    name="jeju-backend",
    console=True,            # Electron 이 창 없이(windowsHide) 띄우고 표준 출력을 로그 파일로 받는다
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="jeju-backend", upx=False)
