"""설치 파일 만들기 (scripts/release.py 가 부른다). electron-builder 를 이 서버(리눅스) 한 곳에서 돌린다.

  linux-x64  → AppImage · deb
  win-x64    → NSIS 설치 파일(.exe). 서명 없음 (첫 실행 때 「추가 정보 → 실행」)
  mac-x64 · mac-arm64 → .app 을 만든 뒤 rcodesign 으로 임시(ad-hoc) 서명하고 zip (Apple 실리콘은 서명이 없으면 안 켜짐)
작업 폴더는 /dev/shm (빌드 속도와 디스크 여유를 위해, JEJU_RELEASE_STAGE 로 바꿀 수 있음), 결과만 releases/installers/ 로 옮긴다.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

SHELL_FILES = ["main.js", "backend.js", "updater.js", "preload.js", "splash.html"]
AFTER_PACK = """// electron-builder afterSign(아이콘 넣기 rcedit 가 끝난 뒤): Windows 판이면 포장된 폴더 안의 서명 없는 .exe · .dll · .pyd · .node 를 우리 인증서로 서명 (scripts/sign_win.py)
const { execFileSync } = require('child_process');
module.exports = async (ctx) => {
  if (ctx.electronPlatformName !== 'win32' || !process.env.JEJU_SIGN_SCRIPT) return;
  execFileSync('python3', [process.env.JEJU_SIGN_SCRIPT, ctx.appOutDir], { stdio: 'inherit' });
};
"""
FLAGS = {"linux-x64": ("--linux", "--x64"), "win-x64": ("--win", "--x64"), "win-ia32": ("--win", "--ia32"), "mac-x64": ("--mac", "--x64"), "mac-arm64": ("--mac", "--arm64")}
KIND = {".exe": "", ".AppImage": "-appimage", ".deb": "-deb", ".zip": ""}


def _sh(cmd: list[str], **kw) -> None:
    print("$", " ".join(map(str, cmd))[:200], flush=True)
    subprocess.run(cmd, check=True, **kw)


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _prepare_app(root: Path, stage: Path, ver: str, shell: str) -> Path:
    """electron 껍데기 + node_modules (의존성이 바뀔 때만 npm install)"""
    app = stage / "app"
    app.mkdir(parents=True, exist_ok=True)
    for f in SHELL_FILES:
        shutil.copy(root / "electron" / f, app / f)          # 파일 시각은 건드리지 않음 (작업 폴더 주인이 달라도 되게)
    shutil.copytree(root / "electron" / "build", app / "build", dirs_exist_ok=True)
    pkg = json.loads((root / "electron" / "package.json").read_text())
    pkg.pop("build", None)
    pkg.update(version=ver, jejuShell=shell, homepage="https://github.com/tionlab/Dangolmoa", desktopName="dangolmoa.desktop")
    (app / "package.json").write_text(json.dumps(pkg, ensure_ascii=False, indent=1))
    (app / "afterPack.js").write_text(AFTER_PACK)
    deps = json.dumps([pkg.get("dependencies"), pkg.get("devDependencies")], sort_keys=True)
    mark = app / ".deps"
    if not (app / "node_modules").exists() or not mark.exists() or mark.read_text() != deps:
        _sh(["npm", "install", "--no-audit", "--no-fund", "--cache", str(stage / "cache" / "npm")], cwd=app)
        mark.write_text(deps)
    return app


def _config(stage: Path, plat: str, runtime: Path, bundle: Path, data: Path, res: Path) -> dict:
    os_, arch = plat.split("-")
    conf = {
        "appId": "kr.jeju.store-agent", "productName": "단골모아(JEJU)",
        "artifactName": f"dangolmoa-${{version}}-{plat}.${{ext}}",
        "directories": {"output": str(stage / f"dist-{plat}"), "buildResources": "build"},
        "files": [*SHELL_FILES, "package.json", "build/icon.png"],
        "asar": True, "compression": "normal", "afterSign": "./afterPack.js",
        "extraResources": [{"from": str(bundle), "to": "bundle"}, {"from": str(data), "to": "data"},
                           {"from": str(runtime), "to": "runtime"}, {"from": str(res / "app-config.json"), "to": "app-config.json"}],
    }
    if os_ == "win":
        conf["win"] = {"target": [{"target": "nsis", "arch": [arch]}], "icon": "build/icon.ico", "signAndEditExecutable": True}   # 실행 파일 아이콘 · 정보를 rcedit(wine)로 넣는다
        conf["nsis"] = {"oneClick": False, "perMachine": False, "allowToChangeInstallationDirectory": True,
                        "createDesktopShortcut": True, "shortcutName": "단골모아(JEJU)", "differentialPackage": False,
                        "installerIcon": "build/icon.ico", "uninstallerIcon": "build/icon.ico", "installerHeaderIcon": "build/icon.ico"}
    elif os_ == "linux":
        conf["linux"] = {"target": ["AppImage", "deb"], "category": "Office", "executableName": "dangolmoa", "icon": "build/icon.png",
                         "maintainer": "Dangolmoa Team <dangolmoa@localhost>", "synopsis": "제주 소상공인 AI 도우미"}
    else:
        conf["mac"] = {"target": [{"target": "dir", "arch": [arch]}], "identity": None, "icon": "build/icon.png",
                       "category": "public.app-category.business", "hardenedRuntime": False, "gatekeeperAssess": False}
    return conf


def _mac_zip(dist: Path, plat: str, ver: str, rcodesign: str | None) -> Path:
    app = next(dist.rglob("*.app"))
    if rcodesign:
        _sh([rcodesign, "sign", str(app)])               # 인증서 없이 임시(ad-hoc) 서명
    out = dist / f"dangolmoa-{ver}-{plat}.zip"
    _sh(["zip", "-qry", str(out), app.name], cwd=app.parent)   # -y: 프레임워크 안의 링크를 그대로
    return out


def build_installers(root: Path, stage: Path, rel: Path, ver: str, shell: str, bundle: Path, data: Path,
                     cfg: dict, plats: list[str], keep: dict) -> dict:
    app = _prepare_app(root, stage, ver, shell)
    res = stage / "res"
    res.mkdir(parents=True, exist_ok=True)
    (res / "app-config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1))
    (res / "app-config.json").chmod(0o600)
    env = {**os.environ, "ELECTRON_CACHE": str(stage / "cache" / "electron"), "ELECTRON_BUILDER_CACHE": str(stage / "cache" / "builder"),
           "CSC_IDENTITY_AUTO_DISCOVERY": "false", "WINEPREFIX": str(stage / "wine"), "WINEDEBUG": "-all", "WINEDLLOVERRIDES": "mscoree,mshtml=", "JEJU_SIGN_SCRIPT": str(root / "scripts" / "sign_win.py")}
    rcodesign = shutil.which("rcodesign") or (str(stage / "tools" / "rcodesign") if (stage / "tools" / "rcodesign").exists() else None)
    out_dir = rel / "installers"
    out_dir.mkdir(parents=True, exist_ok=True)
    made: dict = {}
    for plat in plats:
        runtime = root / "electron" / "runtime" / plat
        if not (runtime / "runtime.json").exists():
            print(f"! {plat} 이식형 파이썬이 없어 건너뜀 (bash scripts/build_runtime.sh {plat})")
            continue
        conf_file = stage / f"builder-{plat}.json"
        conf_file.write_text(json.dumps(_config(stage, plat, runtime, bundle, data, res), ensure_ascii=False, indent=1))
        dist = stage / f"dist-{plat}"
        shutil.rmtree(dist, ignore_errors=True)
        try:
            _sh(["npx", "electron-builder", "--config", str(conf_file), *FLAGS[plat], "--publish", "never"], cwd=app, env=env)
            files = [_mac_zip(dist, plat, ver, rcodesign)] if plat.startswith("mac") else \
                [p for p in dist.iterdir() if p.is_file() and p.suffix in KIND and p.name.startswith(f"dangolmoa-{ver}")]
        except subprocess.CalledProcessError as e:
            print(f"! {plat} 설치 파일 실패: {e}")
            continue
        for f in files:
            if f.suffix == ".exe":                       # 설치 파일 자체도 서명 (안의 파일은 afterPack 에서)
                _sh(["python3", str(root / "scripts" / "sign_win.py"), str(f)])
            key = plat + KIND[f.suffix]
            dest = out_dir / f.name
            shutil.move(str(f), dest)
            made[key] = {"url": dest.relative_to(rel).as_posix(), "name": dest.name, "size": dest.stat().st_size,
                         "sha256": _sha256(dest), "signed": "ad-hoc" if plat.startswith("mac") and rcodesign else ("self-signed" if plat.startswith("win") else False)}
        shutil.rmtree(dist, ignore_errors=True)
    result = {**{k: v for k, v in keep.items() if k not in made and (rel / v["url"]).exists()}, **made}
    live = {v["url"] for v in result.values()}
    for p in out_dir.iterdir():                          # 목록에 없는 예전 설치 파일은 지운다
        if f"installers/{p.name}" not in live:
            p.unlink()
    return result
