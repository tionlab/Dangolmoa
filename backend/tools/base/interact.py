"""todo · ask_user — 작업 계획 표시와 사용자에게 질문하기."""
from __future__ import annotations

from tools._base import ToolResult, tool


@tool(
    name="todo",
    title="작업 계획",
    description=(
        "여러 단계가 필요한 요청에서 할 일 목록을 만들고 진행 상태를 화면에 보여 준다. "
        "목록 전체를 매번 다시 보낸다. 상태: pending(대기) · in_progress(진행 중) · done(완료)."
    ),
    params={
        "items": {
            "type": "array",
            "description": "할 일 목록 전체",
            "items": {
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "할 일"},
                    "status": {"type": "string", "enum": ["pending", "in_progress", "done"]},
                },
                "required": ["content", "status"],
            },
        }
    },
    required=["items"],
)
def todo(items: list) -> ToolResult:
    items = [{"content": str(i.get("content", "")), "status": i.get("status", "pending")} for i in (items or [])]
    done = sum(i["status"] == "done" for i in items)
    return ToolResult(llm={"ok": True, "total": len(items), "done": done},
                      ui={"kind": "todos", "items": items})


@tool(
    name="ask_user",
    title="질문하기",
    description=(
        "답을 하려면 사장님의 정보(업종·지역·기간·가게 특성 등)가 꼭 필요할 때 선택지와 함께 질문한다. "
        "이 툴을 쓴 뒤에는 짧게 질문만 하고 답변을 끝내 사장님의 선택을 기다린다."
    ),
    params={
        "question": {"type": "string", "description": "질문"},
        "options": {"type": "array", "items": {"type": "string"}, "description": "선택지 2~5개"},
    },
    required=["question", "options"],
)
def ask_user(question: str, options: list) -> ToolResult:
    opts = [str(o) for o in (options or [])][:6]
    return ToolResult(llm={"shown": True, "instruction": "질문을 화면에 띄웠다. 이번 답변은 짧게 마치고 선택을 기다려라."},
                      ui={"kind": "choices", "question": question, "options": opts})
