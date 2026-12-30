"""대화별 모델 히스토리 보관 (개발 단계: 메모리 보관 · 서버 재시작 시 초기화).

Gemini 는 툴 호출 턴에 '사고 서명(thought signature)'을 다시 돌려받아야 하므로
화면용 텍스트가 아니라 모델이 준 Content 그대로 보관한다.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from google.genai import types

MAX_SESSIONS = 300
TTL_SEC = 60 * 60 * 6


@dataclass
class Session:
    contents: list[types.Content] = field(default_factory=list)
    touched: float = field(default_factory=time.time)


_store: dict[str, Session] = {}


def get(conv_id: str, fallback_history: list[dict] | None = None) -> Session:
    _evict()
    s = _store.get(conv_id)
    if s is None:
        s = Session()
        # 서버가 재시작돼 히스토리가 사라졌으면, 화면에 남은 대화(텍스트)로 복원
        for turn in (fallback_history or [])[-20:]:
            text = (turn.get("text") or "").strip()
            if not text:
                continue
            role = "user" if turn.get("role") == "user" else "model"
            s.contents.append(types.Content(role=role, parts=[types.Part(text=text)]))
        _store[conv_id] = s
    s.touched = time.time()
    return s


def drop(conv_id: str) -> None:
    _store.pop(conv_id, None)


def _evict() -> None:
    now = time.time()
    for k in [k for k, v in _store.items() if now - v.touched > TTL_SEC]:
        _store.pop(k, None)
    if len(_store) > MAX_SESSIONS:
        for k, _ in sorted(_store.items(), key=lambda kv: kv[1].touched)[: len(_store) - MAX_SESSIONS]:
            _store.pop(k, None)
