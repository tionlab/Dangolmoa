"""spawn_agent — 하위 에이전트 소환."""
from __future__ import annotations

from tools._base import ToolResult, markdown, tool


@tool(
    name="spawn_agent",
    title="에이전트 소환",
    description=(
        "하위 에이전트에게 독립된 작업 하나를 맡기고 결과 보고서만 받는다. 하위 에이전트도 같은 툴(소환·질문 제외)을 쓴다. "
        "여러 지역·업종을 각각 조사하거나 긴 웹 조사처럼 따로 떼어 맡길 수 있는 일에 사용. 여러 개를 동시에 호출하면 병렬로 진행된다."
    ),
    params={
        "task": {"type": "string", "description": "맡길 작업 설명 (무엇을 조사·분석해서 어떤 형태로 보고할지)"},
        "max_rounds": {"type": "integer", "description": "하위 에이전트의 최대 툴 호출 왕복 수 (기본 6)"},
    },
    required=["task"],
)
def spawn_agent(task: str, max_rounds: int = 6) -> ToolResult:
    from agent.subagent import run_subagent

    res = run_subagent(task, max(1, min(int(max_rounds or 6), 10)))
    used = ", ".join(res["tools_used"]) or "없음"
    return ToolResult(
        llm={"report": res["report"], "tools_used": res["tools_used"], "rounds": res["rounds"]},
        ui=markdown(f"**하위 에이전트 보고** · 사용한 툴: {used}\n\n{res['report']}"),
    )
