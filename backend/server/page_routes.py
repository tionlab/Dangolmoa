"""업무 페이지 · 생성 파일 API (server/main.py 가 붙인다).

  GET · PUT /api/store/{id}/data/{key}   업무 페이지 자료 읽기 · 저장 (store_data 테이블)
  GET       /api/files/{path}            툴이 만든 파일 내려받기 (workspace/public 아래만: 카드뉴스 PNG · 리포트 HTML · 발표 영상 MP4)
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from agent.settings import WORKSPACE_DIR
from server import page_db, store_db

log = logging.getLogger("pages")
router = APIRouter()
PUBLIC_DIR = Path(WORKSPACE_DIR) / "public"      # 화면에서 열 수 있는 유일한 작업 폴더 (DB 파일 등은 밖에 있다)
MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".html": "text/html; charset=utf-8", ".pdf": "application/pdf", ".zip": "application/zip",
         ".mp4": "video/mp4", ".json": "application/json"}


class DataSaveRequest(BaseModel):
    value: list | dict | None = None


class AvatarRequest(BaseModel):
    image: str                     # data:image/png;base64,… (화면에서 256px 로 줄여 보낸다)


@router.post("/api/store/{store_id}/avatar")
def save_avatar(store_id: str, req: AvatarRequest):
    """설정의 프로필 사진: 가게 키별 PNG 한 장 (workspace/public/avatars). 주소에 시각을 붙여 바뀌면 바로 새로 보이게."""
    import base64
    import time
    if not store_db.valid_id(store_id):
        return JSONResponse({"ok": False, "error": "가게 키가 올바르지 않습니다."}, status_code=400)
    head, _, data = (req.image or "").partition(",")
    if not head.startswith("data:image/") or len(data) > 1_500_000:
        return JSONResponse({"ok": False, "error": "사진은 1MB 이하 그림 파일만 올릴 수 있어요."}, status_code=400)
    try:
        raw = base64.b64decode(data, validate=True)
    except ValueError:
        return JSONResponse({"ok": False, "error": "사진을 읽지 못했어요."}, status_code=400)
    ext = ".jpg" if "jpeg" in head else ".png"
    folder = PUBLIC_DIR / "avatars"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(f"{store_id}.*"):
        old.unlink(missing_ok=True)
    (folder / f"{store_id}{ext}").write_bytes(raw)
    return {"ok": True, "url": f"/api/files/avatars/{store_id}{ext}?v={int(time.time())}"}


def _bad(store_id: str, key: str):
    if not store_db.valid_id(store_id):
        return JSONResponse({"ok": False, "error": "가게 키가 올바르지 않습니다."}, status_code=400)
    if not page_db.valid_key(key):
        return JSONResponse({"ok": False, "error": "자료 이름이 올바르지 않습니다."}, status_code=400)
    return None


@router.get("/api/store/{store_id}/data/{key}")
async def data_get(store_id: str, key: str):
    """아직 없으면 value 는 null."""
    bad = _bad(store_id, key)
    if bad:
        return bad
    try:
        value, storage = await asyncio.to_thread(page_db.get, store_id, key)
    except Exception as e:  # noqa: BLE001
        log.exception("page data get failed")
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)
    return {"ok": True, "value": value, "storage": storage}


@router.put("/api/store/{store_id}/data/{key}")
async def data_put(store_id: str, key: str, req: DataSaveRequest):
    bad = _bad(store_id, key)
    if bad:
        return bad
    try:
        storage = await asyncio.to_thread(page_db.save, store_id, key, req.value)
    except ValueError as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=413)
    except Exception as e:  # noqa: BLE001
        log.exception("page data save failed")
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)
    return {"ok": True, "storage": storage}


@router.get("/api/files/{path:path}")
def public_file(path: str):
    target = (PUBLIC_DIR / path).resolve()
    if PUBLIC_DIR.resolve() not in target.parents or not target.is_file() or target.suffix.lower() not in MEDIA:
        return JSONResponse({"ok": False, "error": "파일이 없습니다."}, status_code=404)
    headers = {"Cache-Control": "no-store"} if target.name == "status.json" else None     # D5 영상 진행률은 매번 새로 읽게
    return FileResponse(target, media_type=MEDIA[target.suffix.lower()], headers=headers)
