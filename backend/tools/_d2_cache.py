"""D2 방문객 예측 미리 계산 · 저장.

서버가 켜지면 30분마다 지원 읍면동 6곳의 '오늘부터 28일' 예측(기상청 예보 포함)을 새로 계산해 파일로 저장한다.
캘린더가 열리면 툴은 계산하지 않고 가장 최근 파일을 돌려준다 → 즉시 표시, 서버를 다시 켜도 파일이 남아 있음.

저장 위치: <workspace>/d2_forecast/<읍면동>/<YYYYmmdd_HHMMSS>.json  (workspace = JEJU_WORKSPACE 또는 backend/workspace)
읍면동마다 최근 KEEP 개만 남기고 가장 오래된 것부터 지운다.
기상청 호출이 실패해 날씨 없는 결과가 나오면, 같은 날짜의 날씨 있는 결과가 STALE_OK 시간 안이면 그것을 유지한다.

서버 연결: server/main.py 에서 start_scheduler() 한 줄. 끄려면 환경변수 JEJU_D2_PREFETCH=0.
단독 실행: cd backend && python -m tools._d2_cache   (한 번 갱신하고 저장 목록 출력)
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from tools._base import ToolResult

log = logging.getLogger("tools.d2_cache")

DAYS = 28                      # 캘린더가 요청하는 기간 (오늘부터 4주)
REFRESH_MIN = 30               # 갱신 주기
FRESH_MIN = 40                 # 이보다 오래된 파일은 툴이 직접 다시 계산 (스케줄러가 멈췄을 때 대비)
KEEP = 5                       # 읍면동마다 남길 파일 수
STALE_OK = timedelta(hours=6)  # 기상청 실패 시 날씨 있는 이전 결과를 유지하는 한도

BACKEND_DIR = Path(__file__).resolve().parents[1]
CACHE_DIR = Path(os.environ.get("JEJU_WORKSPACE", BACKEND_DIR / "workspace")) / "d2_forecast"
_lock = threading.Lock()
_started = False


def _files(emd: str) -> list[Path]:
    d = CACHE_DIR / emd
    return sorted(d.glob("*.json")) if d.exists() else []


def latest(emd: str) -> dict | None:
    for p in reversed(_files(emd)):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue                                   # 깨진 파일은 건너뜀
    return None


def _age(snap: dict) -> timedelta:
    return datetime.now() - datetime.fromisoformat(snap["created"])


def fresh(snap: dict) -> bool:
    """오늘 날짜로 만든 것이고 FRESH_MIN 분 안이면 그대로 쓴다"""
    return snap.get("start") == date.today().isoformat() and _age(snap) <= timedelta(minutes=FRESH_MIN)


def to_result(snap: dict, days: int = DAYS, base_customers: int | None = None) -> ToolResult:
    """저장된 28일 결과 → 앞쪽 days 일만 잘라 ToolResult 로 (원본은 건드리지 않음). 평소 손님 수가 있으면 예상 범위를 채움"""
    r = json.loads(json.dumps(snap["result"], ensure_ascii=False, default=str))
    if days < DAYS:
        r = _slice(r, days)
    if base_customers:
        _expected(r, int(base_customers))
    return ToolResult(llm=r["llm"], ui=r["ui"], evidence=r["evidence"], caveats=r["caveats"], dummy=r["dummy"])


def _slice(r: dict, n: int) -> dict:
    llm, ui = r["llm"], r["ui"]
    llm["일별"] = llm["일별"][:n]
    quiet = [x["날짜"] for x in llm["일별"] if x["수준"] in ("매우 한산", "한산")]
    busy = [x["날짜"] for x in llm["일별"] if x["수준"] in ("붐빔", "매우 붐빔")]
    llm["한산한 날"], llm["붐비는 날"] = quiet or "없음", busy or "없음"
    ui["days"] = ui["days"][:n]
    for b in ui.get("blocks", []):
        if b.get("kind") == "bars":
            b["items"] = b["items"][:n]
        elif b.get("kind") == "table":
            b["rows"] = b["rows"][:n]
    ui["summary"] = f"붐비는 날 {len(busy)}일 · 한산한 날 {len(quiet)}일"
    all_fc = all((d.get("weather") or {}).get("source") not in (None, "과거") for d in ui["days"])
    weak = any(d.get("weak") for d in ui["days"])
    r["caveats"] = [c for c in r["caveats"]
                    if not (all_fc and c.startswith("기상청 예보는 약 10일")) and not (not weak and c.startswith("닮은 날이"))]
    return r


def _expected(r: dict, base: int) -> None:
    table = next((b for b in r["ui"].get("blocks", []) if b.get("kind") == "table"), None)
    col = table["columns"].index("예상 손님") if table and "예상 손님" in table["columns"] else None
    for i, d in enumerate(r["ui"]["days"]):
        d["expected"] = f"{round(base * d['low'])}~{round(base * d['high'])}명"
        if col is not None and i < len(table["rows"]):
            table["rows"][i][col] = d["expected"]


def as_snapshot(emd: str, result: ToolResult) -> dict:
    return {"created": datetime.now().isoformat(timespec="seconds"), "emd": emd, "start": date.today().isoformat(),
            "days": DAYS, "result": {"llm": result.llm, "ui": result.ui, "evidence": result.evidence,
                                     "caveats": result.caveats, "dummy": result.dummy}}


def save(emd: str, result: ToolResult) -> Path | None:
    """결과를 파일로 저장하고 오래된 것을 지운다. 날씨가 빠진 결과는 이전 결과가 더 낫다면 저장하지 않음."""
    ui = result.ui if isinstance(result.ui, dict) else {}
    if not ui.get("days"):
        return None                                    # 지원하지 않는 지역 등 오류 결과는 저장 안 함
    prev = latest(emd)
    if (prev and not ui.get("meta", {}).get("forecast") and prev["result"]["ui"]["meta"].get("forecast")
            and prev.get("start") == date.today().isoformat() and _age(prev) <= STALE_OK):
        log.warning("D2 %s: 기상청 예보 실패 → 이전 결과(%s) 유지", emd, prev["created"])
        return None
    now = datetime.now()
    snap = as_snapshot(emd, result)
    d = CACHE_DIR / emd
    with _lock:
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{now:%Y%m%d_%H%M%S_%f}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(snap, ensure_ascii=False, default=str), encoding="utf-8")
        os.replace(tmp, path)                          # 쓰는 도중에 읽어도 깨진 파일이 보이지 않게
        for old in _files(emd)[:-KEEP]:
            old.unlink(missing_ok=True)
    return path


def refresh(emd: str) -> Path | None:
    from tools import d2_visitor_forecast as d2       # 순환 import 방지
    return save(emd, d2.compute_fresh(emd))


def refresh_all(only_stale: bool = False) -> None:
    """only_stale=True 면 REFRESH_MIN 분 안에 만든 파일이 있는 지역은 건너뜀 (서버를 자주 다시 켤 때 기상청 호출 절약)"""
    from tools import _visitor_data as vd
    started = time.perf_counter()
    for emd in vd.emd_meta()["emd"]:
        snap = latest(emd) if only_stale else None
        if snap and snap.get("start") == date.today().isoformat() and _age(snap) < timedelta(minutes=REFRESH_MIN):
            continue
        try:
            refresh(emd)
        except Exception:  # noqa: BLE001 — 한 지역이 실패해도 나머지는 계속
            log.exception("D2 %s 예보 갱신 실패", emd)
    log.info("D2 방문객 예보 갱신 완료 (%.1f초)", time.perf_counter() - started)


def _loop() -> None:
    refresh_all(only_stale=True)                       # 시작 직후: 오래된 지역만
    while True:
        time.sleep(REFRESH_MIN * 60)
        refresh_all()


def start_scheduler() -> None:
    """서버 시작 때 한 번 부른다. 백그라운드 스레드에서 바로 한 번, 그 뒤 30분마다 갱신."""
    global _started
    if _started or os.environ.get("JEJU_D2_PREFETCH", "1") == "0":
        return
    _started = True
    threading.Thread(target=_loop, name="d2-forecast-prefetch", daemon=True).start()
    log.info("D2 방문객 예보 미리 계산 시작 (%d분마다, 지역별 최근 %d개 보관: %s)", REFRESH_MIN, KEEP, CACHE_DIR)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(BACKEND_DIR / ".env")
    logging.basicConfig(level=logging.INFO)
    refresh_all()
    for d in sorted(CACHE_DIR.glob("*")):
        print(d.name, [p.name for p in _files(d.name)])
