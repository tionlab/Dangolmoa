"""속도가 필요한 순수 계산만 Rust 실행 파일(jeju-core)에 맡기는 래퍼. 같은 결과를 내는 Python 구현이 항상 함께 있다.

Rust 실행 파일을 찾는 순서: 환경변수 JEJU_CORE_BIN(설치형 앱이 넘겨줌) → <저장소>/rust/jeju-core/target/release/jeju-core(개발).
못 찾거나, 실행이 실패하거나, 2초 안에 답이 없으면 경고 로그만 남기고 Python 구현으로 대신한다 (한 번 실패하면 60초 쉼).
상주 모드(`jeju-core serve`)를 한 번 띄워 두고 줄 단위 JSON 으로 여러 요청을 처리한다.
두 구현은 같은 순서로 더하고 같은 분위수 식(numpy linear)을 써서 숫자가 비트까지 같다 (scripts 의 비교 시험으로 확인).

공개 함수
- baseline(dates, daytype, visit, window) -> list[float | None]   날마다 앞뒤 window 일 같은 요일 유형 평균 (d2 기준선)
- similar_days(hist, queries, min_similar, up, down) -> list[dict]  닮은 날 분위수 · 개수 (d2 예측 · 백테스트)
각 함수는 `force=` 로 "rust" / "python" 을 고를 수 있다 (시험용).
"""
from __future__ import annotations

import json
import logging
import math
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger("tools.fast")

TIMEOUT = 2.0
RETRY_AFTER = 60.0
_EXE = "jeju-core.exe" if sys.platform == "win32" else "jeju-core"
_lock = threading.Lock()
_proc: subprocess.Popen | None = None
_lines: queue.Queue | None = None
_dead_until = 0.0
_path_cache: tuple[bool, str | None] = (False, None)


def binary_path() -> str | None:
    global _path_cache
    if not _path_cache[0]:
        cands = [os.environ.get("JEJU_CORE_BIN", ""), str(Path(__file__).resolve().parents[2] / "rust" / "jeju-core" / "target" / "release" / _EXE)]
        _path_cache = (True, next((c for c in cands if c and Path(c).is_file()), None))
    return _path_cache[1]


def _reader(proc: subprocess.Popen, q: queue.Queue) -> None:
    for line in proc.stdout:  # type: ignore[union-attr]
        q.put(line)
    q.put(None)  # 프로세스가 끝났다


def _stop() -> None:
    global _proc, _lines
    if _proc is not None:
        try:
            _proc.kill()
        except OSError:
            pass
    _proc, _lines = None, None


