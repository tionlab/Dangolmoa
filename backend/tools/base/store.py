"""가게 자료 툴 — 사장님 화면(내 가게 · 캘린더 · 판매 품목 · 매출 분석 · 지도 · 뉴스룸)의 자료를 에이전트가 읽고 추가 · 수정 · 삭제한다.

화면과 같은 저장소(server/store_db · page_db)를 쓰므로, 여기서 바꾼 것은 화면에 바로 보이고 화면에서 바꾼 것은 여기서 바로 읽힌다.
가게 키는 채팅 · MCP 가 정해 준다(server/store_ctx). 파일 · 셸로 DB 를 고치지 말고 이 툴을 쓴다.
"""
from __future__ import annotations

import functools
import re
import threading
import time
from datetime import date

from server import page_db, store_ctx, store_db
from tools._base import ToolResult, tool

KINDS = ["일정", "행사", "휴무", "발주", "홍보"]
ROOMS = ["업종 뉴스", "동네 소식", "지원 사업", "업무 요약", "메모"]
PROFILE_KEYS = [k for k in store_db.COLUMNS if k != "extra"]
_LOCK = threading.RLock()          # 에이전트가 같은 차례에 여러 수정을 동시에 보내도 읽고-고치고-쓰기가 겹치지 않게


def locked(fn):
    @functools.wraps(fn)
    def run(*a, **kw):
        with _LOCK:
            return fn(*a, **kw)
    return run


def _sid() -> str:
    sid = store_ctx.current.get()
    if not store_db.valid_id(sid):
        raise PermissionError("어느 가게인지 알 수 없습니다 (가게 키 없음). 화면에서 연 대화 · MCP 의 store_id 로만 쓸 수 있습니다.")
    return sid


def _err(e: Exception) -> ToolResult:
    return ToolResult(llm={"ok": False, "error": str(e)}, ui={"kind": "text", "text": f"⚠ {e}"})


def _list(key: str) -> list:
    v, _ = page_db.get(_sid(), key)
    return v if isinstance(v, list) else []


def _save(key: str, value) -> None:
    page_db.save(_sid(), key, value)
    store_ctx.mark(key)


def _profile() -> dict:
    p, _ = store_db.get(_sid())
    return p or {}


def _save_profile(p: dict) -> None:
    store_db.save(_sid(), p)
    store_ctx.mark("profile")


def _menus(p: dict) -> list[str]:
    """쉼표로 나누되 괄호 안 쉼표는 그대로 (화면 lib/pages.js splitMenus 와 같은 규칙)"""
    out, buf, depth = [], "", 0
    for ch in p.get("menus") or "":
        depth += ch in "([" ; depth -= ch in ")]" and depth > 0
        if ch in ",\n" and depth == 0:
            out.append(buf)
            buf = ""
        else:
            buf += ch
    out.append(buf)
    return [m.strip() for m in out if m.strip()]


def _extra(memo, link) -> dict:
    """일정의 세부 메모 · 링크 (링크는 http(s) 주소만)"""
    out = {}
    if str(memo or "").strip():
        out["memo"] = str(memo).strip()[:1000]
    if re.match(r"^https?://\S+$", str(link or "").strip()):
        out["link"] = str(link).strip()[:500]
    return out


def _day(text: str) -> str:
    s = str(text or "").strip().replace(".", "-").replace("/", "-")
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if not m:
        raise ValueError(f"날짜는 YYYY-MM-DD 로 넣어 주세요: {text}")
    y, mo, d = map(int, m.groups())
    return date(y, mo, d).isoformat()


