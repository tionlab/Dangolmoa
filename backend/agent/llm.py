"""Gemini 호출부. 모델을 바꾸거나(설정 파일) 다른 공급자로 교체할 때 이 파일만 고치면 된다.

연결 방식 (config.yaml llm.mode · 환경변수 JEJU_LLM_MODE · 앱 설정 화면)
  direct    개발 · 센터 운영: GEMINI_API_KEY 또는 앱 설정 화면에서 넣은 키로 Gemini 를 직접 호출
  endpoint  심사 제출: 키 없이 중계 서버(google-genai 호환)를 호출. 같은 SDK 에 base_url 만 바꾼다
"""
from __future__ import annotations

from typing import AsyncIterator

from google import genai
from google.genai import types

from .settings import Settings

_clients: dict[tuple, genai.Client] = {}
# 2.x 모델(예: gemini-2.5-flash-lite)은 thinking_level 을 모르고 thinking_budget(토큰 수)을 쓴다. 0 이면 생각하지 않는다.
# 3.x 모델도 thinking_budget 을 받으므로(하위 호환) 대체 모델이 3.x 여도 같은 설정이 통한다.
BUDGET = {"minimal": 0, "low": 0, "medium": 1024, "high": 4096}


def thinking(level: str, model: str, include_thoughts: bool | None = None) -> types.ThinkingConfig:
    """모델에 맞는 생각 설정. 화면의 모드(빠르게 · 기본 · 깊게)는 level 로 들어온다"""
    kw: dict = {} if include_thoughts is None else {"include_thoughts": include_thoughts}
    if str(model).startswith("gemini-2."):
        return types.ThinkingConfig(thinking_budget=BUDGET.get(level, 0), **kw)
    if level in BUDGET:
        kw["thinking_level"] = level
    return types.ThinkingConfig(**kw)


def client(settings: Settings) -> genai.Client:
    """설정이 바뀌면(모드 · 주소 · 키) 새 클라이언트를 만든다"""
    if settings.llm_mode == "endpoint":
        if not settings.llm_base_url:
            raise RuntimeError("심사용 엔드포인트 주소가 없습니다. config.yaml 의 llm.base_url 또는 JEJU_LLM_BASE_URL 을 확인하세요.")
        sig = ("endpoint", settings.llm_base_url, settings.llm_key)
        make = lambda: genai.Client(api_key=settings.llm_key or "judge-endpoint",  # noqa: E731 (엔드포인트는 키 없이 받음)
                                    http_options=types.HttpOptions(base_url=settings.llm_base_url))
    else:
        if not settings.api_key:
            raise RuntimeError("Gemini 키가 없습니다. 설정 › AI 연결에서 키를 넣거나 backend/.env 의 GEMINI_API_KEY 를 확인하세요.")
        sig = ("direct", settings.api_key)
        make = lambda: genai.Client(api_key=settings.api_key)  # noqa: E731
    if sig not in _clients:
        _clients.clear()
        _clients[sig] = make()
    return _clients[sig]


RETRY_CODES = {404, 429, 500, 503}                   # 모델 없음 · 한도 초과(무료 키) · 잠시 오류


def generate(settings: Settings, contents, config: types.GenerateContentConfig | None = None, model: str | None = None):
    """한 번에 끝나는 호출(추천 질문 · 브리핑 · 가게 등록 문답 · 영상 대본 · 제휴 제안 …).
    기본 모델이 거절하면(한도 초과 등) 대체 모델(fallback_model)로 한 번 더. 무료 키는 한도가 모델마다 따로라 여유가 생긴다"""
    first = model or settings.model
    try:
        return client(settings).models.generate_content(model=first, contents=contents, config=config)
    except Exception as e:  # noqa: BLE001
        code = getattr(e, "code", None) or getattr(e, "status_code", None)
        fb = settings.fallback_model
        if not fb or fb == first or code not in RETRY_CODES:
            raise
        return client(settings).models.generate_content(model=fb, contents=contents, config=config)


def friendly(e: Exception) -> str:
    """사장님 화면에 보일 오류 문구 (한도 초과 · 연결 문제는 쉬운 말로)"""
    code = getattr(e, "code", None) or getattr(e, "status_code", None)
    msg = str(e)
    if code == 429 or "RESOURCE_EXHAUSTED" in msg or "429" in msg[:40]:
        return "지금 AI 도우미를 찾는 분이 많아 잠시 쉬고 있어요. 1~2분 뒤에 다시 물어봐 주세요."
    if code in (500, 502, 503, 504) or "UNAVAILABLE" in msg:
        return "AI 도우미 연결이 잠시 불안정해요. 조금 뒤에 다시 물어봐 주세요."
    return msg


def ping(settings: Settings) -> str:
    """연결 확인용 아주 짧은 호출 (설정 화면의 「연결 확인」)"""
    resp = client(settings).models.generate_content(
        model=settings.model, contents="'ok' 한 단어만 답하세요.",
        config=types.GenerateContentConfig(thinking_config=thinking("low", settings.model)))
    return (resp.text or "").strip()[:20]


def build_config(settings: Settings, system_prompt: str, declarations: list[dict]) -> types.GenerateContentConfig:
    tools = []
    if declarations:
        tools = [types.Tool(function_declarations=[
            types.FunctionDeclaration(
                name=d["name"],
                description=d["description"],
                parameters_json_schema=d["parameters"],
            )
            for d in declarations
        ])]
    return types.GenerateContentConfig(
        system_instruction=system_prompt,
        tools=tools or None,
        thinking_config=thinking(settings.thinking_level, settings.model, settings.include_thoughts),
        # 툴 실행은 우리 코드(loop.py)가 직접 하므로 SDK 자동 실행은 끈다.
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )


async def stream_parts(settings: Settings, model: str, contents: list[types.Content],
                       config: types.GenerateContentConfig) -> AsyncIterator[types.Part]:
    """모델 응답을 Part 단위로 흘려보낸다 (사고 / 텍스트 / 툴 호출 / 서명)."""
    stream = await client(settings).aio.models.generate_content_stream(
        model=model, contents=contents, config=config,
    )
    async for chunk in stream:
        if not chunk.candidates:
            continue
        content = chunk.candidates[0].content
        if not content or not content.parts:
            continue
        for part in content.parts:
            yield part
