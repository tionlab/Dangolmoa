#!/usr/bin/env bash
# 백엔드를 PyInstaller 로 묶는다 → backend/dist/jeju-backend/ (Linux · macOS 점검용. Windows 는 build_backend.ps1)
#   BUILD_VENV=<경로>  빌드 전용 가상환경 (기본 backend/.venv-build, 없으면 만든다)
#   DIST_DIR=<경로>    결과 폴더 (기본 backend/dist) · WORK_DIR 은 중간 파일
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKEND="$ROOT/backend"
BUILD_VENV="${BUILD_VENV:-$BACKEND/.venv-build}"
DIST_DIR="${DIST_DIR:-$BACKEND/dist}"
WORK_DIR="${WORK_DIR:-$BACKEND/build}"
PY="${PYTHON:-python3.11}"

if [[ ! -x "$BUILD_VENV/bin/python" ]]; then
  "$PY" -m venv "$BUILD_VENV"
  "$BUILD_VENV/bin/pip" install -q --upgrade pip
fi
"$BUILD_VENV/bin/pip" install -q -r "$BACKEND/requirements.txt" -r "$BACKEND/requirements-build.txt"

cd "$BACKEND"
# .env 는 읽지도 묶지도 않는다 (빌드 중 툴 패키지를 훑을 때 키가 섞이지 않게 없는 파일을 가리킨다)
JEJU_ENV_FILE="$WORK_DIR/no.env" "$BUILD_VENV/bin/pyinstaller" --noconfirm --clean \
  --distpath "$DIST_DIR" --workpath "$WORK_DIR" jeju_backend.spec
echo "완료: $DIST_DIR/jeju-backend  ($(du -sh "$DIST_DIR/jeju-backend" | cut -f1))"