@tool(
    name="store_read",
    title="가게 자료 읽기",
    description=(
        "사장님 화면에 저장된 가게 자료를 읽는다. what: all(전부) · profile(내 가게 정보: 업종 · 동네 · 매출 · 메뉴 · 강점 등, 매출 분석 · 지도 화면도 이 값을 씀) · "
        "calendar(캘린더 일정) · products(판매 품목 · 대표 품목 · 가격) · newsroom(뉴스룸 글) · pins(앱스 즐겨찾기) · 그 밖의 자료 이름. 바꾸기 전에 먼저 읽어 id 를 확인한다."
    ),
    params={"what": {"type": "string", "description": "all · profile · calendar · products · newsroom · pins · 자료 이름 (기본 all)"},
            "date_from": {"type": "string", "description": "캘린더를 이 날짜부터 (YYYY-MM-DD, 선택)"},
            "date_to": {"type": "string", "description": "캘린더를 이 날짜까지 (선택)"}},
    required=[],
)
def store_read(what: str = "all", date_from: str = "", date_to: str = "") -> ToolResult:
    try:
        what = (what or "all").strip()
        out = {}
        if what in ("all", "profile"):
            out["profile"] = _profile()
        if what in ("all", "calendar"):
            ev = sorted(_list("calendar"), key=lambda e: (e.get("date", ""), e.get("id", "")))
            ev = [e for e in ev if (not date_from or e.get("date", "") >= _day(date_from)) and (not date_to or e.get("date", "") <= _day(date_to))]
            out["calendar"] = ev
        if what in ("all", "products"):
            p = out.get("profile") or _profile()
            out["products"] = {"items": _menus(p), "signature": p.get("signature", ""), "price": p.get("price", "")}
        if what in ("all", "newsroom"):
            out["newsroom"] = [{k: n.get(k) for k in ("id", "room", "title", "createdAt")} | {"body": str(n.get("body", ""))[:400]}
                               for n in _list("newsroom")]
        if what in ("all", "pins"):
            out["pins"] = _list("pins")                                   # 앱스 즐겨찾기 [{id, open, title}]
        if what not in ("all", "profile", "calendar", "products", "newsroom", "pins"):
            if not page_db.valid_key(what):
                raise ValueError("자료 이름은 영문 소문자 · 숫자 · _ 입니다.")
            out[what], _ = page_db.get(_sid(), what)
        return ToolResult(llm={"ok": True, **out}, ui={"kind": "json", "data": out})
    except Exception as e:  # noqa: BLE001
        return _err(e)


@tool(
    name="store_profile_update",
    title="내 가게 정보 고치기",
    description=(
        "내 가게 정보(설정 › 내 가게 · 매출 분석 · 지도 화면이 쓰는 값)를 고친다. fields 에 바꿀 칸만 넣는다. "
        f"기본 칸: {', '.join(PROFILE_KEYS)}. 그 밖의 영문 소문자 칸(업종별 추가 항목 예: rooms, room_rate, capacity)도 저장된다. "
        "remove 에 칸 이름을 넣으면 비운다. 매출은 만원 단위, 비중은 % 숫자."
    ),
    params={"fields": {"type": "object", "description": "바꿀 칸 → 값 (예: {\"hours\": \"10:00~20:00\", \"monthly_sales\": 1300})"},
            "remove": {"type": "array", "items": {"type": "string"}, "description": "비울 칸 이름"}},
    required=[],
)
@locked
def store_profile_update(fields: dict | None = None, remove: list | None = None) -> ToolResult:
    try:
        p = _profile()
        before = dict(p)
        for k, v in (fields or {}).items():
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", str(k)):
                raise ValueError(f"칸 이름이 올바르지 않습니다: {k}")
            p[k] = v
        for k in remove or []:
            p[k] = [] if isinstance(p.get(k), list) else {} if isinstance(p.get(k), dict) else ""
        _save_profile(p)
        diff = {k: {"전": before.get(k), "후": p.get(k)} for k in {*(fields or {}), *(remove or [])}}
        return ToolResult(llm={"ok": True, "바뀜": diff}, ui={"kind": "json", "data": diff})
    except Exception as e:  # noqa: BLE001
        return _err(e)


