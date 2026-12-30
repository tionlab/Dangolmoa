#!/usr/bin/env bash
# rust/jeju-core 를 4개 플랫폼용으로 빌드해 rust/jeju-core/dist/<plat>/jeju-core(.exe) 에 모은다.
#   plat: linux-x64 · win-x64 · win-ia32 · mac-x64 · mac-arm64
# 크로스 컴파일은 cargo-zigbuild + zig(pip 의 ziglang 패키지, target/.zig-venv 에 설치)를 쓴다. sudo 불필요.
# 사용: scripts/build_rust.sh            4개 모두 (실패한 플랫폼은 건너뛰고 마지막에 알림)
#       scripts/build_rust.sh linux-x64  골라서
# 못 만든 플랫폼은 앱이 Python 대체 구현으로 돈다 (backend/tools/_fast.py).
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CRATE="$ROOT/rust/jeju-core"
export PATH="$HOME/.cargo/bin:$PATH"
command -v cargo >/dev/null || { echo "cargo 가 없습니다 (rustup 설치 필요)"; exit 1; }

ALL="linux-x64 win-x64 win-ia32 mac-x64 mac-arm64"
WANT="${*:-$ALL}"
triple() { case "$1" in
  linux-x64) echo x86_64-unknown-linux-gnu;; win-x64) echo x86_64-pc-windows-gnu;; win-ia32) echo i686-pc-windows-gnu;;
  mac-x64) echo x86_64-apple-darwin;; mac-arm64) echo aarch64-apple-darwin;; esac; }

# zig: 이미 있으면 그대로, 없으면 pip 로 가상환경에 설치
ZVENV="$CRATE/target/.zig-venv"
if ! command -v zig >/dev/null; then
  mkdir -p "$CRATE/target"
  [ -x "$ZVENV/bin/python" ] || python3 -m venv "$ZVENV"
  "$ZVENV/bin/python" -m ziglang version >/dev/null 2>&1 || "$ZVENV/bin/pip" install -q ziglang
  export PATH="$ZVENV/bin:$PATH"          # cargo-zigbuild 가 `python3 -m ziglang` 으로 zig 를 찾는다
fi
command -v cargo-zigbuild >/dev/null || cargo install cargo-zigbuild

# mac: Xcode SDK 가 없다는 경고가 나오지만 std 만 쓰는 이 크레이트는 zig 의 libSystem 스텁으로 링크된다
cd "$CRATE"
FAILED=""
for plat in $WANT; do
  t="$(triple "$plat")"; [ -n "$t" ] || { echo "모르는 플랫폼: $plat"; FAILED="$FAILED $plat"; continue; }
  exe="jeju-core"; [[ "$plat" == win-* ]] && exe="jeju-core.exe"
  echo "== $plat ($t)"
  rustup target add "$t" >/dev/null 2>&1
  if [ "$plat" = linux-x64 ] && [ "$(uname -s)-$(uname -m)" = "Linux-x86_64" ]; then
    # 오래된 glibc 에서도 돌도록 zigbuild 로 glibc 2.17 기준으로 만든다
    cargo zigbuild --release --target "$t.2.17" || { FAILED="$FAILED $plat"; continue; }
  else
    cargo zigbuild --release --target "$t" || { FAILED="$FAILED $plat"; continue; }
  fi
  mkdir -p "dist/$plat" && cp "target/$t/release/$exe" "dist/$plat/$exe" && ls -l "dist/$plat/$exe"
done
[ -z "$FAILED" ] || { echo "빌드 못 한 플랫폼:$FAILED (그 플랫폼은 Python 대체 구현으로 동작)"; exit 1; }
echo "완료: $CRATE/dist"
