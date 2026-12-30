"""LLM 없이 툴만 바로 실행해 보는 도구 (툴 개발할 때 사용).

    cd ~/jeju-agent/backend
    .venv/bin/python -m tools                                   # 등록된 툴 목록
    .venv/bin/python -m tools c2_industry_ranking '{"bjd": "노형동"}'   # 툴 실행
"""
from __future__ import annotations

import json
import sys

from . import LOAD_ERRORS, load


def main() -> None:
    registry = load()
    if len(sys.argv) < 2:
        print(f"등록된 툴 {len(registry)}개")
        for t in registry.values():
            print(f"  - {t.name:28s} {t.title}   ({t.module})")
        for name, err in LOAD_ERRORS.items():
            print(f"  ! 불러오기 실패: {name} → {err}")
        return
    name = sys.argv[1]
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    if name not in registry:
        sys.exit(f"'{name}' 툴이 없습니다. 목록: {', '.join(registry)}")
    try:
        result = registry[name].call(args)
    except Exception as e:  # noqa: BLE001
        sys.exit(f"툴 실행 오류 → {type(e).__name__}: {e}")
    print("── LLM 에게 전달되는 내용 (for_llm) ──")
    print(json.dumps(result.for_llm(), ensure_ascii=False, indent=2, default=str))
    print("── 화면에 보이는 내용 (ui) ──")
    print(json.dumps(result.ui, ensure_ascii=False, indent=2, default=str)[:4000])


if __name__ == "__main__":
    main()
