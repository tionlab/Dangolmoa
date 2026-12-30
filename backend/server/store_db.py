"""가게 정보 저장소 · store_profile 테이블 한 곳.

backend/.env 의 JEJU_DB_ENGINE 으로 저장소를 고른다.
  mariadb (기본)  JEJU_DB_HOST · JEJU_DB_PORT · JEJU_DB_USER · JEJU_DB_PASSWORD · JEJU_DB_NAME 으로 접속.
                  접속에 실패하면 SQLite 로 넘어간다.
  sqlite          JEJU_SQLITE_PATH (backend 기준 상대 경로, 기본 작업 폴더의 jeju_agent.sqlite3). Electron 설치형 앱용.
둘 다 안 되면 backend/workspace/store_profiles.json 에 임시로 저장하고 화면에 "DB 미연결"로 표시한다.
예전 임시 파일에 남은 가게 정보는 DB 에 처음 연결될 때 한 번 옮기고 파일 이름을 .migrated 로 바꾼다.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import threading
from pathlib import Path

from agent.settings import BACKEND_DIR, WORKSPACE_DIR

log = logging.getLogger("store_db")
SCHEMA = (BACKEND_DIR / "db" / "schema.sql").read_text(encoding="utf-8")
SCHEMA_SQLITE = (BACKEND_DIR / "db" / "schema_sqlite.sql").read_text(encoding="utf-8")
FALLBACK = Path(WORKSPACE_DIR) / "store_profiles.json"
_lock = threading.Lock()
_ready: set[str] = set()
_last_error = ""

# 컬럼 → 종류 (schema.sql · schema_sqlite.sql 과 같아야 한다)
COLUMNS: dict[str, str] = {
    "name": "text", "biz": "text", "bjd": "text", "concept": "text", "address": "text", "open_year": "int",
    "open_days": "json", "hours": "text", "seats": "int", "staff": "int", "service": "json", "rent": "int",
    "monthly_sales": "int", "monthly_cnt": "int", "time_shares": "json", "weekend_share": "num", "tourist_share": "num",
    "peak_months": "json", "signature": "text", "menus": "text", "price": "int", "customers": "json", "channels": "json",
    "strengths": "text", "worries": "text", "goal": "text", "onboarded": "bool",
    "extra": "json",                       # 위 칸에 없는 항목(업종별 추가 입력 · 사업자등록번호 등)을 JSON 객체로
}
ADD_COLUMNS = {"mariadb": "ALTER TABLE store_profile ADD COLUMN IF NOT EXISTS extra LONGTEXT NULL COMMENT '추가 항목 JSON'",
               "sqlite": "ALTER TABLE store_profile ADD COLUMN extra TEXT"}
LIMITS = {"name": 100, "biz": 60, "bjd": 40, "concept": 255, "address": 255, "hours": 60, "signature": 120}


def valid_id(store_id: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{32}", store_id or ""))


def _engine() -> str:
    return (os.environ.get("JEJU_DB_ENGINE") or "mariadb").strip().lower()


def _mariadb_config() -> dict | None:
    host, user, name = os.environ.get("JEJU_DB_HOST"), os.environ.get("JEJU_DB_USER"), os.environ.get("JEJU_DB_NAME")
    if not (host and user and name):
        return None
    return {"host": host, "port": int(os.environ.get("JEJU_DB_PORT", "3306")), "user": user,
            "password": os.environ.get("JEJU_DB_PASSWORD", ""), "database": name, "charset": "utf8mb4", "autocommit": True}


def _sqlite_path() -> Path:
    """기본은 작업 폴더(JEJU_WORKSPACE) 안 — 설치형 앱에서는 쓰기 가능한 userData 폴더가 된다."""
    env = os.environ.get("JEJU_SQLITE_PATH")
    if not env:
        return Path(WORKSPACE_DIR) / "jeju_agent.sqlite3"
    p = Path(env)
    return p if p.is_absolute() else BACKEND_DIR / p


def _open_mariadb():
    global _last_error
    cfg = _mariadb_config()
    if cfg is None:
        _last_error = "MariaDB 접속 정보(JEJU_DB_*)가 없습니다."
        return None
    try:
        import pymysql
        conn = pymysql.connect(connect_timeout=5, cursorclass=pymysql.cursors.DictCursor, **cfg)
        if "mariadb" not in _ready:
            with conn.cursor() as cur:
                cur.execute(SCHEMA)
                cur.execute(ADD_COLUMNS["mariadb"])
            _ready.add("mariadb")
            _migrate_file(conn, "mariadb")
        return conn
    except Exception as e:  # noqa: BLE001
        _last_error = f"MariaDB {type(e).__name__}: {e}"
        log.warning("MariaDB 연결 실패 → SQLite 로 저장: %s", _last_error)
        return None


def _open_sqlite():
    global _last_error
    try:
        path = _sqlite_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, timeout=5)
        conn.row_factory = sqlite3.Row
        if "sqlite" not in _ready:
            conn.executescript(SCHEMA_SQLITE)
            if "extra" not in [r[1] for r in conn.execute("PRAGMA table_info(store_profile)")]:
                conn.execute(ADD_COLUMNS["sqlite"])
                conn.commit()
            _ready.add("sqlite")
            _migrate_file(conn, "sqlite")
        return conn
    except Exception as e:  # noqa: BLE001
        _last_error = f"SQLite {type(e).__name__}: {e}"
        log.warning("SQLite 열기 실패 → 임시 파일 저장: %s", _last_error)
        return None


def _connect():
    """(연결, 종류). 고른 엔진이 안 되면 다음 엔진으로: mariadb → sqlite → (None, 'file')"""
    order = ["sqlite"] if _engine() == "sqlite" else ["mariadb", "sqlite"]
    for kind in order:
        conn = _open_mariadb() if kind == "mariadb" else _open_sqlite()
        if conn is not None:
            return conn, kind
    return None, "file"


def _upsert(conn, kind: str, store_id: str, values: dict) -> None:
    cols = list(values)
    if kind == "mariadb":
        sql = (f"INSERT INTO store_profile (store_id, {', '.join(cols)}) VALUES (%s, {', '.join(['%s'] * len(cols))}) "
               f"ON DUPLICATE KEY UPDATE {', '.join(f'{c} = VALUES({c})' for c in cols)}")
        with conn.cursor() as cur:
            cur.execute(sql, [store_id, *[values[c] for c in cols]])
    else:
        sql = (f"INSERT INTO store_profile (store_id, {', '.join(cols)}) VALUES (?, {', '.join(['?'] * len(cols))}) "
               f"ON CONFLICT(store_id) DO UPDATE SET {', '.join(f'{c} = excluded.{c}' for c in cols)}, "
               "updated_at = datetime('now', 'localtime')")
        conn.execute(sql, [store_id, *[values[c] for c in cols]])
        conn.commit()


def _migrate_file(conn, kind: str) -> None:
    """예전 임시 파일(store_profiles.json)에 있던 가게 정보를 DB 로 한 번 옮긴다."""
    data = _file_all()
    if not data:
        return
    n = 0
    for sid, prof in data.items():
        if valid_id(sid) and isinstance(prof, dict):
            _upsert(conn, kind, sid, {k: _to_db(t, k, prof.get(k)) for k, t in COLUMNS.items()})
            n += 1
    try:
        FALLBACK.rename(FALLBACK.with_suffix(".json.migrated"))
    except OSError:
        pass
    log.info("임시 파일의 가게 정보 %d건을 %s 로 옮김", n, kind)


def _to_db(kind: str, key: str, value):
    if value in (None, "", [], {}):
        return 0 if kind == "bool" else None
    if kind == "bool":
        return 1 if value else 0
    if kind in ("int", "num"):
        try:
            x = float(str(value).replace(",", ""))
        except (TypeError, ValueError):
            return None
        return int(round(x)) if kind == "int" else round(x, 2)
    if kind == "json":
        return json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else None
    text = str(value).strip()
    return text[:LIMITS[key]] if key in LIMITS else text[:4000]


def _from_db(kind: str, value):
    if kind == "bool":
        return bool(value)
    if value is None:
        return [] if kind == "json" else ""
    if kind == "json":
        try:
            return json.loads(value) if isinstance(value, (str, bytes)) else value
        except (TypeError, ValueError):
            return []
    if kind == "num":
        x = float(value)
        return int(x) if x == int(x) else x
    return value


def _file_all() -> dict:
    try:
        return json.loads(FALLBACK.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get(store_id: str) -> tuple[dict | None, str]:
    """(가게 정보 또는 None, 저장소 종류 'mariadb' | 'sqlite' | 'file')"""
    conn, kind = _connect()
    if conn is None:
        return _file_all().get(store_id), "file"
    try:
        if kind == "mariadb":
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM store_profile WHERE store_id = %s", (store_id,))
                row = cur.fetchone()
        else:
            r = conn.execute("SELECT * FROM store_profile WHERE store_id = ?", (store_id,)).fetchone()
            row = dict(r) if r else None
    finally:
        conn.close()
    if not row:
        return None, kind
    profile = {k: _from_db(t, row.get(k)) for k, t in COLUMNS.items()}
    extra = profile.pop("extra", None)
    if isinstance(extra, dict):
        profile.update({k: v for k, v in extra.items() if k not in COLUMNS})
    if not profile.get("time_shares"):
        profile["time_shares"] = {}
    return profile, kind


def recent_ids(days: int = 14, limit: int = 50) -> list[str]:
    """업종이 정해진 가게 중 최근 days 일 안에 정보가 바뀐 곳 (새벽 브리핑 미리 만들기용, 최근 순)"""
    conn, kind = _connect()
    if conn is None:
        return [k for k, v in _file_all().items() if (v or {}).get("biz")][:limit]
    try:
        if kind == "mariadb":
            with conn.cursor() as cur:
                cur.execute("SELECT store_id FROM store_profile WHERE biz <> '' AND updated_at >= NOW() - INTERVAL %s DAY "
                            "ORDER BY updated_at DESC LIMIT %s", (days, limit))
                rows = cur.fetchall()
            return [r["store_id"] if isinstance(r, dict) else r[0] for r in rows]
        rows = conn.execute("SELECT store_id FROM store_profile WHERE COALESCE(biz, '') <> '' AND updated_at >= datetime('now', 'localtime', ?) "
                            "ORDER BY updated_at DESC LIMIT ?", (f"-{int(days)} days", limit)).fetchall()
        return [r[0] for r in rows]
    finally:
        conn.close()


def save(store_id: str, profile: dict) -> str:
    """가게 정보 한 줄을 통째로 저장(없으면 만들고 있으면 덮어쓴다). 저장소 종류를 돌려준다."""
    profile = dict(profile or {})
    profile["extra"] = {k: v for k, v in profile.items() if k not in COLUMNS and re.fullmatch(r"[a-z][a-z0-9_]{0,39}", k)
                        and len(json.dumps(v, ensure_ascii=False, default=str)) <= 4000}
    values = {k: _to_db(t, k, profile.get(k)) for k, t in COLUMNS.items()}
    conn, kind = _connect()
    if conn is None:
        with _lock:
            data = _file_all()
            data[store_id] = {**{k: profile.get(k) for k in COLUMNS if k != "extra"}, **profile["extra"]}
            FALLBACK.parent.mkdir(parents=True, exist_ok=True)
            FALLBACK.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        return "file"
    try:
        _upsert(conn, kind, store_id, values)
    finally:
        conn.close()
    return kind


def status() -> dict:
    conn, kind = _connect()
    if conn is not None:
        conn.close()
        return {"storage": kind, "detail": "" if kind == _engine() else _last_error}
    return {"storage": "file", "detail": _last_error}


def brief(profile: dict | None) -> str:
    """채팅에서 에이전트가 가게 정보를 다시 묻지 않도록 시스템 프롬프트에 붙이는 글."""
    if not profile:
        return ""
    labels = {"name": "가게 이름", "biz": "업종", "industry": "업종 분류", "bjd": "법정동", "concept": "콘셉트", "open_year": "개업 연도", "open_days": "영업 요일",
              "hours": "영업 시간", "seats": "좌석 수", "staff": "일하는 사람 수", "service": "판매 방식", "rent": "월 임차료(만원)",
              "monthly_sales": "월평균 매출(만원)", "monthly_cnt": "월 결제 건수", "time_shares": "시간대별 매출 비중(%)",
              "weekend_share": "주말 매출 비중(%)", "tourist_share": "관광객 매출 비중(%)", "peak_months": "잘되는 달",
              "signature": "대표 메뉴", "menus": "주요 메뉴", "price": "주력 상품 가격(원)", "customers": "주 고객층",
              "channels": "홍보 채널", "strengths": "강점", "worries": "요즘 고민", "goal": "목표"}
    lines = []
    for key, label in labels.items():
        v = profile.get(key)
        if v in (None, "", [], {}):
            continue
        if isinstance(v, list):
            v = " · ".join(map(str, v))
        elif isinstance(v, dict):
            v = ", ".join(f"{k} {x}" for k, x in v.items() if str(x).strip() not in ("", "0"))
            if not v:
                continue
        lines.append(f"- {label}: {v}")
    extra = {k: v for k, v in profile.items() if k not in COLUMNS and k not in labels and k not in ("brn", "onboarded") and v not in (None, "", [], {})}
    if extra:                                                   # 업종별 추가 항목 (객실 수 · 1회 정원 등)
        lines.append("- 업종별 추가 정보: " + ", ".join(f"{k}={' · '.join(map(str, v)) if isinstance(v, list) else v}" for k, v in extra.items()))
    if not lines:
        return ""
    return ("\n\n# 이 사장님의 가게 정보 (화면의 '내 가게'에 저장된 값)\n" + "\n".join(lines) +
            "\n- 위 값은 다시 묻지 말고 툴 입력(biz · bjd · monthly_sales · monthly_cnt · time_shares · weekend_share · tourist_share · "
            "strengths · menus · price)에 그대로 넣는다. 없는 값만 ask_user 로 묻는다.\n")
