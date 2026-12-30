"""툴 자동 등록. 이 폴더에 파일을 추가하면 서버가 자동으로 찾아 LLM 에게 쥐어 줍니다.

- '_' 로 시작하는 파일(_base.py, _template.py, _guard.py ...)은 툴이 아니라 공용 코드입니다.
- 툴 파일 하나가 깨져도 서버 전체가 죽지 않도록, 불러오기 실패는 건너뛰고 로그에 남깁니다.
"""
from __future__ import annotations

import importlib
import logging
import pkgutil

from ._base import _REGISTRY, Tool

log = logging.getLogger("tools")
_loaded: dict[str, Tool] | None = None
LOAD_ERRORS: dict[str, str] = {}


def load() -> dict[str, Tool]:
    global _loaded
    if _loaded is not None:
        return _loaded
    from . import base  # 기본 툴 (웹 검색 · 파일 · bash · 에이전트 소환 ...)
    for pkg in (base, None):
        path, prefix = (pkg.__path__, f"{__name__}.base") if pkg else (__path__, __name__)
        for info in pkgutil.iter_modules(path):
            if info.name.startswith("_") or info.name == "base":
                continue
            try:
                importlib.import_module(f"{prefix}.{info.name}")
            except Exception as e:  # noqa: BLE001
                LOAD_ERRORS[info.name] = f"{type(e).__name__}: {e}"
                log.exception("툴 파일 불러오기 실패: %s", info.name)
    tools: dict[str, Tool] = {}
    for t in _REGISTRY:
        if t.name in tools:
            log.warning("툴 이름 중복: %s (%s) — 나중 것은 무시", t.name, t.module)
            continue
        tools[t.name] = t
    _loaded = dict(sorted(tools.items()))
    return _loaded
