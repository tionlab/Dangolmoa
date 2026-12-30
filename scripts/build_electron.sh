#!/usr/bin/env bash
# 설치형 앱 점검용 빌드 (Linux) → electron/dist/linux-unpacked  (Windows 설치 파일은 build_electron.ps1)
#   ELECTRON_DIR=<경로>   electron 폴더 사본에서 빌드할 때 (기본 저장소의 electron/)
#   SKIP_FRONTEND=1 · SKIP_BACKEND=1   이미 만든 결과를 다시 쓸 때
#   값: JEJU_LLM_BASE_URL · JEJU_IMAGE_BASE_URL · JEJU_IMAGE_MODEL · KAKAO_JS_KEY · KAKAO_REST_API_KEY · JEJU_PORT(기본 23453)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ELECTRON_DIR="${ELECTRON_DIR:-$ROOT/electron}"
BACKEND_DIST="${DIST_DIR:-$ROOT/backend/dist}/jeju-backend"
RES="$ELECTRON_DIR/resources"

[[ "${SKIP_FRONTEND:-}" == 1 ]] || bash "$ROOT/scripts/build_frontend.sh"
[[ "${SKIP_BACKEND:-}" == 1 ]] || bash "$ROOT/scripts/build_backend.sh"

rm -rf "$RES" && mkdir -p "$RES/frontend"
cp -r "$BACKEND_DIST" "$RES/backend"
cp -r "$ROOT/frontend/out" "$RES/frontend/out"
python3 - "$ELECTRON_DIR/app-config.json" "$RES/app-config.json" <<'EOF'
import json, os, sys
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
cfg["port"] = int(os.environ.get("JEJU_PORT") or cfg.get("port") or 23453)
cfg["env"]["JEJU_LLM_MODE"] = "endpoint"
for k in ("JEJU_LLM_BASE_URL", "JEJU_IMAGE_BASE_URL", "JEJU_IMAGE_MODEL", "KAKAO_JS_KEY", "KAKAO_REST_API_KEY"):
    cfg["env"][k] = os.environ.get(k) or cfg["env"].get(k, "")
json.dump(cfg, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=2)
EOF

cd "$ELECTRON_DIR"
[[ -d node_modules ]] || npm install --no-audit --no-fund
npx electron-builder --linux dir
echo "완료: $ELECTRON_DIR/dist/linux-unpacked"