@tool(
    name="store_calendar",
    title="캘린더 일정 관리",
    description=(
        f"캘린더 일정을 추가 · 수정 · 삭제한다. 종류(kind): {' · '.join(KINDS)}. action: add(date · title · kind · memo · link, 여러 개면 items) · "
        "update(id + 바꿀 값) · delete(id, 여러 개면 ids) · clear_day(date 의 일정 모두 삭제). 날짜는 YYYY-MM-DD. "
        "행사 · 축제는 memo 에 장소 · 시간 · 준비할 것을, link 에 공식 안내 페이지 주소를 넣어 둔다."
    ),
    params={"action": {"type": "string", "enum": ["add", "update", "delete", "clear_day"]},
            "id": {"type": "string"}, "ids": {"type": "array", "items": {"type": "string"}},
            "date": {"type": "string"}, "title": {"type": "string"}, "kind": {"type": "string", "enum": KINDS},
            "memo": {"type": "string", "description": "세부 메모 (장소 · 시간 · 준비할 것)"}, "link": {"type": "string", "description": "관련 웹 주소 (https://…)"},
            "items": {"type": "array", "description": "여러 개 추가", "items": {"type": "object", "properties": {
                "date": {"type": "string"}, "title": {"type": "string"}, "kind": {"type": "string", "enum": KINDS},
                "memo": {"type": "string"}, "link": {"type": "string"}}, "required": ["date", "title"]}}},
    required=["action"],
)
@locked
def store_calendar(action: str, id: str = "", ids: list | None = None, date: str = "", title: str = "", kind: str = "",  # noqa: A002
                   items: list | None = None, memo: str = "", link: str = "") -> ToolResult:
    try:
        ev = _list("calendar")
        done = []
        skipped = []
        if action == "add":
            have = {(x.get("date"), re.sub(r"\s", "", x.get("title", ""))) for x in ev}
            for i, it in enumerate(items or [{"date": date, "title": title, "kind": kind, "memo": memo, "link": link}]):
                if not str(it.get("title") or "").strip():
                    raise ValueError("title 이 비어 있습니다.")
                e = {"id": f"{int(time.time() * 1000)}{i}", "date": _day(it.get("date")), "title": str(it["title"]).strip()[:80],
                     "kind": it.get("kind") if it.get("kind") in KINDS else "일정"}
                e.update(_extra(it.get("memo"), it.get("link")))
                key = (e["date"], re.sub(r"\s", "", e["title"]))
                if key in have:                                    # 같은 날 같은 일정은 다시 넣지 않는다
                    skipped.append(f'{e["date"]} {e["title"]}')
                    continue
                have.add(key)
                ev.append(e)
                done.append(e)
        elif action == "update":
            e = next((x for x in ev if x.get("id") == id), None)
            if e is None:
                raise ValueError(f"id {id} 일정이 없습니다. store_read(what='calendar') 로 확인하세요.")
            if date:
                e["date"] = _day(date)
            if title:
                e["title"] = title.strip()[:80]
            if kind in KINDS:
                e["kind"] = kind
            if memo or link:
                e.update(_extra(memo or e.get("memo"), link or e.get("link")))
            done.append(e)
        elif action == "delete":
            gone = set(ids or []) | ({id} if id else set())
            done = [x for x in ev if x.get("id") in gone]
            if not done:
                raise ValueError("지울 id 가 없습니다.")
            ev = [x for x in ev if x.get("id") not in gone]
        elif action == "clear_day":
            d = _day(date)
            done = [x for x in ev if x.get("date") == d]
            ev = [x for x in ev if x.get("date") != d]
        else:
            raise ValueError("action 은 add · update · delete · clear_day")
        _save("calendar", ev)
        return ToolResult(llm={"ok": True, "action": action, "대상": done, "전체_일정_수": len(ev), **({"이미_있어서_건너뜀": skipped} if skipped else {})},
                          ui={"kind": "table", "title": f"캘린더 · {action}", "columns": ["날짜", "종류", "제목", "메모", "id"],
                              "rows": [[e["date"], e.get("kind", ""), e["title"], e.get("memo", ""), e["id"]] for e in done], "note": ""})
    except Exception as e:  # noqa: BLE001
        return _err(e)


@tool(
    name="store_products",
    title="판매 품목 관리",
    description=(
        "판매 품목(메뉴 · 상품) 목록을 고친다. action: add(names 여러 개 가능) · delete(names) · rename(name → new_name) · "
        "set_signature(name 을 대표 품목으로, price 는 원) · set_price(대표 품목 가격) · replace(names 로 목록 전체 바꾸기)."
    ),
    params={"action": {"type": "string", "enum": ["add", "delete", "rename", "set_signature", "set_price", "replace"]},
            "name": {"type": "string"}, "names": {"type": "array", "items": {"type": "string"}},
            "new_name": {"type": "string"}, "price": {"type": "number", "description": "원"}},
    required=["action"],
)
@locked
def store_products(action: str, name: str = "", names: list | None = None, new_name: str = "", price: float | None = None) -> ToolResult:
    try:
        p = _profile()
        items, want = _menus(p), [str(n).strip() for n in (names or ([name] if name else [])) if str(n).strip()]
        if action == "add":
            items += [n for n in want if n not in items]
        elif action == "delete":
            items = [n for n in items if n not in want]
            if p.get("signature") in want:
                p["signature"] = ""
        elif action == "rename":
            if name not in items or not new_name.strip():
                raise ValueError(f"'{name}' 품목이 없거나 새 이름이 비었습니다.")
            items = [new_name.strip() if n == name else n for n in items]
            if p.get("signature") == name:
                p["signature"] = new_name.strip()
        elif action == "set_signature":
            if name and name not in items:
                items.append(name)
            p["signature"] = name
            if price is not None:
                p["price"] = int(price)
        elif action == "set_price":
            p["price"] = int(price or 0)
        elif action == "replace":
            items = want
        else:
            raise ValueError("action 이 올바르지 않습니다.")
        p["menus"] = ", ".join(items)
        _save_profile(p)
        out = {"items": items, "signature": p.get("signature", ""), "price": p.get("price", "")}
        return ToolResult(llm={"ok": True, "action": action, **out}, ui={"kind": "json", "data": out})
    except Exception as e:  # noqa: BLE001
        return _err(e)


