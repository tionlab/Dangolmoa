"""D5 발표 영상 만들기 (백그라운드 작업). 툴은 작업을 맡기고 바로 돌아가고, 화면은 status.json 을 물어 진행률을 본다.

순서: 배경(단색 또는 Krea 한 장) → 슬라이드 그림 → 모든 문장의 음성을 한 번에(VoxCPM2, 같은 목소리 · 같은 시드) → 문장마다 자막을 얹은 장면 → MP4 이어 붙이기.
결과: workspace/public/videos/<id>/ 의 promo.mp4 (자막은 화면에 구워 넣음) · slides/*.png · script.json · status.json (최근 KEEP_SETS 개만 남김)
ffmpeg 는 imageio-ffmpeg 가 함께 설치한 실행 파일을 쓴다 (설치형 앱에도 들어간다).
"""
from __future__ import annotations

import io
import json
import logging
import re
import shutil
import subprocess
import threading
import time
import uuid
import wave
from pathlib import Path

from agent.settings import WORKSPACE_DIR
from tools import _image_gen, _slide_draw, _tts
from tools._card_draw import COLORS

log = logging.getLogger("video_job")
ROOT = Path(WORKSPACE_DIR) / "public" / "videos"
KEEP_SETS = 30
FPS, GAP, SLIDE_TAIL = 24, 0.25, 0.6            # 문장 사이 · 장 끝 쉼(초)


def sentences(text: str) -> list[str]:
    """대본을 문장으로 (자막 한 줄 · 음성 한 번 단위). 너무 긴 문장은 쉼표에서 나눈다"""
    parts = [p.strip() for p in re.split(r"(?<=[.!?。…])\s+|\n+", text or "") if p.strip()]
    out = []
    for p in parts:
        while len(p) > 90 and "," in p[30:90]:
            cut = p.index(",", 30) + 1
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        out.append(p)
    return out


