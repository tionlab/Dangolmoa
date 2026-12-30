#!/usr/bin/env bash
# 설치형 앱에 넣을 운영체제별 「이식형 파이썬 + 백엔드 패키지」를 이 서버 한 곳에서 만든다.
#   bash scripts/build_runtime.sh            # 5개 모두 (linux-x64 · win-x64 · win-ia32 · mac-x64 · mac-arm64)
#   bash scripts/build_runtime.sh win-x64    # 하나만
#   bash scripts/build_runtime.sh --force    # 패키지 목록이 같아도 다시 만들기
# 결과: electron/runtime/<plat>/{python/, site-packages/, runtime.json}   (git 무시)
# 파이썬: python-build-standalone (astral-sh) 3.11 install_only_stripped (디버그 정보 뺀 판). 패키지: 그 플랫폼용 휠만 (pip --platform --only-binary)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)
OUT="$ROOT/electron/runtime"
CACHE="$OUT/.cache"
PBS_TAG="${PBS_TAG:-20261110}"
PY_VER="${PY_VER:-3.11.18}"
REQ="$ROOT/backend/requirements.txt"
FORCE=0
ONLY=()
for a in "$@"; do [[ "$a" == "--force" ]] && FORCE=1 || ONLY+=("$a"); done

declare -A TRIPLE=([linux-x64]=x86_64-unknown-linux-gnu [win-x64]=x86_64-pc-windows-msvc [win-ia32]=i686-pc-windows-msvc [mac-x64]=x86_64-apple-darwin [mac-arm64]=aarch64-apple-darwin)
declare -A PLATS=([linux-x64]="manylinux2014_x86_64 manylinux_2_17_x86_64 manylinux_2_28_x86_64 linux_x86_64"
                  [win-x64]="win_amd64"
                  [win-ia32]="win32"
                  [mac-x64]="macosx_10_9_x86_64 macosx_10_12_x86_64 macosx_10_13_x86_64 macosx_10_15_x86_64 macosx_11_0_x86_64 macosx_12_0_x86_64 macosx_13_0_x86_64"
                  [mac-arm64]="macosx_11_0_arm64 macosx_12_0_arm64 macosx_13_0_arm64 macosx_14_0_arm64")
# 운영체제에 없는 선택 패키지(uvicorn[standard] 의 uvloop 등)를 빼고 실제 설치할 목록
reqs_for() {
  local plat="$1"
  sed 's/[[:space:]]*#.*$//' "$REQ" | sed '/^[[:space:]]*$/d' | sed 's/uvicorn\[standard\]/uvicorn/'
  echo "h11"; echo "websockets"; echo "watchfiles"
  [[ "$plat" != win-* ]] && echo "uvloop" && echo "httptools"
  [[ "$plat" == win-* ]] && echo "httptools" && echo "colorama"
  # 32비트 Windows: pandas 는 2.0.3 이 32비트 휠이 있는 마지막 판이고, 이 판은 numpy 1.x 로 빌드돼 numpy 2 와 함께 쓰면 깨진다
  [[ "$plat" == win-ia32 ]] && echo "pandas<2.1" && echo "numpy<2"
  true
}
REQ_HASH=$(sha256sum "$REQ" | cut -c1-12)
RUNTIME_VERSION="py${PY_VER}-${REQ_HASH}"
PIP="$ROOT/backend/.venv/bin/pip"
mkdir -p "$CACHE"

build_one() {
  local plat="$1" triple="${TRIPLE[$1]}" dir="$OUT/$1"
  if [[ $FORCE -eq 0 && -f "$dir/runtime.json" ]] && grep -q "\"$RUNTIME_VERSION\"" "$dir/runtime.json"; then
    echo "[$plat] 그대로 사용 ($RUNTIME_VERSION)"; return
  fi
  local tgz="cpython-${PY_VER}+${PBS_TAG}-${triple}-install_only_stripped.tar.gz"
  if [[ ! -f "$CACHE/$tgz" ]]; then
    echo "[$plat] 파이썬 받는 중: $tgz"
    curl -fsSL -o "$CACHE/$tgz.part" "https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_TAG}/${tgz}"
    mv "$CACHE/$tgz.part" "$CACHE/$tgz"
  fi
  rm -rf "$dir" && mkdir -p "$dir"
  tar -xzf "$CACHE/$tgz" -C "$dir"                      # → $dir/python/
  local plat_args=()
  for t in ${PLATS[$plat]}; do plat_args+=(--platform "$t"); done
  echo "[$plat] 패키지 설치 중"
  reqs_for "$plat" > "$dir/requirements.txt"
  "$PIP" install -q --disable-pip-version-check --no-compile --target "$dir/site-packages" "${plat_args[@]}" \
    --python-version 3.11 --implementation cp --abi cp311 --only-binary=:all: -r "$dir/requirements.txt"
  # 크기 줄이기: 테스트 · 캐시 · 헤더
  find "$dir" -type d \( -name __pycache__ -o -name tests -o -name test \) -prune -exec rm -rf {} + 2>/dev/null || true
  # 앱에 필요 없는 것: 헤더 · pip · tkinter(창 GUI) · idle · 테스트 모듈 (리눅스 · 맥은 lib/python3.11, 윈도우는 Lib)
  local py="$dir/python"
  rm -rf "$py/include" "$py/share" "$py/tcl" "$py"/lib/libtcl* "$py"/lib/libtk* "$py"/lib/tcl* "$py"/lib/tk* "$py"/lib/itcl* "$py"/lib/thread* 2>/dev/null || true
  for lib in "$py/lib/python3.11" "$py/Lib"; do
    [[ -d "$lib" ]] || continue
    rm -rf "$lib/ensurepip" "$lib/idlelib" "$lib/tkinter" "$lib/turtledemo" "$lib/test" "$lib/unittest/test" "$lib/lib2to3" \
           "$lib/site-packages/pip" "$lib/site-packages/pip-"* "$lib/site-packages/setuptools" "$lib/site-packages/setuptools-"* 2>/dev/null || true
  done
  find "$dir" -type l -delete                        # 링크는 설치 파일 포장(zip · NSIS)에서 깨질 수 있다. 실행은 bin/python3.11 을 직접 부른다
  rm -f "$py"/DLLs/_tkinter.pyd "$py"/DLLs/tcl*.dll "$py"/DLLs/tk*.dll "$py"/lib/python3.11/lib-dynload/_tkinter* 2>/dev/null || true
  # 미리 컴파일: 설치 때 .pyc 를 넣어 두지 않으면 첫 실행이 수천 개 파일을 컴파일하느라 몇 분 걸린다 (윈도우 백신이 겹치면 더).
  # 같은 3.11 이면 .pyc 는 운영체제와 상관없이 쓸 수 있다. 파일 시각이 바뀌어도 되도록 unchecked-hash.
  "$ROOT/backend/.venv/bin/python" -m compileall -q -j 0 --invalidation-mode unchecked-hash "$dir/site-packages" "$py/lib/python3.11" "$py/Lib" >/dev/null 2>&1 || true
  printf '{"plat": "%s", "python": "%s", "runtime_version": "%s", "built": "%s"}\n' "$plat" "$PY_VER" "$RUNTIME_VERSION" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$dir/runtime.json"
  echo "[$plat] 완료 $(du -sh "$dir" | cut -f1)"
}

for plat in "${ONLY[@]:-linux-x64 win-x64 win-ia32 mac-x64 mac-arm64}"; do
  for p in $plat; do build_one "$p"; done
done
chgrp -R jeju "$OUT" 2>/dev/null || true
echo "runtime_version=$RUNTIME_VERSION"
