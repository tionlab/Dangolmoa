"""센터 PC 에 있는 센터 자료(CSV · 엑셀)를 자동으로 찾는다 (사용자가 파일을 옮기거나 이름을 바꿀 필요 없음).

공고 게시판 운영진 안내(2026-11)에 맞춘 것
  - 내려받은 파일 이름은 Results_날짜_시간.csv (예: Results_20261109_111652.csv), 컬럼명은 모두 영어, UTF-8, 값은 따옴표로 감쌈
  - 조건 없이 받으면 모든 컬럼이 들어가고 파티션 컬럼(pt_year · pt_month)은 없다. 한 번에 한 달씩
  - 운영자가 미리 받아 줄 때는 바탕화면 「요청파일」 폴더에 넣어 둔다
이름만으로는 어떤 데이터인지 모르므로 첫 줄(컬럼 이름)을 명세서(data/meta/center_spec.json)와 맞춰 종류를 정한다. 값은 읽지 않는다.

찾는 곳 (이름은 보지 않고 컬럼으로 판별, .csv · .xlsx)
  1. backend/data/center/ · 환경변수 JEJU_CENTER_DIR · 설정에서 고른 폴더 (하위 폴더 전부)
  2. 사용자 폴더의 바탕화면 · 다운로드 · 문서 (하위 폴더 3단계까지), 바탕화면 '요청파일' 폴더
판별: 명세 컬럼이 모두 있으면 그 종류(다른 명세가 더 잘 맞으면 쓰지 않음). 일부만 있으면 「일부 컬럼」으로 알려 주고
쓰지는 않는다(빠진 칸을 0 으로 계산하면 결과가 틀리므로) → 화면이 「모든 칸으로 다시 받아 주세요」라고 안내.
센터 PC 여부: 자동 판별로 「아니요」가 된 경우(by=auto)는 계속 찾고, 나중에 파일이 생기면 바로 쓴다.
사용자가 「센터 PC에서 실행 중이지 않아요」를 누른 경우(by=user)만 찾지 않는다.
찾은 파일은 센터 PC 안에서만 읽는다. 툴이 llm / ui 로 나눠 수치가 LLM 에 가지 않게 한다.
"""
from __future__ import annotations

import csv
import json
import os
import time
from functools import lru_cache
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
CENTER_DIR = DATA_DIR / "center"

# 툴이 읽는 키 → 명세서 번호. 컬럼이 명세서와 같은 자료만 자동 인식한다 (3-04 버스는 정리 단계가 따로 필요해 제외).
SPEC_OF = {
    "card_usage_emd_v02": "1-08", "card_usage_grid500": "1-10", "card_usage_week_v02": "1-12",
    "card_usage_time_v02": "1-14", "store_count": "1-17", "pos_usage_emd": "1-19", "pos_menu_emd": "1-24",
    "pos_menu_sub": "1-29", "online_card_jeju_biz": "1-31", "float_pop_emd_v02": "4-11",
}
DROP = {"pt_year", "pt_month"}
HOME_DIRS = ("Desktop", "바탕화면", "바탕 화면", "OneDrive/Desktop", "OneDrive/바탕 화면", "Downloads", "다운로드", "Documents", "문서")
EXTS = {".csv", ".xlsx"}
DEPTH, MAX_FILES, WALK_TTL = 3, 3000, 20.0          # 하위 폴더 단계 · 한 번에 볼 파일 수 · 찾은 목록을 다시 쓰는 시간(초)
SKIP_DIRS = {"appdata", "node_modules", ".git", "$recycle.bin", "windows", "program files"}
PARTIAL = 0.6                                       # 명세 컬럼의 이 비율 이상이면 「일부 컬럼」으로 알려 줌


def norm(col: str) -> str:
    """'"tb_card.base_year_month"' → 'base_year_month'"""
    return str(col).strip().strip('"').lstrip("﻿").split(".")[-1].strip().lower()


@lru_cache(maxsize=None)
def _spec_cols() -> dict[str, frozenset]:
    spec = json.loads((DATA_DIR / "meta" / "center_spec.json").read_text(encoding="utf-8"))
    return {s["id"]: frozenset(c["en"].lower() for c in s.get("columns", []) if c.get("en")) for s in spec}


def _roots() -> list[tuple[Path, int]]:
    """(폴더, 하위 폴더 깊이) · 깊이 99 = 전부"""
    st = _state()
    roots = [(CENTER_DIR, 99)]
    roots += [(Path(d.strip()).expanduser(), 99) for d in os.environ.get("JEJU_CENTER_DIR", "").split(os.pathsep) if d.strip()]
    roots += [(Path(d), 99) for d in st.get("dirs") or []]
    homes = [Path.home()] + ([Path(os.environ["PUBLIC"])] if os.environ.get("PUBLIC") else [])
    for home in homes:
        for sub in HOME_DIRS:
            roots.append((home / sub / "요청파일", 99))
            roots.append((home / sub, DEPTH))
    return roots


