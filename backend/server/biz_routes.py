"""사업자등록번호 조회 — 가게 등록(온보딩) · 설정에서 번호만 넣으면 아는 정보를 모두 채운다.

  GET /api/biz/lookup?brn=123-45-67890
순서: ① 번호 검증(검증 숫자) · 번호 구조 풀이(개인 · 법인 · 면세 구분) ② 국세청 사업자 상태조회(공공데이터포털 키가 있으면: 계속 · 휴업 · 폐업, 과세 유형)
③ 등록부에서 가게 정보(이름 · 업종 · 업종 분류 · 주소 · 동네 · 영업 · 메뉴 · 업종별 항목). 지금 등록부는 시연용 가상 등록부(data/dummy/biz_registry_dummy.json)뿐이다.
   공개 API 로는 상호 · 주소를 번호로 찾을 수 없으므로, 등록부에 없는 번호는 검증 결과와 상태만 돌려주고 나머지는 사장님이 넣는다.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Query

router = APIRouter()
REGISTRY = Path(__file__).resolve().parents[1] / "data" / "dummy" / "biz_registry_dummy.json"
W = (1, 3, 7, 1, 3, 7, 1, 3, 5)


def valid(brn: str) -> bool:
    if not re.fullmatch(r"\d{10}", brn):
        return False
    d = [int(c) for c in brn]
    s = sum(a * b for a, b in zip(d[:9], W)) + (d[8] * 5) // 10
    return (10 - s % 10) % 10 == d[9]


def kind_of(brn: str) -> str:
    mid = int(brn[3:5])
    if 1 <= mid <= 79:
        return "개인 과세사업자"
    if 90 <= mid <= 99:
        return "개인 면세사업자"
    return {80: "비영리 개인 · 단체", 81: "영리법인 (본점)", 82: "비영리법인", 83: "국가 · 지방자치단체", 84: "외국법인", 85: "영리법인 (지점)",
            86: "영리법인 (본점)", 87: "영리법인 (본점)", 88: "영리법인 (본점)", 89: "법인 아닌 단체"}.get(mid, "구분 미상")


@lru_cache(maxsize=1)
def _registry() -> dict:
    try:
        return {s["brn"]: s for s in json.loads(REGISTRY.read_text(encoding="utf-8")).get("stores", [])}
    except (OSError, ValueError):
        return {}


def _nts_status(brn: str) -> dict | None:
    key = (os.environ.get("NTS_SERVICE_KEY") or os.environ.get("DATA_GO_KR_SERVICE_KEY") or "").strip()
    try:
        if key:
            url = f"https://api.odcloud.kr/api/nts-businessman/v1/status?serviceKey={urllib.parse.quote(urllib.parse.unquote(key))}"  # 인코딩 · 디코딩 키 모두
            req = urllib.request.Request(url, data=json.dumps({"b_no": [brn]}).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=6) as r:
                got = json.loads(r.read())
        else:                                           # 설치형 앱 · 제출물: 키가 없으니 우리 서버 대리 호출(/ext/nts)
            from tools import _ext
            got = _ext.post("nts/status", {"b_no": [brn]}, timeout=6)
            if not isinstance(got, dict):
                return None
        row = (got.get("data") or [{}])[0]
        if not row.get("b_stt") and "등록되어 있지 않은" in (row.get("tax_type") or ""):
            return {"status": "국세청에 등록되지 않은 번호", "tax_type": ""}
        return {"status": row.get("b_stt") or "확인 안 됨", "tax_type": row.get("tax_type") or "", "closed_at": row.get("end_dt") or ""}
    except Exception:  # noqa: BLE001 (키 · 망 문제는 조회를 멈추지 않는다)
        return None


@router.get("/api/biz/lookup")
async def lookup(brn: str = Query("", max_length=20)):
    num = re.sub(r"\D", "", brn or "")
    if len(num) != 10:
        return {"ok": False, "error": "사업자등록번호는 숫자 10자리입니다 (예: 616-12-34012)."}
    if not valid(num) and num != "0000000000":
        return {"ok": False, "error": "번호가 맞지 않습니다. 한 자리씩 다시 확인해 주세요."}
    pretty = f"{num[:3]}-{num[3:5]}-{num[5:]}"
    nts = await asyncio.to_thread(_nts_status, num)
    store = _registry().get(num)
    profile = {k: v for k, v in (store or {}).items() if k not in ("brn", "source_note", "onboarded", "seed")}
    profile["brn"] = pretty
    return {"ok": True, "brn": pretty, "kind": "시연용 가상 사업자" if num == "0000000000" else kind_of(num), "status": nts, "found": bool(store),
            "seed": (store or {}).get("seed"),                    # 시연용: 캘린더 · 재료 · 단골 예시 자료 (비어 있을 때만 채운다)
            "source": (store or {}).get("source_note") if store else None, "profile": profile,
            "message": (f"「{store['name']}」 정보를 찾아 채웠습니다." if store else
                        "번호는 올바릅니다. 가게 이름 · 주소는 등록부에서 찾지 못해 직접 넣어 주셔야 합니다.")}
