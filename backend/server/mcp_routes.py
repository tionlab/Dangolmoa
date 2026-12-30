"""MCP 서버 (Streamable HTTP, JSON 응답) — 바깥 AI 클라이언트가 가게 자료와 분석 툴을 쓰게 연다.

  주소: POST /mcp   (가게: 머리글 X-Store-Id 또는 ?store_id=, 또는 툴 인자 store_id)
  여는 툴: 가게 자료 툴(store_*: 내 가게 · 캘린더 · 판매 품목 · 뉴스룸 · 그 밖의 페이지 자료 읽기 · 추가 · 수정 · 삭제) + 모든 도메인 툴(분석).
  닫는 툴: bash · run_python · 파일 쓰기 · 에이전트 소환처럼 서버에서 명령을 돌리는 기본 툴.
  가게 키(32자리)를 아는 쪽만 그 가게 자료를 다룬다 — 화면의 /api/store/{id} 와 같은 규칙.
"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from server import store_ctx, store_db

router = APIRouter()
VERSION = "2025-06-18"
STORE_TOOLS = {"store_read", "store_profile_update", "store_calendar", "store_products", "store_newsroom", "store_data", "store_records"}


def _tools():
    from tools import load
    return [t for t in load().values() if t.name in STORE_TOOLS or t.group == "도메인 툴"]


def _schema(t) -> dict:
    props = dict(t.params)
    props["store_id"] = {"type": "string", "description": "가게 키 (머리글 X-Store-Id 로 줬으면 생략)"}
    return {"type": "object", "properties": props, "required": list(t.required)}


def _ok(rid, result) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _fail(rid, code: int, msg: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": msg}}


async def _handle(msg: dict, store_id: str) -> dict | None:
    rid, method, params = msg.get("id"), msg.get("method", ""), msg.get("params") or {}
    if rid is None:                                      # 알림(notifications/*)은 답하지 않는다
        return None
    if method == "initialize":
        return _ok(rid, {"protocolVersion": params.get("protocolVersion") or VERSION, "capabilities": {"tools": {"listChanged": False}, "resources": {}, "prompts": {}},
                         "serverInfo": {"name": "jeju-store-agent", "version": "1.0"},
                         "instructions": "제주 소상공인 가게 자료(내 가게 · 캘린더 · 판매 품목 · 뉴스룸)를 읽고 고치는 store_* 툴과 상권 · 매출 분석 툴. "
                                         "가게 키는 X-Store-Id 머리글이나 store_id 인자로 준다."})
    if method == "ping":
        return _ok(rid, {})
    if method in ("resources/list", "resources/templates/list"):        # 자료는 툴로만 다룬다 (빈 목록으로 답해 클라이언트 오류를 막는다)
        return _ok(rid, {"resources": [], "resourceTemplates": []} if method.endswith("templates/list") else {"resources": []})
    if method == "prompts/list":
        return _ok(rid, {"prompts": []})
    if method == "tools/list":
        return _ok(rid, {"tools": [{"name": t.name, "title": t.title, "description": t.description, "inputSchema": _schema(t)} for t in _tools()]})
    if method == "tools/call":
        name, args = params.get("name"), dict(params.get("arguments") or {})
        t = next((x for x in _tools() if x.name == name), None)
        if t is None:
            return _fail(rid, -32602, f"없는 툴: {name}")
        sid = str(args.pop("store_id", "") or store_id)
        if name in STORE_TOOLS and not store_db.valid_id(sid):
            return _ok(rid, {"isError": True, "content": [{"type": "text", "text": "가게 키(store_id, 32자리)가 필요합니다."}]})
        store_ctx.current.set(sid if store_db.valid_id(sid) else "")
        try:
            out = await asyncio.wait_for(asyncio.to_thread(t.call, args), timeout=120)
            body = out.for_llm()
            err = isinstance(out.llm, dict) and out.llm.get("ok") is False
        except Exception as e:  # noqa: BLE001
            body, err = {"ok": False, "error": f"{type(e).__name__}: {e}"}, True
        return _ok(rid, {"isError": err, "content": [{"type": "text", "text": json.dumps(body, ensure_ascii=False, default=str)}],
                         "structuredContent": body if isinstance(body, dict) else {"value": body}})
    return _fail(rid, -32601, f"모르는 메서드: {method}")


@router.post("/mcp")
async def mcp(request: Request):
    try:
        msg = await request.json()
    except ValueError:
        return JSONResponse(_fail(None, -32700, "JSON 이 아닙니다."), status_code=400)
    store_id = request.headers.get("x-store-id") or request.query_params.get("store_id") or ""
    if isinstance(msg, list):
        out = [r for r in [await _handle(m, store_id) for m in msg] if r is not None]
        return JSONResponse(out) if out else Response(status_code=202)
    r = await _handle(msg, store_id)
    return JSONResponse(r) if r is not None else Response(status_code=202)


@router.get("/mcp")
async def mcp_get():
    return Response(status_code=405, headers={"Allow": "POST"})          # 서버 → 클라이언트 스트림은 쓰지 않는다
