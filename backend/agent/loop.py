"""에이전트 루프: 사고 → 툴 호출 → 툴 결과 → 다시 판단 → 답변.

화면(프론트)으로 보내는 이벤트 종류
  start        {conversation_id, model}
  thinking     {text}                       사고 요약 (조각 단위)
  text         {text}                       답변 본문 (조각 단위)
  tool_call    {id, name, title, args, round}
  tool_result  {id, name, ok, llm, ui, evidence, caveats, elapsed_ms, error}
  error        {message}
  done         {rounds}
"""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import AsyncIterator

from google.genai import types

import tools as tool_registry

from . import llm, sessions
from .settings import load_settings, system_prompt


async def run_turn(conv_id: str, user_text: str, fallback_history: list[dict] | None = None,
                   store_context: str = "", override: dict | None = None) -> AsyncIterator[dict]:
    settings = load_settings()
    if override:                                    # 입력창 모델 선택 (생각 깊이 · 모델)
        import dataclasses
        settings = dataclasses.replace(settings, **{k: v for k, v in override.items() if v})
    registry = tool_registry.load()
    session = sessions.get(conv_id, fallback_history)

    base_len = len(session.contents)   # 실패·중단 시 이 턴을 통째로 되돌리기 위한 기준점
    completed = False
    session.contents.append(types.Content(role="user", parts=[types.Part(text=user_text)]))

    config = llm.build_config(settings, system_prompt() + (store_context or ""), [t.declaration() for t in registry.values()])
    model = settings.model
    yield {"type": "start", "conversation_id": conv_id, "model": model}

    rounds = 0
    try:
        while True:
            parts: list[types.Part] = []
            calls: list[types.FunctionCall] = []
            try:
                async for part in _stream_with_fallback(settings, model, session, config):
                    if isinstance(part, str):          # 폴백 모델로 전환됨
                        model = part
                        yield {"type": "start", "conversation_id": conv_id, "model": model}
                        continue
                    parts.append(part)
                    if part.function_call:
                        fc = part.function_call
                        if not fc.id:
                            fc.id = f"call_{uuid.uuid4().hex[:12]}"
                        calls.append(fc)
                        tool = registry.get(fc.name)
                        yield {"type": "tool_call", "id": fc.id, "name": fc.name,
                               "title": tool.title if tool else fc.name,
                               "args": dict(fc.args or {}), "round": rounds + 1}
                    elif part.text:
                        yield {"type": "thinking" if part.thought else "text", "text": part.text}
            except Exception as e:  # noqa: BLE001
                yield {"type": "error", "message": f"모델 호출 실패: {e}"}
                return

            session.contents.append(types.Content(role="model", parts=parts))
            if not calls:
                break
            rounds += 1
            if rounds > settings.max_tool_rounds:
                yield {"type": "error", "message": f"툴 호출이 {settings.max_tool_rounds}회를 넘어 중단했습니다."}
                return

            # 같은 턴에 나온 툴 호출은 동시에 실행
            results = await asyncio.gather(*[_run_tool(registry, fc, settings.tool_timeout_sec) for fc in calls])
            responses = []
            for fc, res in zip(calls, results):
                yield {"type": "tool_result", "id": fc.id, "name": fc.name, **res["event"]}
                responses.append(types.Part(function_response=types.FunctionResponse(
                    id=fc.id, name=fc.name, response=res["for_llm"])))
            session.contents.append(types.Content(role="user", parts=responses))

        completed = True
        yield {"type": "done", "rounds": rounds}
    finally:
        if not completed:
            # 오류·중단으로 끝난 턴은 히스토리에서 제거 (툴 호출만 있고 결과가 없는 깨진 히스토리 방지)
            del session.contents[base_len:]


async def _stream_with_fallback(settings, model, session, config):
    """기본 모델이 첫 응답 전에 실패하면 fallback_model 로 한 번 더 시도."""
    got_any = False
    try:
        async for part in llm.stream_parts(settings, model, session.contents, config):
            got_any = True
            yield part
        return
    except Exception:
        if got_any or not settings.fallback_model or settings.fallback_model == model:
            raise
    yield settings.fallback_model
    async for part in llm.stream_parts(settings, settings.fallback_model, session.contents, config):
        yield part


async def _run_tool(registry, fc: types.FunctionCall, timeout: int) -> dict:
    tool = registry.get(fc.name)
    started = time.perf_counter()
    if tool is None:
        err = f"'{fc.name}' 라는 툴이 없습니다."
        return {"event": {"ok": False, "error": err, "elapsed_ms": 0},
                "for_llm": {"ok": False, "error": err}}
    try:
        result = await asyncio.wait_for(asyncio.to_thread(tool.call, dict(fc.args or {})), timeout=timeout)
        elapsed = int((time.perf_counter() - started) * 1000)
        return {"event": {"ok": True, "elapsed_ms": elapsed, **result.for_ui()},
                "for_llm": result.for_llm()}
    except asyncio.TimeoutError:
        err = f"툴 실행이 {timeout}초를 넘었습니다."
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
    elapsed = int((time.perf_counter() - started) * 1000)
    return {"event": {"ok": False, "error": err, "elapsed_ms": elapsed},
            "for_llm": {"ok": False, "error": err}}
