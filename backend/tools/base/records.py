"""업종 특화 목록 자료 툴 — 재료 · 발주(inventory), 객실 · 예약(bookings), 체험 예약(reservations), 택배 주문(orders),
예약 손님(appointments), 단골 손님(customers). 화면 frontend/lib/records.js 와 같은 자료 이름 · 칸 이름을 쓴다.
목록 한 줄씩 추가 · 수정 · 삭제한다 (store_data 처럼 통째로 바꾸지 않아 사장님 화면 입력과 겹쳐도 안전).
"""
from __future__ import annotations

import time

from tools._base import ToolResult, tool
from tools.base.store import _err, _list, _save, locked

KINDS = {
    "inventory": ("재료 · 발주", ["name", "qty", "unit", "min", "supplier", "memo"]),
    "bookings": ("객실 · 예약", ["guest", "room", "checkin", "checkout", "people", "channel", "status", "memo"]),
    "reservations": ("체험 예약", ["name", "date", "time", "people", "program", "status", "memo"]),
    "orders": ("택배 주문", ["customer", "item", "qty", "date", "status", "address"]),
    "appointments": ("예약 손님", ["name", "date", "time", "service", "status", "memo"]),
    "customers": ("단골 손님", ["name", "contact", "last", "visits", "likes", "memo"]),
}
NUMS = {"qty", "min", "people", "visits"}


def _clean(kind: str, item: dict) -> dict:
    out = {}
    for k in KINDS[kind][1]:
        v = (item or {}).get(k)
        if v in (None, ""):
            continue
        if k in NUMS:
            try:
                v = float(v)
                v = int(v) if v == int(v) else v
            except (TypeError, ValueError):
                continue
        out[k] = v if k in NUMS else str(v)[:500]
    return out


@tool(
    name="store_records",
    title="업종 특화 목록 관리",
    description=(
        "업종별 업무 탭의 목록을 읽고 한 줄씩 추가 · 수정 · 삭제한다. kind: "
        + " · ".join(f"{k}({v[0]}: {', '.join(v[1])})" for k, v in KINDS.items())
        + ". action: list · add(item) · update(id + item 의 바꿀 칸) · delete(id). 날짜는 YYYY-MM-DD. "
        "예: '원두 5kg 남았어' → inventory update/add, '토요일 2명 체험 예약' → reservations add, '김 사장님 단골로 적어 둬' → customers add."
    ),
    params={"kind": {"type": "string", "enum": list(KINDS)}, "action": {"type": "string", "enum": ["list", "add", "update", "delete"]},
            "id": {"type": "string"}, "item": {"type": "object", "description": "칸 이름 → 값"}},
    required=["kind", "action"],
)
@locked
def store_records(kind: str, action: str, id: str = "", item: dict | None = None) -> ToolResult:  # noqa: A002
    try:
        if kind not in KINDS:
            raise ValueError(f"kind 는 {', '.join(KINDS)} 중 하나")
        rows = _list(kind)
        if action == "list":
            return ToolResult(llm={"ok": True, "kind": kind, "items": rows}, ui={"kind": "json", "data": rows})
        if action == "add":
            row = _clean(kind, item or {})
            if not row:
                raise ValueError("item 이 비어 있습니다.")
            row = {"id": f"{int(time.time() * 1000)}", **row}
            rows.insert(0, row)
        elif action == "update":
            row = next((r for r in rows if r.get("id") == id), None)
            if row is None:
                raise ValueError(f"id {id} 가 없습니다. action=list 로 확인하세요.")
            row.update(_clean(kind, item or {}))
        elif action == "delete":
            row = next((r for r in rows if r.get("id") == id), None)
            if row is None:
                raise ValueError(f"id {id} 가 없습니다.")
            rows = [r for r in rows if r.get("id") != id]
        else:
            raise ValueError("action 은 list · add · update · delete")
        _save(kind, rows[:500])
        return ToolResult(llm={"ok": True, "kind": kind, "action": action, "item": row, "count": len(rows)},
                          ui={"kind": "text", "text": f"{KINDS[kind][0]} · {action}: {row}"})
    except Exception as e:  # noqa: BLE001
        return _err(e)
