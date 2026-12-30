"""가게 정보 AI 편집 — 사장님이 말로 적은 요청을 가게 정보 항목의 변경안으로 바꾼다.

화면(내 가게 → AI로 편집)에서 호출한다. 변경안만 돌려주고, 적용은 사장님이 화면에서 확인한 뒤에 한다.
가게 정보는 사장님이 직접 입력한 값이라 LLM 에 보내도 된다 (센터 데이터 아님).
"""
from __future__ import annotations

import json

from google.genai import types

from . import llm
from .settings import load_settings

TIMES = ["오전", "점심", "오후", "저녁", "밤"]

# 항목 → (종류, 설명). 화면의 frontend/lib/profile.js 와 같은 항목이어야 한다.
FIELDS: dict[str, tuple[str, str]] = {
    "name": ("text", "가게 이름"),
    "biz": ("text", "업종 (예: 카페, 한식, 횟집, 고깃집, 베이커리, 기념품)"),
    "concept": ("text", "가게 콘셉트 한 줄"),
    "bjd": ("text", "법정동 (예: 애월읍, 노형동)"),
    "address": ("text", "상세 주소"),
    "open_year": ("number", "개업 연도 (예: 2021)"),
    "open_days": ("list", "영업 요일. 월·화·수·목·금·토·일 중에서"),
    "hours": ("text", "영업 시간 (예: 10:00~20:00)"),
    "seats": ("number", "좌석 수"),
    "staff": ("number", "일하는 사람 수 (사장님 포함)"),
    "service": ("list", "판매 방식. 매장·포장·배달·예약·온라인 판매 중에서"),
    "rent": ("number", "월 임차료 (만원)"),
    "monthly_sales": ("number", "월평균 매출 (만원)"),
    "monthly_cnt": ("number", "월 결제 건수"),
    "time_shares": ("shares", "시간대별 매출 비중(%). 오전·점심·오후·저녁·밤"),
    "weekend_share": ("number", "주말(토·일) 매출 비중 (%)"),
    "tourist_share": ("number", "관광객 매출 비중 (%)"),
    "peak_months": ("list", "장사가 잘되는 달. '1월'~'12월' 중에서"),
    "signature": ("text", "대표 메뉴 · 상품"),
    "menus": ("text", "주요 메뉴 · 상품 (쉼표로 구분)"),
    "price": ("number", "주력 상품 가격 (원)"),
    "customers": ("list", "주 고객층. 20대·30대·40대·50대 이상·가족·커플·단체·도민 단골·내국인 관광객·외국인 관광객 중에서"),
    "strengths": ("text", "우리 가게 강점 (쉼표로 구분)"),
    "worries": ("text", "요즘 고민"),
    "goal": ("text", "이루고 싶은 목표"),
    "channels": ("list", "홍보 채널. 인스타그램·네이버 플레이스·블로그·카카오맵·배달앱·현수막/전단·없음 중에서"),
}

SYSTEM = """너는 제주 소상공인의 '가게 정보'를 정리해 주는 도우미다.
사장님의 요청과 지금 가게 정보를 보고, 바꿀 항목만 골라 JSON 으로 답한다.

규칙
- 답은 JSON 객체 하나: {"changes": {항목: 새 값, ...}, "message": "무엇을 왜 바꾸는지 한두 문장"}
- changes 에는 실제로 바뀌는 항목만 넣는다. 요청에 없는 항목은 건드리지 않는다.
- 값의 모양: text 는 문자열, number 는 숫자, list 는 문자열 배열, shares 는 {"오전": 숫자, "점심": 숫자, "오후": 숫자, "저녁": 숫자, "밤": 숫자}.
- 목록(list)·쉼표로 구분하는 글(text)에 '추가'하라는 요청이면 기존 값에 덧붙인 전체 값을 준다. '빼라'는 요청이면 뺀 전체 값을 준다.
- 사장님이 말하지 않은 수치를 지어내지 않는다. 애매하면 바꾸지 말고 message 에서 되묻는다.
- 금액 단위에 주의한다: 월매출·임차료는 만원, 가격은 원.
"""


def _coerce(kind: str, value):
    if kind == "number":
        try:
            x = float(str(value).replace(",", ""))
        except (TypeError, ValueError):
            return None
        return int(x) if x == int(x) else x
    if kind == "list":
        if isinstance(value, str):
            value = [v.strip() for v in value.replace("·", ",").split(",")]
        return [str(v).strip() for v in value if str(v).strip()] if isinstance(value, list) else None
    if kind == "shares":
        if not isinstance(value, dict):
            return None
        out = {}
        for t in TIMES:
            try:
                out[t] = float(value.get(t, 0) or 0)
            except (TypeError, ValueError):
                out[t] = 0
        return out
    return None if value is None else str(value).strip()


def propose(profile: dict, instruction: str) -> dict:
    """요청 → {"changes": {...}, "message": "..."}. 허용한 항목만, 값 모양을 맞춰서 돌려준다."""
    s = load_settings()
    current = {k: profile.get(k) for k in FIELDS if profile.get(k) not in (None, "", [], {})}
    guide = "\n".join(f"- {k} ({kind}): {desc}" for k, (kind, desc) in FIELDS.items())
    prompt = (f"# 항목 목록\n{guide}\n\n# 지금 가게 정보\n{json.dumps(current, ensure_ascii=False)}\n\n"
              f"# 사장님 요청\n{instruction.strip()[:2000]}")
    config = types.GenerateContentConfig(system_instruction=SYSTEM, response_mime_type="application/json")
    resp = llm.generate(s, prompt, config)
    text = (resp.text or "").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        data = json.loads(text[start:end + 1]) if start >= 0 and end > start else {}
    changes = {}
    for key, value in (data.get("changes") or {}).items():
        if key not in FIELDS:
            continue
        fixed = _coerce(FIELDS[key][0], value)
        if fixed is not None and fixed != profile.get(key):
            changes[key] = fixed
    return {"changes": changes, "message": str(data.get("message") or "")[:500]}
