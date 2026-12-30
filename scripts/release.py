#!/usr/bin/env python3
"""배포: 지금 작업 폴더로 앱 묶음 · 자료 묶음 · 설치 파일을 만들어 배포 서버 폴더(releases/)에 올린다.
웹 화면(frontend/out)도 같은 빌드를 쓰므로, 배포하면 웹과 앱이 같은 판이 된다.

  python3 scripts/release.py                    # 전부: 묶음 + 설치 파일(linux · win · mac)
  python3 scripts/release.py --bundle-only      # 바로 업데이트 묶음만 (설치 파일은 그대로)
  python3 scripts/release.py --targets linux,win
  기본: 설치 파일에 외부 API 키를 하나도 넣지 않는다. 네이버 · 카카오 · 기상청 · 국세청은 대리 호출 서버(/ext)로.
  ... --with-keys      (특별한 경우만) backend/.env 의 외부 API 키를 설치 파일에 넣음
  ... --notes "바뀐 점 한 줄"   ... --skip-frontend (화면 빌드 생략)

결과 (releases/, 웹에서 /releases/ 로 보임)
  latest.json                       버전 · 배포일 · 커밋 · 묶음 · 자료 · 설치 파일 (앱의 업데이트 확인이 읽음)
  bundles/bundle-<버전>.tar.gz      화면 · 백엔드 소스 · Rust 실행 파일 (최근 3개)
  data/data-<자료버전>.tar.gz       공개데이터 (바뀔 때만 새로)
  installers/dangolmoa-<버전>-<운영체제>.<exe|AppImage|deb|zip>   (최신판만)
버전 = electron/package.json 의 앞 두 자리 + 커밋 수 (예: 1.0.42). 이식형 파이썬은 scripts/build_runtime.sh 가 미리 만든다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REL = Path(os.environ.get("JEJU_RELEASE_DIR", ROOT / "releases"))   # 시험할 때는 다른 폴더로
STAGE = Path(os.environ.get("JEJU_RELEASE_STAGE", "/dev/shm/dangolmoa-build"))
KST = timezone(timedelta(hours=9))
PLATS = {"linux": ["linux-x64"], "win": ["win-x64", "win-ia32"], "mac": ["mac-arm64", "mac-x64"]}
KEY_NAMES = ["KAKAO_JS_KEY", "KAKAO_REST_API_KEY", "KMA_ASOS_SERVICE_KEY", "KMA_J_SERVICE_KEY", "DATA_GO_KR_SERVICE_KEY",
             "NAVER_CLIENT_ID_KEY", "JEJU_CLIENT_SECRET_KEY"]
CODE = ["agent", "server", "tools", "db", "server_entry.py", "requirements.txt"]
SHELL_FILES = ["main.js", "backend.js", "updater.js", "preload.js", "splash.html", "build/icon.png"]
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", "*.bak*", ".env*", "*.part", ".DS_Store")


def sh(cmd: list[str], **kw) -> str:
    print("$", " ".join(map(str, cmd))[:200], flush=True)
    return subprocess.run(cmd, check=True, text=True, stdout=subprocess.PIPE if kw.pop("capture", False) else None, **kw).stdout or ""


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def version() -> tuple[str, str]:
    major, minor = json.loads((ROOT / "electron" / "package.json").read_text())["version"].split(".")[:2]
    dirty = "+" if git("status", "--porcelain", "-uno") else ""
    return f"{major}.{minor}.{git('rev-list', '--count', 'HEAD')}", git("rev-parse", "--short", "HEAD") + dirty


def make_data() -> tuple[Path, str]:
    """공개데이터 묶음: backend/data 전체에서 센터 CSV · 허브 목록 xlsx(배포 금지) · 캐시만 뺀다"""
    d = STAGE / "data"
    shutil.rmtree(d, ignore_errors=True)
    skip = shutil.ignore_patterns("__pycache__", "*.pyc", "*.bak*", "데이터 목록*", "hub_catalog*")

    def ignore(src: str, names: list[str]) -> set[str]:
        out = set(skip(src, names))
        if Path(src).name == "center":
            out |= {n for n in names if n != "README.md"}
        return out
    shutil.copytree(ROOT / "backend" / "data", d, ignore=ignore, symlinks=False)
    h, n, size = hashlib.sha256(), 0, 0
    for p in sorted(x for x in d.rglob("*") if x.is_file()):
        rel = p.relative_to(d).as_posix()
        h.update(f"{rel}\0{p.stat().st_size}\0{sha256(p)}\n".encode())
        n, size = n + 1, size + p.stat().st_size
    ver = "d-" + h.hexdigest()[:12]
    (d / "data.json").write_text(json.dumps({"version": ver, "files": n, "bytes": size}, ensure_ascii=False))
    return d, ver


def make_bundle(ver: str, commit: str, runtime_version: str, data_version: str) -> tuple[Path, dict]:
    b = STAGE / "bundle"
    shutil.rmtree(b, ignore_errors=True)
    for name in CODE:
        src = ROOT / "backend" / name
        (shutil.copytree(src, b / "backend" / name, ignore=SKIP) if src.is_dir() else (b / "backend").mkdir(parents=True, exist_ok=True)
         or shutil.copy2(src, b / "backend" / name))
    shutil.copytree(ROOT / "frontend" / "out", b / "frontend" / "out")
    sh([str(ROOT / "backend" / ".venv" / "bin" / "python"), "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash", str(b / "backend")])
    for plat_dir in sorted((ROOT / "rust" / "jeju-core" / "dist").glob("*")):
        shutil.copytree(plat_dir, b / "core" / plat_dir.name)
        for f in (b / "core" / plat_dir.name).iterdir():
            f.chmod(0o755)
    if (b / "core" / "win-x64").exists():                 # 바로 업데이트 묶음의 Windows 실행 파일도 우리 인증서로 서명
        sh(["python3", str(ROOT / "scripts" / "sign_win.py"), str(b / "core" / "win-x64")])
    meta = {"version": ver, "date": datetime.now(KST).isoformat(timespec="seconds"), "commit": commit,
            "runtime_version": runtime_version, "data_version": data_version}
    (b / "bundle.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    return b, meta


def tar_gz(src: Path, out: Path) -> dict:
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    sh(["tar", "-C", str(src), "--use-compress-program", "pigz -6", "-cf", str(tmp), "."])
    tmp.replace(out)
    return {"url": out.relative_to(REL).as_posix(), "sha256": sha256(out), "size": out.stat().st_size}


def env_keys() -> dict:
    vals = {}
    try:
        for line in (ROOT / "backend" / ".env").read_text(encoding="utf-8").splitlines():
            k, _, v = line.partition("=")
            if k.strip() in KEY_NAMES and v.strip():
                vals[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        print("! backend/.env 를 읽지 못해 외부 API 키 없이 만듭니다 (jeju 계정으로 실행하세요)")
    return vals


def shell_hash() -> str:
    h = hashlib.sha256()
    for f in SHELL_FILES:
        h.update((ROOT / "electron" / f).read_bytes())
    h.update(json.dumps(json.loads((ROOT / "electron" / "package.json").read_text()).get("dependencies", {}), sort_keys=True).encode())
    return h.hexdigest()[:12]


from release_builder import build_installers  # noqa: E402  (설치 파일 만들기는 scripts/release_builder.py)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--targets", default="linux,win,mac")
    ap.add_argument("--bundle-only", action="store_true")
    ap.add_argument("--with-keys", action="store_true")
    ap.add_argument("--skip-frontend", action="store_true")
    ap.add_argument("--notes", default="")
    a = ap.parse_args()
    STAGE.mkdir(parents=True, exist_ok=True)
    ver, commit = version()
    runtime_version = json.loads((ROOT / "electron" / "runtime" / "linux-x64" / "runtime.json").read_text())["runtime_version"]
    print(f"== 단골모아(JEJU) {ver} ({commit}) · 런타임 {runtime_version}", flush=True)
    if not a.skip_frontend:
        sh(["npm", "run", "build"], cwd=ROOT / "frontend")
    data_dir, data_ver = make_data()
    bundle_dir, meta = make_bundle(ver, commit, runtime_version, data_ver)
    data_tar = REL / "data" / f"data-{data_ver}.tar.gz"
    data_info = ({"url": data_tar.relative_to(REL).as_posix(), "sha256": sha256(data_tar), "size": data_tar.stat().st_size}
                 if data_tar.exists() else tar_gz(data_dir, data_tar))
    bundle_info = tar_gz(bundle_dir, REL / "bundles" / f"bundle-{ver}.tar.gz")
    old = json.loads((REL / "latest.json").read_text()) if (REL / "latest.json").exists() else {}
    shell = shell_hash()
    installers = old.get("installers", {}) if a.bundle_only else {}
    if not a.bundle_only:
        cfg = json.loads((ROOT / "electron" / "app-config.json").read_text())
        if a.with_keys:
            cfg["env"].update(env_keys())
        installers = build_installers(ROOT, STAGE, REL, ver, shell, bundle_dir, data_dir, cfg,
                                      [p for t in a.targets.split(",") for p in PLATS.get(t.strip(), [])], keep=installers)
    elif old.get("shell") and old["shell"] != shell:
        print("! 앱 껍데기(electron/*.js)가 바뀌었습니다. 설치 파일도 새로 만들어야 바로 업데이트가 됩니다.")
        shell = old["shell"]
    latest = {**meta, "notes": a.notes, "shell": shell, "bundle": bundle_info,
              "data": {"version": data_ver, **data_info}, "installers": installers}
    (REL / "latest.json.tmp").write_text(json.dumps(latest, ensure_ascii=False, indent=1))
    (REL / "latest.json.tmp").replace(REL / "latest.json")
    # 정리: 묶음은 최근 3개, 자료는 지금 것만
    for p in sorted((REL / "bundles").glob("bundle-*.tar.gz"), key=lambda x: x.stat().st_mtime)[:-3]:
        p.unlink()
    for p in (REL / "data").glob("data-*.tar.gz"):
        if p.name != data_tar.name:
            p.unlink()
    cert = ROOT / "docs" / "signing"                     # 센터 운영자용 공개 인증서 · 등록 스크립트도 배포 폴더에
    if cert.is_dir():
        shutil.copytree(cert, REL / "cert", dirs_exist_ok=True)
    print(f"== 배포 완료 {ver} · 묶음 {bundle_info['size'] / 1e6:.1f}MB · 자료 {data_info['size'] / 1e6:.0f}MB · 설치 파일 {len(installers)}개", flush=True)


if __name__ == "__main__":
    t0 = time.time()
    main()
    print(f"({time.time() - t0:.0f}초)")