# 센터 PC 여부: 설치형 첫 실행 때 화면이 판별해 저장한다 (server/app_routes.py)
# center.json = {"mode": "on"|"off", "by": "auto"|"user", "dirs": [설정에서 고른 폴더]}
# 환경변수 JEJU_CENTER_MODE(on · off)가 있으면 그것이 우선. 서버(저장 안 함)는 unset → 찾는다.
def _mode_file() -> Path:
    from agent.user_settings import user_data_dir
    return user_data_dir() / "center.json"


def _state() -> dict:
    try:
        d = json.loads(_mode_file().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def mode() -> str:
    env = os.environ.get("JEJU_CENTER_MODE", "").strip().lower()
    return env if env in ("on", "off") else (_state().get("mode") or "unset")


def locked_off() -> bool:
    """사용자가 직접 「센터 PC 아님」을 고른 경우만 True (자동 판별의 「아니요」는 계속 찾는다)"""
    env = os.environ.get("JEJU_CENTER_MODE", "").strip().lower()
    st = _state()
    return env == "off" or (st.get("mode") == "off" and st.get("by") == "user")


def save_mode(value: str, by: str = "auto") -> None:
    f = _mode_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    st = _state()
    st.update(mode=value, by=by if by in ("auto", "user") else "auto")
    f.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    _walk_cache.clear()


def add_dir(path: str) -> bool:
    """설정 › 「센터 자료 폴더 고르기」: 그 폴더(하위 폴더 전부)도 찾는다"""
    d = Path(path).expanduser()
    if not d.is_dir():
        return False
    f = _mode_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    st = _state()
    st["dirs"] = list(dict.fromkeys([*(st.get("dirs") or []), str(d)]))[-5:]
    f.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    _walk_cache.clear()
    return True


def scan() -> dict[str, str | None]:
    """판별용: 찾은 센터 자료 → 명세서 종류 (모든 컬럼이 있는 것만). 값은 읽지 않는다"""
    out = {}
    for p in _csvs(force=True):
        key = next((k for k in SPEC_OF if p.name.startswith(k)), None)
        out[str(p)] = SPEC_OF.get(key) if key else _kind(str(p), p.stat().st_mtime_ns)
    return {p: k for p, k in out.items() if k}


def partials() -> list[dict]:
    """명세 컬럼의 일부만 있는 파일 (화면이 「모든 칸으로 다시 받아 주세요」라고 알려 줌)"""
    out = []
    for p in _csvs(force=True):
        sid, state, missing = _classify(str(p), p.stat().st_mtime_ns)
        if state == "partial":
            out.append({"file": p.name, "kind": sid, "missing": missing})
    return out


_walk_cache: dict[str, tuple[float, list[Path]]] = {}


def _walk(folder: Path, depth: int, out: list[Path]) -> None:
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return
    for e in entries:
        if len(out) >= MAX_FILES:
            return
        try:
            if e.is_file() and e.suffix.lower() in EXTS and not e.name.startswith("~$"):
                out.append(e)
            elif e.is_dir() and depth > 0 and e.name.lower() not in SKIP_DIRS and not e.name.startswith("."):
                _walk(e, depth - 1, out)
        except OSError:
            continue


def _csvs(force: bool = False) -> list[Path]:
    if not force and locked_off():
        return []
    hit = _walk_cache.get("all")
    if hit and not force and time.time() - hit[0] < WALK_TTL:
        return hit[1]
    found: list[Path] = []
    for folder, depth in _roots():
        if folder.is_dir():
            _walk(folder, depth, found)
    out, seen = [], set()
    for p in found:
        try:
            k = (p.name, p.stat().st_size)                 # 같은 파일을 두 폴더에 복사해 둔 경우 한 번만
        except OSError:
            continue
        if k not in seen:
            seen.add(k)
            out.append(p)
    _walk_cache["all"] = (time.time(), out)
    return out


def signature() -> tuple:
    """찾은 파일 목록 · 수정 시각. 바뀌면 데이터 캐시를 비운다 (앱을 켠 채로 새로 내려받아도 반영)."""
    return tuple((str(p), p.stat().st_mtime_ns) for p in _csvs())


def _header(p: Path) -> list[str]:
    if p.suffix.lower() == ".xlsx":                       # 엑셀로 다시 저장한 경우: 첫 줄만 읽는다
        try:
            from openpyxl import load_workbook
            wb = load_workbook(p, read_only=True, data_only=True)
            row = next(wb.worksheets[0].iter_rows(max_row=1, values_only=True), ())
            wb.close()
            return [norm(c) for c in row if c is not None]
        except Exception:  # noqa: BLE001
            return []
    for enc in ("utf-8-sig", "cp949"):
        try:
            with open(p, encoding=enc, newline="") as f:
                return [norm(c) for c in next(csv.reader(f), [])]
        except (UnicodeDecodeError, OSError):
            continue
    return []


@lru_cache(maxsize=4096)
def _classify(path: str, mtime: int) -> tuple[str | None, str, int]:  # noqa: ARG001 (mtime: 파일이 바뀌면 다시 본다)
    """(명세 번호, 'full' | 'partial' | '', 빠진 컬럼 수).
    full: 그 명세 컬럼이 모두 있고, 명세 전체(71종) 중에서 가장 잘 맞는 것이 우리가 쓰는 종류일 때만
    (예: 1-16 파일은 1-12 · 1-14 컬럼을 모두 포함하지만 1-16 이 더 잘 맞으므로 쓰지 않는다).
    partial: 시간 열이 있고 명세 컬럼의 60% 이상, 1등 명세가 2등보다 확실히(0.1 이상) 잘 맞을 때"""
    cols = set(_header(Path(path))) - DROP
    if not cols:
        return None, "", 0
    specs = _spec_cols()
    known = set(SPEC_OF.values())
    full = [(len(w), sid) for sid, w in specs.items() if w and w <= cols]
    if full:
        best = max(full)[1]
        return (best, "full", 0) if best in known else (None, "", 0)
    if not cols & {"base_year_month", "base_date"}:
        return None, "", 0
    scores = sorted(((len(w & cols) / len(w), sid) for sid, w in specs.items() if w), reverse=True)
    if scores and scores[0][0] >= PARTIAL and scores[0][1] in known and (len(scores) == 1 or scores[0][0] - scores[1][0] >= 0.1):
        return scores[0][1], "partial", len(specs[scores[0][1]] - cols)
    return None, "", 0


def _kind(path: str, mtime: int) -> str | None:
    sid, state, _ = _classify(path, mtime)
    return sid if state == "full" else None


def files(key: str) -> list[Path]:
    """이 키에 해당하는 센터 CSV. 이름 규칙(키로 시작) 또는 컬럼이 명세서와 맞는 파일."""
    want = SPEC_OF.get(key)
    out = []
    for p in _csvs():
        if p.name.startswith(key) or (want and _kind(str(p), p.stat().st_mtime_ns) == want):
            out.append(p)
    return out


def months(paths: list[Path]) -> list[str]:
    """파일들에 들어 있는 달(yyyymm) — 날짜 열(base_year_month · base_date)만 읽는다. 수치 열은 읽지 않는다."""
    found: set[str] = set()
    for p in paths:
        cols = _header(p)
        col = next((c for c in ("base_year_month", "base_date") if c in cols), None)
        if not col:
            continue
        if p.suffix.lower() == ".xlsx":
            try:
                raw = pd.read_excel(p, dtype=str)
                raw.columns = [norm(c) for c in raw.columns]
                found |= set(raw[col].dropna().str.replace("-", "").str[:6])
            except Exception:  # noqa: BLE001
                pass
            continue
        for enc in ("utf-8-sig", "cp949"):
            try:
                raw = pd.read_csv(p, usecols=lambda c: norm(c) == col, dtype=str, encoding=enc).iloc[:, 0]
                found |= set(raw.dropna().str.replace("-", "").str[:6])
                break
            except (UnicodeDecodeError, ValueError, IndexError):
                continue
    return sorted(m for m in found if m.isdigit() and len(m) == 6)


def present() -> bool:
    """센터 CSV 가 하나라도 있는지 (있으면 tools/_base 가 모든 도메인 툴 결과에 A3 자동 보호를 건다)"""
    return any(files(k) for k in SPEC_OF)


def read(paths: list[Path]) -> pd.DataFrame:
    frames = []
    for p in paths:
        if p.suffix.lower() == ".xlsx":
            df = pd.read_excel(p, dtype=str)
        else:
            try:
                df = pd.read_csv(p, dtype=str, na_values=["NA"], encoding="utf-8-sig")
            except UnicodeDecodeError:   # 엑셀로 열었다 저장하면 CP949 가 된다
                df = pd.read_csv(p, dtype=str, na_values=["NA"], encoding="cp949", encoding_errors="replace")
        df.columns = [norm(c) for c in df.columns]
        frames.append(df.drop(columns=[c for c in df.columns if c in DROP]))
    return pd.concat(frames, ignore_index=True)
