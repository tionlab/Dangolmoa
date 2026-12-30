"""지금 대화 · MCP 호출이 다루는 가게 키. 채팅(/api/chat) 과 MCP(/mcp) 가 정하고, 가게 자료 툴(tools/base/store.py)이 읽는다."""
from contextvars import ContextVar

current: ContextVar[str] = ContextVar("store_id", default="")
changed: ContextVar[list | None] = ContextVar("store_changed", default=None)   # 이번 대화에서 바뀐 자료 이름 (화면 새로고침용)


def mark(key: str) -> None:
    lst = changed.get()
    if lst is not None and key not in lst:
        lst.append(key)