def _silence(seconds: float, rate: int = 48000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


def _write_status(d: Path, **kw) -> None:
    path = d / "status.json"
    try:
        cur = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cur = {}
    cur.update(kw, updated=time.time())
    tmp = d / "status.tmp"
    tmp.write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _segment(ff: str, frame: Path, wav: Path, seconds: float, out: Path, fade: bool) -> None:
    vf = "format=yuv420p" + (",fade=t=in:st=0:d=0.3" if fade else "")
    cmd = [ff, "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(frame), "-i", str(wav),
           "-filter_complex", f"[0:v]{vf}[v];[1:a]aresample=48000,apad[a]", "-map", "[v]", "-map", "[a]", "-t", f"{seconds:.3f}",
           "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-r", str(FPS), "-c:a", "aac", "-b:a", "128k",
           "-ac", "1", "-ar", "48000", str(out)]
    subprocess.run(cmd, check=True, timeout=300, capture_output=True)


def _prune() -> None:
    sets = sorted((p for p in ROOT.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True) if ROOT.exists() else []
    for old in sets[KEEP_SETS:]:
        shutil.rmtree(old, ignore_errors=True)


def submit(spec: dict) -> dict:
    """spec: title · slides[{title, points, narration}] · ratio · background · color · voice · footer · bg_prompt"""
    ROOT.mkdir(parents=True, exist_ok=True)
    vid = time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:6]
    d = ROOT / vid
    (d / "slides").mkdir(parents=True)
    for p in (ROOT, d, d / "slides"):
        p.chmod(0o2775)
    (d / "script.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    _write_status(d, id=vid, status="queued", step="차례를 기다리는 중", progress=0.0)
    _spawn(d)
    base = f"/api/files/videos/{vid}"
    return {"id": vid, "status_url": f"{base}/status.json", "src": f"{base}/promo.mp4", "base": base}


# ── 실행기: 서버와 따로 도는 프로세스 ──
# 개발 서버는 코드가 바뀌면 백엔드를 다시 띄운다(--reload). 영상을 서버 안 스레드에서 만들면 그때마다 끊겨서
# 작업마다 `python -m tools._video_job <폴더>` 를 따로 띄운다. TTS · ffmpeg 를 나눠 쓰지 않게 잠금 파일로 한 번에 하나씩.
# 실행기는 15초마다 beat 파일을 건드린다 → 60초 넘게 조용하면 죽은 것으로 보고 서버가 켜질 때 다시 띄운다(resume).
BEAT = 15
LOCK = ROOT / ".running"


def _spawn(d: Path) -> None:
    import os
    import sys
    kw = {"start_new_session": True} if os.name != "nt" else {"creationflags": 0x00000008 | 0x00000200 | 0x08000000}
    with open(d / "run.log", "ab") as out:
        subprocess.Popen([sys.executable, "-m", "tools._video_job", str(d)], cwd=str(Path(__file__).resolve().parents[1]),
                         stdin=subprocess.DEVNULL, stdout=out, stderr=out, **kw)


def _alive(d: Path) -> bool:
    try:
        return time.time() - (d / "beat").stat().st_mtime < BEAT * 4
    except OSError:
        return False


def _acquire(d: Path) -> None:
    import os
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(d).encode("utf-8"))
            os.close(fd)
            return
        except FileExistsError:
            try:
                owner = Path(LOCK.read_text(encoding="utf-8").strip())
            except OSError:
                owner = None
            if owner is None or owner == d or not _alive(owner):
                LOCK.unlink(missing_ok=True)            # 주인이 죽은 잠금
                continue
            time.sleep(3)


def _run(d: Path) -> None:
    spec = json.loads((d / "script.json").read_text(encoding="utf-8"))
    stop = threading.Event()

    def beat() -> None:
        while not stop.is_set():
            (d / "beat").touch()
            stop.wait(BEAT)
    threading.Thread(target=beat, daemon=True).start()
    try:
        _acquire(d)
        _build(d, spec)
    except Exception as e:  # noqa: BLE001
        log.exception("d5 video failed")
        _write_status(d, status="failed", step="실패", error=f"{type(e).__name__}: {e}"[:300])
    finally:
        stop.set()
        try:
            if LOCK.read_text(encoding="utf-8").strip() == str(d):
                LOCK.unlink(missing_ok=True)
        except OSError:
            pass
        _prune()


def resume() -> int:
    """서버 · 앱이 켜질 때: 실행기가 죽은 작업(대기 · 진행 중, beat 가 끊김)을 다시 띄운다.
    6시간이 지났거나 다섯 번째면 실패로 닫는다. 실행기가 살아 있으면(서버만 다시 뜬 경우) 그대로 둔다."""
    if not ROOT.exists():
        return 0
    n = 0
    for d in sorted(p for p in ROOT.iterdir() if p.is_dir()):
        try:
            st = json.loads((d / "status.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if st.get("status") not in ("queued", "running") or _alive(d) or not (d / "script.json").exists():
            continue
        tries = int(st.get("resumed") or 0)
        if time.time() - float(st.get("updated") or 0) > 6 * 3600 or tries >= 5:
            _write_status(d, status="failed", step="실패", error="만들다가 멈췄어요. 「다시 만들기」를 눌러 주세요.")
            continue
        _write_status(d, status="queued", step="다시 이어서 만드는 중", progress=0.0, resumed=tries + 1)
        _spawn(d)
        n += 1
    if n:
        log.info("멈췄던 발표 영상 작업 %d개를 다시 띄움", n)
    return n


def _build(d: Path, spec: dict) -> None:
    t0 = time.time()
    size, color = _slide_draw.SIZES.get(spec.get("ratio"), _slide_draw.SIZES["16:9"]), COLORS.get(spec.get("color"), COLORS["청록"])
    slides, voice, footer = spec["slides"], spec.get("voice") or "여성", spec.get("footer") or ""
    n = len(slides)
    image = None
    if spec.get("background") == "AI 배경" and _image_gen.configured():
        _write_status(d, status="running", step="배경 그림을 그리는 중", progress=0.03)
        w, h = size
        prompt = spec.get("bg_prompt") or f"{spec.get('title', '')}, Jeju island, cinematic soft light, no text"
        for wait in (300, 240):                         # 백그라운드라 넉넉히: 이미지 모델이 쉬고 있었으면 다시 올라오는 데 몇 분 걸린다
            image = _image_gen.generate(prompt, size="1280x720" if w > h else "720x1280", timeout=wait)
            if image is not None:
                break
            _write_status(d, step="배경 그림을 다시 시도하는 중", progress=0.05)
    kinds = ["cover" if i == 0 else "close" if i == n - 1 and n > 2 else "body" for i in range(n)]
    bases, urls = [], []
    for i, (s, kind) in enumerate(zip(slides, kinds)):
        page = f"{i + 1:02d}" if kind == "body" else ""
        foot = f"{footer} · {i + 1} / {n}".strip(" ·") if kind == "body" else footer
        img = _slide_draw.slide(_slide_draw.background(size, color, image, kind), kind, s["title"], s.get("points") or [], page, foot, color)
        img.save(d / "slides" / f"s{i + 1:02d}.png")
        bases.append(img)
        urls.append(f"/api/files/videos/{d.name}/slides/s{i + 1:02d}.png")
    _write_status(d, status="running", step="슬라이드를 그렸습니다", progress=0.08, slides=urls, poster=urls[0])

    work = d / "work"
    shutil.rmtree(work, ignore_errors=True)            # 끊겼다가 다시 만들 때 남은 조각
    work.mkdir(parents=True)
    ff, lines = _ffmpeg(), [sentences(s["narration"]) or [""] for s in slides]
    total = sum(len(x) for x in lines)
    # 1) 목소리는 한 번에 모두 뽑는다: 같은 기준 목소리 · 같은 시드로 이어서 만들어야 영상 안에서 소리가 한결같다
    audios, spoken = [], 0
    for i, group in enumerate(lines):
        for line in group:
            spoken += 1
            _write_status(d, step=f"{i + 1}번째 장 읽는 중 ({spoken}/{total} 문장)", progress=round(0.08 + 0.55 * spoken / total, 3))
            audio = _tts.speak(line, voice) if line else None
            audios.append(audio if audio is not None else _silence(max(1.5, len(line) * 0.16)))
    # 2) 문장마다 자막을 얹은 장면을 만들고 이어 붙인다
    segs, k, clock = [], 0, 0.0
    for i, group in enumerate(lines):
        for j, line in enumerate(group):
            _write_status(d, step=f"영상 조립 중 ({k + 1}/{total})", progress=round(0.63 + 0.32 * (k + 1) / total, 3))
            dur = _tts.duration(audios[k]) + (SLIDE_TAIL if j == len(group) - 1 else GAP)
            (work / f"a{k:03d}.wav").write_bytes(audios[k])
            _slide_draw.caption(bases[i], line).save(work / f"f{k:03d}.png")
            _segment(ff, work / f"f{k:03d}.png", work / f"a{k:03d}.wav", dur, work / f"seg{k:03d}.mp4", fade=j == 0)
            segs.append(work / f"seg{k:03d}.mp4")
            clock += dur
            k += 1
    _write_status(d, step="영상을 이어 붙이는 중", progress=0.96)
    (work / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in segs), encoding="utf-8")
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"), "-c", "copy",
                    "-movflags", "+faststart", str(d / "promo.mp4")], check=True, timeout=300, capture_output=True)
    shutil.rmtree(work, ignore_errors=True)
    for p in d.rglob("*"):
        if p.is_file():
            p.chmod(0o664)
    _write_status(d, status="done", step="완성", progress=1.0, duration=round(clock, 1), seconds_taken=round(time.time() - t0),
                  mp4=f"/api/files/videos/{d.name}/promo.mp4",
                  size_mb=round((d / "promo.mp4").stat().st_size / 1e6, 1), background="AI" if image is not None else "단색")


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    _run(Path(sys.argv[1]))