@tool(
    name="store_newsroom",
    title="뉴스룸 글 관리",
    description=f"뉴스룸 글을 추가 · 수정 · 삭제한다. room(분류): {' · '.join(ROOMS)}. action: add(title · body · room) · update(id + 바꿀 값) · delete(id).",
    params={"action": {"type": "string", "enum": ["add", "update", "delete"]}, "id": {"type": "string"},
            "title": {"type": "string"}, "body": {"type": "string", "description": "마크다운 본문"}, "room": {"type": "string", "enum": ROOMS}},
    required=["action"],
)
@locked
def store_newsroom(action: str, id: str = "", title: str = "", body: str = "", room: str = "") -> ToolResult:  # noqa: A002
    try:
        items = _list("newsroom")
        if action == "add":
            if not title.strip():
                raise ValueError("title 이 비어 있습니다.")
            n = {"id": f"n_{int(time.time() * 1000)}", "room": room or "메모", "title": title.strip()[:120], "body": body[:20000],
                 "createdAt": int(time.time() * 1000)}
            items.insert(0, n)
        elif action == "update":
            n = next((x for x in items if x.get("id") == id), None)
            if n is None:
                raise ValueError(f"id {id} 글이 없습니다.")
            n.update({k: v for k, v in (("title", title.strip()), ("body", body), ("room", room)) if v})
        elif action == "delete":
            n = next((x for x in items if x.get("id") == id), None)
            if n is None:
                raise ValueError(f"id {id} 글이 없습니다.")
            items = [x for x in items if x.get("id") != id]
        else:
            raise ValueError("action 은 add · update · delete")
        _save("newsroom", items[:200])
        return ToolResult(llm={"ok": True, "action": action, "id": n["id"], "title": n.get("title")},
                          ui={"kind": "text", "text": f"뉴스룸 · {action}: {n.get('title')}"})
    except Exception as e:  # noqa: BLE001
        return _err(e)


@tool(
    name="store_data",
    title="업무 페이지 자료 (그 밖의 것)",
    description="위 전용 툴에 없는 업무 페이지 자료를 이름(key)으로 직접 읽고 쓴다. action: get · set(value 로 통째로 바꿈) · delete. 캘린더 · 뉴스룸 · 가게 정보는 전용 툴을 먼저 쓴다.",
    params={"action": {"type": "string", "enum": ["get", "set", "delete"]}, "key": {"type": "string", "description": "자료 이름 (영문 소문자 · 숫자 · _)"},
            "value": {"type": "string", "description": "set 할 값 (JSON 글, 예: [{\"a\": 1}])"}},
    required=["action", "key"],
)
@locked
def store_data(action: str, key: str, value=None) -> ToolResult:
    try:
        if not page_db.valid_key(key):
            raise ValueError("자료 이름은 영문 소문자 · 숫자 · _ (40자 이내)")
        if action == "get":
            v, _ = page_db.get(_sid(), key)
            return ToolResult(llm={"ok": True, "key": key, "value": v}, ui={"kind": "json", "data": v})
        if isinstance(value, str):
            import json
            try:
                value = json.loads(value)
            except ValueError:
                pass
        _save(key, None if action == "delete" else value)
        return ToolResult(llm={"ok": True, "key": key, "action": action}, ui={"kind": "text", "text": f"{key} · {action}"})
    except Exception as e:  # noqa: BLE001
        return _err(e)