def _start() -> bool:
    global _proc, _lines
    exe = binary_path()
    if not exe:
        return False
    kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}  # 창 띄우지 않음
    _proc = subprocess.Popen([exe, "serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, encoding="utf-8", bufsize=1, **kw)
    _lines = queue.Queue()
    threading.Thread(target=_reader, args=(_proc, _lines), daemon=True).start()
    return True


def _call_rust(cmd: str, req: dict):
    """Rust 결과(dict). 안 되면 None (경고 로그)"""
    global _dead_until
    if time.monotonic() < _dead_until:
        return None
    with _lock:
        try:
            if _proc is None or _proc.poll() is not None:
                _stop()
                if not _start():
                    _dead_until = time.monotonic() + RETRY_AFTER      # 실행 파일이 없으면 조용히 Python 으로 (정상 상황)
                    return None
            _proc.stdin.write(json.dumps({"cmd": cmd, **req}, ensure_ascii=False, allow_nan=False) + "\n")  # type: ignore[union-attr]
            _proc.stdin.flush()  # type: ignore[union-attr]
            line = _lines.get(timeout=TIMEOUT)  # type: ignore[union-attr]
            if line is None:
                raise RuntimeError("jeju-core 가 끝났습니다")
            reply = json.loads(line)
            if not reply.get("ok"):
                raise RuntimeError(reply.get("error", "알 수 없는 오류"))
            return reply["result"]
        except Exception as e:  # noqa: BLE001 (queue.Empty · 파이프 오류 · 형식 오류 모두 Python 으로 대신)
            log.warning("jeju-core %s 실패, Python 구현으로 대신합니다: %s", cmd, repr(e)[:200])
            _stop()
            _dead_until = time.monotonic() + RETRY_AFTER
            return None


def _nan_none(x):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else x


# ── baseline ──────────────────────────────────────────────────────────────

def _baseline_py(dates, daytype, visit, window):
    n, out = len(dates), []
    for i in range(n):
        rows, cnt, total = 0, 0, 0.0
        for j in range(n):
            if j == i or daytype[j] != daytype[i] or abs(dates[j] - dates[i]) > window:
                continue
            rows += 1
            x = visit[j]
            if x is not None and not math.isnan(x):
                total += x
                cnt += 1
        out.append(total / cnt if rows >= 2 and cnt else None)
    return out


def baseline(dates, daytype, visit, window: int = 28, force: str | None = None) -> list:
    """dates: 1970-01-01 부터 지난 날 수(int) · daytype: 요일 유형 번호 · visit: 방문 인구(없으면 None/NaN). 기준선이 없는 날은 None"""
    dates, daytype = [int(d) for d in dates], [int(d) for d in daytype]
    visit = [_nan_none(None if v is None else float(v)) for v in visit]
    if force != "python":
        res = _call_rust("baseline", {"dates": dates, "daytype": daytype, "visit": visit, "window": int(window)})
        if res is not None:
            return res["baseline"]
        if force == "rust":
            raise RuntimeError("jeju-core 를 쓸 수 없습니다")
    return _baseline_py(dates, daytype, visit, int(window))


# ── similar-days ──────────────────────────────────────────────────────────

def _lerp(a, b, t):
    d = b - a
    return b - d * (1.0 - t) if t >= 0.5 else a + d * t


def _quantile(s, q):
    idx = (len(s) - 1) * q
    lo = math.floor(idx)
    return _lerp(s[lo], s[min(lo + 1, len(s) - 1)], idx - lo)


def _similar_py(hist, queries, min_similar, up, down):
    n, out = len(hist["date"]), []
    for q in queries:
        conds = ["weekday"] + (["holiday"] if q["holiday"] else []) + (["rainy"] if q["rain"] else [])
        relaxed = []
        while True:
            sim = [i for i in range(n) if (q.get("before") is None or hist["date"][i] < q["before"])
                   and all(hist["key7"][i] == q["key7"] if c == "weekday" else hist["holiday"][i] if c == "holiday" else hist["rainy"][i]
                           for c in conds)]
            if len(sim) >= min_similar or len(conds) == 1:
                break
            relaxed.append("공휴일" if conds.pop() == "holiday" else "비")
        ratios = sorted(hist["ratio"][i] for i in sim)
        low, mid, high = ((_quantile(ratios, p) for p in (0.25, 0.5, 0.75)) if ratios else (1.0, 1.0, 1.0))
        out.append({"index": mid, "low": low, "high": high, "n": len(sim),
                    "n_more": sum(x > up for x in ratios), "n_less": sum(x < down for x in ratios),
                    "relaxed": relaxed, "used": conds, "similar_dates": sorted((hist["date"][i] for i in sim), reverse=True)[:7]})
    return out


def similar_days(hist: dict, queries: list, min_similar: int = 5, up: float = 1.05, down: float = 0.95,
                 force: str | None = None) -> list:
    """hist: {date(일 수) · key7 · holiday · rainy · ratio} 같은 길이 목록 · queries: [{key7, holiday, rain, before(일 수, 없으면 None)}].
    결과: 질문마다 {index, low, high, n, n_more, n_less, relaxed, used, similar_dates(일 수, 최근순 7개)}"""
    hist = {"date": [int(x) for x in hist["date"]], "key7": [int(x) for x in hist["key7"]], "holiday": [bool(x) for x in hist["holiday"]],
            "rainy": [bool(x) for x in hist["rainy"]], "ratio": [float(x) for x in hist["ratio"]]}
    queries = [{"key7": int(q["key7"]), "holiday": bool(q["holiday"]), "rain": bool(q["rain"]),
                "before": None if q.get("before") is None else int(q["before"])} for q in queries]
    if force != "python":
        res = _call_rust("similar-days", {"hist": hist, "queries": queries, "min_similar": int(min_similar), "up": float(up), "down": float(down)})
        if res is not None:
            return res["results"]
        if force == "rust":
            raise RuntimeError("jeju-core 를 쓸 수 없습니다")
    return _similar_py(hist, queries, int(min_similar), float(up), float(down))
