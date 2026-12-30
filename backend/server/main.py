"""API 서버 (FastAPI). 툴 개발자는 수정할 일이 거의 없습니다.

  GET  /api/health          서버·모델 상태
  GET  /api/tools           등록된 툴 목록 (화면 사이드바에 표시)
  GET  /api/options         작업 화면 입력 선택지 (법정동 · 업종)
  POST /api/tools/{name}/run   도메인 툴 직접 실행 (작업 화면용 · LLM 을 거치지 않음)
  GET · PUT /api/store/{id} 가게 정보 읽기 · 저장 (MariaDB store_profile 테이블)
  GET · PUT /api/store/{id}/data/{key}   업무 페이지 자료 (캘린더 · 뉴스룸 …) — server/page_routes.py
  GET  /api/files/{path}    툴이 만든 파일 (카드뉴스 · 리포트) — server/page_routes.py
  POST /api/profile/assist  가게 정보 AI 편집 (요청 → 변경안)
  GET · PUT /api/settings/llm   LLM 연결 방식 · 본인 키 (바꾸기는 같은 PC 에서만) — server/settings_routes.py
  POST /api/chat            대화 1턴 → SSE 스트림 (thinking / text / tool_call / tool_result / done)
  DELETE /api/conversations/{id}   대화 히스토리 삭제
  /                         채팅 화면 (frontend/out 정적 파일)

실행(개발):  cd backend && .venv/bin/uvicorn server.main:app --host 0.0.0.0 --port 23453 --reload
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import tools as tool_registry
from agent import sessions
from agent.llm import friendly as _llm_friendly
from agent.loop import run_turn
from agent.settings import KST, PROJECT_DIR, load_settings
from server import app_routes, connection_routes, biz_routes, bot_guard, news_routes, home_routes, map_routes, mcp_routes, page_routes, settings_routes, store_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("server")

app = FastAPI(title="Jeju Store Agent (dev)")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.include_router(page_routes.router)   # 업무 페이지 자료 · 생성 파일
app.include_router(map_routes.router)    # 지도 페이지 (카카오)
app.include_router(settings_routes.router)   # 설정: LLM 연결 방식 · 본인 Gemini 키
app.include_router(news_routes.router)   # 뉴스룸 블로그 썸네일
app.include_router(biz_routes.router)   # 사업자등록번호 조회 (가게 등록 자동 채우기)
app.include_router(home_routes.router)   # 홈 대시보드 · 오늘의 브리핑
app.include_router(mcp_routes.router)   # MCP: 가게 자료 · 분석 툴을 바깥 AI 클라이언트에
app.include_router(app_routes.router)   # 앱 버전 · 센터 PC 판별
app.include_router(connection_routes.router)   # 팀 서버 연결 확인 · 열쇠 입력
app.middleware("http")(bot_guard.middleware)   # 봇 강제 차단 (LLM 에이전트 · 서버 내부 요청은 통과)
from server import dev_gate  # noqa: E402
app.middleware("http")(dev_gate.middleware)   # 개발 서버 암호 (DEV_ACCESS_PASSWORD 가 있을 때만 · 설치형 앱은 해당 없음)

# D2 방문객 예보: 30분마다 6개 읍면동을 미리 계산해 workspace/d2_forecast/ 에 저장 (지역별 최근 5개). 끄기: JEJU_D2_PREFETCH=0
from tools import _d2_cache  # noqa: E402


@app.on_event("startup")
async def _background_start() -> None:
    """서버가 뜬 뒤에 시작한다. 설치형 앱 첫 실행은 파일을 처음 읽느라 느린데, 그 위에 예보 계산까지 겹치면 화면이 늦게 열린다.
    (설치형은 30초 뒤, 서버는 바로)"""
    import asyncio

    async def go() -> None:
        if os.environ.get("JEJU_DESKTOP") == "1":
            await asyncio.sleep(30)
        _d2_cache.start_scheduler()
        from tools import _video_job
        await asyncio.to_thread(_video_job.resume)   # 재시작으로 끊긴 발표 영상 작업을 이어서
    asyncio.get_running_loop().create_task(go())

# ── 로그인 없는 개발 서버 보호: IP당 분당 제한 + 하루 전체 상한 ──
_hits: dict[str, deque] = defaultdict(deque)
_daily = {"date": "", "count": 0}


def _limited(ip: str) -> str | None:
    s = load_settings()
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= s.per_ip_per_minute:
        return f"요청이 너무 많습니다. 1분에 {s.per_ip_per_minute}회까지 가능합니다."
    today = datetime.now(KST).strftime("%Y-%m-%d")
    if _daily["date"] != today:
        _daily.update(date=today, count=0)
    if _daily["count"] >= s.daily_total:
        return "오늘 개발 서버 사용량 상한에 도달했습니다."
    q.append(now)
    _daily["count"] += 1
    return None


def _suggest(question: str, answer: str) -> list[str]:
    """답변 뒤 「이어서 물어보기」 추천 3개. 사장님이 다음에 누를 만한 짧은 질문만."""
    import re as _re

    from google.genai import types as gtypes

    from agent import llm as _llm
    s = load_settings()
    clean = _re.sub(r"```[\s\S]*?```|\[\[ui:[^\]]*\]\]", "", answer)[:3000]
    prompt = ("제주 소상공인 사장님과 AI 도우미의 대화다. 사장님이 다음에 이어서 물어볼 만한 질문 3개를 만든다. "
              "사장님 말투(…해 줘, …알려 줘), 한 개에 25자 이내, 쉬운 말, 기술 용어 금지, 답변에서 이미 다룬 것은 빼고 실제로 도움이 될 다음 행동 위주. "
              'JSON 배열만: ["…", "…", "…"]\n\n사장님 질문: ' + question[:500] + "\n\nAI 답변: " + clean)
    resp = _llm.generate(
        s, prompt,
        gtypes.GenerateContentConfig(response_mime_type="application/json", temperature=0.7,
                                            thinking_config=_llm.thinking("low", s.model), http_options=gtypes.HttpOptions(timeout=12_000)))
    out = json.loads(resp.text or "[]")
    return [str(x).strip()[:40] for x in out if str(x).strip()][:3] if isinstance(out, list) else []


class ChatRequest(BaseModel):
    conversation_id: str
    message: str
    store_id: str | None = None           # 있으면 저장된 가게 정보를 에이전트에게 알려 준다 (다시 묻지 않게)
    history: list[dict] | None = None     # 서버 재시작 대비: 화면에 남은 대화 텍스트
    mode: str | None = None               # 입력창의 모델 선택 (MODES 의 id)


# 입력창 모델 선택기 (채팅 앱 입력창처럼). 모델은 기본 · 예비 모델 안에서만, 생각 깊이로 구분한다.
def _modes(s) -> list[dict]:
    return [{"id": "fast", "label": "단골모아 빠르게", "desc": "짧은 질문에 바로 답해요", "model": s.model, "thinking": "low"},
            {"id": "balanced", "label": "단골모아 기본", "desc": "대부분의 질문에 알맞아요", "model": s.model, "thinking": "medium"},
            {"id": "deep", "label": "단골모아 깊게 생각", "desc": "여러 분석을 엮는 큰 고민에 좋아요 (조금 느림)", "model": s.model, "thinking": "high"}]


@app.get("/api/health")
def health():
    s = load_settings()
    return {"ok": True, "model": s.model, "thinking_level": s.thinking_level,
            "modes": [{k: m[k] for k in ("id", "label", "desc")} for m in _modes(s)], "default_mode": "balanced",
            "tools": len(tool_registry.load()), "tool_load_errors": tool_registry.LOAD_ERRORS}


@app.get("/api/tools")
def list_tools():
    return [{"name": t.name, "title": t.title, "description": t.description, "group": t.group,
             "params": t.params, "required": t.required, "module": t.module}
            for t in tool_registry.load().values()]


class ToolRunRequest(BaseModel):
    args: dict | None = None


@app.get("/api/options")
def options():
    """작업 화면의 입력 선택지. 법정동은 데이터에 있는 것만."""
    from tools import _scope
    try:
        bjds = _scope.bjd_list()
    except Exception:  # noqa: BLE001
        bjds = []
    try:
        from tools import _datasets
        dummy = bool(_datasets.card_usage_emd().attrs.get("is_dummy", True))
    except Exception:  # noqa: BLE001
        dummy = True
    center = any((_datasets.DATA_DIR / "center").glob("*.csv")) if not dummy else False
    return {"bjd": bjds, "dummy": dummy, "center": center,
            "biz": ["카페", "베이커리", "한식", "고깃집", "횟집", "일식", "양식", "국수", "분식", "주점", "기념품", "편의점", "슈퍼마켓", "숙박", "렌터카"]}


@app.post("/api/tools/{name}/run")
async def run_tool(name: str, req: ToolRunRequest):
    """작업 화면에서 도메인 툴을 바로 실행한다. 계산만 하고 LLM 은 부르지 않는다. (기본 툴은 대화로만 실행)"""
    tool = tool_registry.load().get(name)
    if tool is None or tool.group != "도메인 툴":
        return JSONResponse({"ok": False, "error": f"'{name}' 도메인 툴이 없습니다."}, status_code=404)
    started = time.perf_counter()
    try:
        result = await asyncio.wait_for(asyncio.to_thread(tool.call, dict(req.args or {})),
                                        timeout=load_settings().tool_timeout_sec)
    except asyncio.TimeoutError:
        return JSONResponse({"ok": False, "error": "툴 실행 시간이 초과됐습니다."}, status_code=504)
    except Exception as e:  # noqa: BLE001
        log.exception("tool run failed: %s", name)
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)
    body = {"ok": True, "name": name, "title": tool.title, "elapsed_ms": int((time.perf_counter() - started) * 1000),
            **result.for_ui()}
    return JSONResponse(json.loads(json.dumps(body, ensure_ascii=False, default=str)))


class StoreSaveRequest(BaseModel):
    profile: dict


@app.get("/api/store/{store_id}")
async def store_get(store_id: str):
    """가게 정보 읽기. 아직 없으면 profile 은 null."""
    if not store_db.valid_id(store_id):
        return JSONResponse({"ok": False, "error": "가게 키가 올바르지 않습니다."}, status_code=400)
    try:
        profile, storage = await asyncio.to_thread(store_db.get, store_id)
    except Exception as e:  # noqa: BLE001
        log.exception("store get failed")
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)
    return {"ok": True, "profile": profile, "storage": storage}


@app.put("/api/store/{store_id}")
async def store_put(store_id: str, req: StoreSaveRequest):
    """가게 정보 저장 (한 줄을 통째로 덮어쓴다)."""
    if not store_db.valid_id(store_id):
        return JSONResponse({"ok": False, "error": "가게 키가 올바르지 않습니다."}, status_code=400)
    try:
        storage = await asyncio.to_thread(store_db.save, store_id, req.profile)
    except Exception as e:  # noqa: BLE001
        log.exception("store save failed")
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)
    return {"ok": True, "storage": storage}


class ProfileAssistRequest(BaseModel):
    profile: dict | None = None
    instruction: str


@app.post("/api/profile/assist")
async def profile_assist(req: ProfileAssistRequest, request: Request):
    """가게 정보 AI 편집: 말로 적은 요청 → 변경안. 적용은 화면에서 사장님이 확인한 뒤에 한다."""
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    msg = _limited(ip)
    if msg:
        return JSONResponse({"ok": False, "error": msg}, status_code=429)
    if not (req.instruction or "").strip():
        return JSONResponse({"ok": False, "error": "요청 내용이 비어 있습니다."}, status_code=400)
    try:
        from agent import profile_assist as pa
        result = await asyncio.wait_for(asyncio.to_thread(pa.propose, req.profile or {}, req.instruction), timeout=60)
    except asyncio.TimeoutError:
        return JSONResponse({"ok": False, "error": "응답 시간이 초과됐습니다."}, status_code=504)
    except Exception as e:  # noqa: BLE001
        log.exception("profile assist failed")
        return JSONResponse({"ok": False, "error": f"AI 편집 실패: {e}"}, status_code=500)
    return {"ok": True, **result}


class OnboardChatRequest(BaseModel):
    profile: dict | None = None
    answer: str = ""
    target: str | None = None
    skipped: list[str] = []
    more: bool = False


@app.post("/api/profile/onboard-chat")
async def profile_onboard_chat(req: OnboardChatRequest, request: Request):
    """가게 등록 문답: 사장님 답 → 채울 값 + 다음 질문. 저장은 화면이 한다."""
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    msg = _limited(ip)
    if msg:
        return JSONResponse({"ok": False, "error": msg}, status_code=429)
    try:
        from agent import onboard_chat as oc
        result = await asyncio.wait_for(asyncio.to_thread(oc.next_step, req.profile or {}, req.answer, req.target, req.skipped, req.more), timeout=60)
    except asyncio.TimeoutError:
        return JSONResponse({"ok": False, "error": "응답 시간이 초과됐습니다."}, status_code=504)
    except Exception as e:  # noqa: BLE001
        log.exception("onboard chat failed")
        return JSONResponse({"ok": False, "error": f"문답 실패: {e}"}, status_code=500)
    return {"ok": True, **result}


@app.post("/api/chat")
async def chat(req: ChatRequest, request: Request):
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    msg = _limited(ip)
    if msg:
        return JSONResponse({"error": msg}, status_code=429)
    text = (req.message or "").strip()
    if not text:
        return JSONResponse({"error": "빈 메시지입니다."}, status_code=400)

    store_context = ""
    if req.store_id and store_db.valid_id(req.store_id):
        try:
            profile, _ = await asyncio.to_thread(store_db.get, req.store_id)
            store_context = store_db.brief(profile)
        except Exception:  # noqa: BLE001
            log.exception("store profile load failed")

    async def events():
        from server import store_ctx
        store_ctx.current.set(req.store_id if req.store_id and store_db.valid_id(req.store_id) else "")
        touched: list = []
        store_ctx.changed.set(touched)
        try:
            mode = next((m for m in _modes(load_settings()) if m["id"] == req.mode), None)
            answer = []
            async for ev in run_turn(req.conversation_id, text[:4000], req.history, store_context=store_context,
                                     override={"model": mode["model"], "thinking_level": mode["thinking"]} if mode else None):
                if ev.get("type") == "text":
                    answer.append(ev.get("text") or "")
                if ev.get("type") == "done" and answer:          # 답이 끝나면 이어서 물어볼 만한 질문 3개 (AI 가 만들고, 실패하면 생략)
                    try:
                        items = await asyncio.wait_for(asyncio.to_thread(_suggest, text, "".join(answer)), timeout=15)
                        if items:
                            yield f"data: {json.dumps({'type': 'suggest', 'items': items}, ensure_ascii=False)}\n\n"
                    except Exception:  # noqa: BLE001
                        pass
                yield f"data: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
                if touched:                      # 에이전트가 가게 자료를 바꿨으면 화면이 다시 읽게 알린다
                    yield f"data: {json.dumps({'type': 'store_changed', 'keys': list(touched)}, ensure_ascii=False)}\n\n"
                    touched.clear()
        except Exception as e:  # noqa: BLE001
            log.exception("chat failed")
            yield f"data: {json.dumps({'type': 'error', 'message': _llm_friendly(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.delete("/api/conversations/{conv_id}")
def delete_conversation(conv_id: str):
    sessions.drop(conv_id)
    return {"ok": True}


# ── 채팅 화면 (Next.js 정적 빌드) ──
WEB_DIR = Path(os.environ.get("JEJU_WEB_DIR") or PROJECT_DIR / "frontend" / "out")   # 설치형 앱: Electron 이 resources/frontend/out 을 넘김
# 배포 서버 (팀 배포 서버에서만): 설치 파일 · 업데이트 묶음 · latest.json. 설치형 앱에는 이 폴더가 없다
RELEASES_DIR = PROJECT_DIR / "releases"
if os.environ.get("JEJU_DESKTOP") != "1":
    RELEASES_DIR.mkdir(exist_ok=True)                  # 첫 배포 전에도 경로가 걸려 있게 (나중에 생긴 폴더는 재시작해야 보임)
    app.mount("/releases", StaticFiles(directory=RELEASES_DIR), name="releases")

if WEB_DIR.exists():
    @app.get("/dev")
    @app.get("/dev/")
    def dev_page():
        """개발 · 시연용 화면 (모든 업종 특화 탭) — 정적 빌드의 dev.html"""
        from fastapi.responses import FileResponse
        return FileResponse(WEB_DIR / "dev.html", media_type="text/html")

    @app.get("/download")
    @app.get("/download/")
    def download_page():
        """앱 내려받기 (최신 설치 파일) — 정적 빌드의 download.html"""
        from fastapi.responses import FileResponse
        return FileResponse(WEB_DIR / "download.html", media_type="text/html")

    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
else:
    @app.get("/", response_class=HTMLResponse)
    def no_frontend():
        return ("<h3>프론트 빌드가 없습니다.</h3><p><code>bash scripts/build_frontend.sh</code> 를 실행하세요. "
                "API 는 <a href='/api/health'>/api/health</a> 에서 확인할 수 있습니다.</p>")
