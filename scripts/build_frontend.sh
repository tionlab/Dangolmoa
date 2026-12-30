#!/usr/bin/env bash
# 채팅 화면(Next.js) 정적 빌드 → frontend/out (백엔드가 같은 포트에서 바로 서빙, 재시작 불필요)
set -euo pipefail
cd "$(dirname "$0")/../frontend"
export NEXT_TELEMETRY_DISABLED=1
[[ -d node_modules ]] || npm install --no-audit --no-fund
npm run build
echo "완료: frontend/out"
