"""업무 페이지 자료 저장소 · store_data 테이블 (가게 키 + 자료 이름 → JSON 한 덩어리).

캘린더 일정 · 뉴스룸 콘텐츠 · 월별 매출처럼 페이지마다 모양이 다른 자료를 담는다. 가게 정보(store_profile)와 같은 DB 를 쓴다.
연결 순서는 store_db 와 같다: MariaDB → SQLite → (둘 다 안 되면) workspace/store_data.json 임시 파일.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from agent.settings import WORKSPACE_DIR
from server import store_db

FALLBACK = Path(WORKSPACE_DIR) / "store_data.json"
MAX_BYTES = 1_000_000          # 자료 하나의 최대 크기 (JSON 글자 수)
_lock = threading.Lock()
_ready: set[str] = set()

SCHEMA = {
    "mariadb": """CREATE TABLE IF NOT EXISTS store_data (
  store_id    CHAR(32)     NOT NULL COMMENT '가게 키',
  data_key    VARCHAR(40)  NOT NULL COMMENT '자료 이름 (calendar · newsroom · sales_monthly …)',
  payload     LONGTEXT     NOT NULL COMMENT 'JSON',
  updated_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (store_id, data_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='업무 페이지 자료'""",
    "sqlite": """CREATE TABLE IF NOT EXISTS store_data (
  store_id TEXT NOT NULL, data_key TEXT NOT NULL, payload TEXT NOT NULL,
  updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
  PRIMARY KEY (store_id, data_key))""",
}


def valid_key(key: str) -> bool:
    return bool(re.fullmatch(r"[a-z][a-z0-9_]{0,39}", key or ""))


def _connect():
    conn, kind = store_db._connect()   # noqa: SLF001 (같은 연결 규칙을 쓴다)
    if conn is not None and kind not in _ready:
        if kind == "mariadb":
            with conn.cursor() as cur:
                cur.execute(SCHEMA[kind])
        else:
            conn.execute(SCHEMA[kind])
            conn.commit()
        _ready.add(kind)
    return conn, kind


def _file_all() -> dict:
    try:
        return json.loads(FALLBACK.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get(store_id: str, key: str):
    """(자료 또는 None, 저장소 종류)"""
    conn, kind = _connect()
    if conn is None:
        return _file_all().get(f"{store_id}/{key}"), "file"
    try:
        if kind == "mariadb":
            with conn.cursor() as cur:
                cur.execute("SELECT payload FROM store_data WHERE store_id = %s AND data_key = %s", (store_id, key))
                row = cur.fetchone()
        else:
            row = conn.execute("SELECT payload FROM store_data WHERE store_id = ? AND data_key = ?", (store_id, key)).fetchone()
    finally:
        conn.close()
    if not row:
        return None, kind
    return json.loads(row["payload"]), kind


def save(store_id: str, key: str, value) -> str:
    """자료를 통째로 덮어쓴다. 저장소 종류를 돌려준다."""
    payload = json.dumps(value, ensure_ascii=False)
    if len(payload) > MAX_BYTES:
        raise ValueError("자료가 너무 큽니다 (1MB 이하).")
    conn, kind = _connect()
    if conn is None:
        with _lock:
            data = _file_all()
            data[f"{store_id}/{key}"] = value
            FALLBACK.parent.mkdir(parents=True, exist_ok=True)
            FALLBACK.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return "file"
    try:
        if kind == "mariadb":
            with conn.cursor() as cur:
                cur.execute("INSERT INTO store_data (store_id, data_key, payload) VALUES (%s, %s, %s) "
                            "ON DUPLICATE KEY UPDATE payload = VALUES(payload)", (store_id, key, payload))
        else:
            conn.execute("INSERT INTO store_data (store_id, data_key, payload) VALUES (?, ?, ?) ON CONFLICT(store_id, data_key) "
                         "DO UPDATE SET payload = excluded.payload, updated_at = datetime('now', 'localtime')", (store_id, key, payload))
            conn.commit()
    finally:
        conn.close()
    return kind
