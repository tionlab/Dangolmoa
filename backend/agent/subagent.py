"""하위 에이전트 (spawn_agent 툴이 사용). 메인 루프와 같은 툴을 쓰되 소환·질문·계획 툴은 뺀다."""
from __future__ import annotations

from google.genai import types

import tools as tool_registry

from . import llm
from .settings import load_settings, system_prompt

EXCLUDED = {"spawn_agent", "ask_user", "todo"}
SUB_RULES = ("\n\n# 하위 에이전트 규칙\n- 너는 메인 에이전트가 맡긴 작업 하나만 수행하는 하위 에이전트다.\n"
             "- 사용자에게 되묻지 말고, 끝나면 결과를 간결한 보고서(핵심 · 근거 · 한계)로 돌려준다.\n")


def run_subagent(task: str, max_rounds: int = 6) -> dict:
    s = load_settings()
    registry = {k: v for k, v in tool_registry.load().items() if k not in EXCLUDED}
    config = llm.build_config(s, system_prompt() + SUB_RULES, [t.declaration() for t in registry.values()])
    config.thinking_config = llm.thinking("low", s.model, include_thoughts=False)
    contents = [types.Content(role="user", parts=[types.Part(text=task)])]
    used: list[str] = []
    for rnd in range(max_rounds + 1):
        resp = llm.generate(s, contents, config)
        cand = resp.candidates[0] if resp.candidates else None
        if cand is None or cand.content is None:
            return {"report": "(하위 에이전트가 응답하지 않았습니다)", "tools_used": used, "rounds": rnd}
        contents.append(cand.content)
        calls = [p.function_call for p in (cand.content.parts or []) if p.function_call]
        if not calls:
            report = "".join(p.text for p in (cand.content.parts or []) if p.text and not p.thought)
            return {"report": report, "tools_used": used, "rounds": rnd}
        parts = []
        for fc in calls:
            tool = registry.get(fc.name)
            try:
                out = tool.call(dict(fc.args or {})).for_llm() if tool else {"ok": False, "error": "없는 툴"}
            except Exception as e:  # noqa: BLE001
                out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            used.append(fc.name)
            parts.append(types.Part(function_response=types.FunctionResponse(id=fc.id, name=fc.name, response=out)))
        contents.append(types.Content(role="user", parts=parts))
    return {"report": "(왕복 수 한도에 도달해 중단했습니다)", "tools_used": used, "rounds": max_rounds}
