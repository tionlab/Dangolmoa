#!/usr/bin/env python3
"""Windows 실행 파일 서명 (자체 코드 서명 인증서 「Dangolmoa JEJU Code Signing」).

  python3 scripts/sign_win.py <파일 또는 폴더> …     # 폴더면 그 안의 .exe · .dll · .pyd · .node 전부

- 이미 서명이 있는 파일(Microsoft · 파이썬 재단 등)은 건드리지 않는다. 서명이 없는 것에만 우리 서명을 넣는다.
- 운영자가 서명에 쓴 인증서(.cer)를 「신뢰」로 등록하면 이 서명이 붙은 파일이 한 번에 허용된다.
- 인증서 · 비밀 키: ~/.config/dangolmoa-signing/{cert.pem,key.pem} (저장소에 넣지 않음, JEJU_SIGN_DIR 로 바꿀 수 있음)
- 도구: osslsigncode (apt). 타임스탬프는 넣지 않는다 (바깥 서버를 부르지 않게). 인증서 유효기간 2031-11 까지.
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

SIGN_DIR = Path(os.environ.get("JEJU_SIGN_DIR", str(Path.home() / ".config/dangolmoa-signing")))
EXTS = {".exe", ".dll", ".pyd", ".node"}
NAME, URL = "단골모아(JEJU)", "https://github.com/tionlab/Dangolmoa"


def signed(p: Path) -> bool | None:
    """PE 의 서명 칸(데이터 디렉터리 4번)이 차 있으면 True, PE 가 아니면 None"""
    try:
        with p.open("rb") as f:
            head = f.read(4096)
        if head[:2] != b"MZ":
            return None
        pe = struct.unpack_from("<I", head, 0x3C)[0]
        if head[pe:pe + 4] != b"PE\0\0":
            return None
        opt = pe + 24
        magic = struct.unpack_from("<H", head, opt)[0]
        dirs = opt + (112 if magic == 0x20B else 96)
        _addr, size = struct.unpack_from("<II", head, dirs + 4 * 8)
        return size > 0
    except (OSError, struct.error):
        return None


def sign(p: Path) -> bool:
    out = p.with_name(p.name + ".signing")
    r = subprocess.run(["osslsigncode", "sign", "-certs", str(SIGN_DIR / "cert.pem"), "-key", str(SIGN_DIR / "key.pem"),
                        "-n", NAME, "-i", URL, "-h", "sha256", "-in", str(p), "-out", str(out)], capture_output=True, text=True)
    if r.returncode != 0 or not out.exists():
        out.unlink(missing_ok=True)
        print(f"! 서명 실패 {p.name}: {(r.stderr or r.stdout).strip()[:120]}")
        return False
    shutil.copymode(p, out)
    out.replace(p)
    return True


def main(paths: list[str]) -> int:
    files = []
    for a in paths:
        q = Path(a)
        files += [x for x in q.rglob("*") if x.is_file() and x.suffix.lower() in EXTS] if q.is_dir() else [q]
    done = skipped = failed = 0
    for f in files:
        state = signed(f)
        if state is None or state:
            skipped += 1
            continue
        if sign(f):
            done += 1
        else:
            failed += 1
    print(f"서명 {done}개 · 이미 서명됨/PE 아님 {skipped}개 · 실패 {failed}개")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
