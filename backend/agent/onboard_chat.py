"""가게 등록 문답 — 가게 정보에서 빠진 것을 하나씩 묻고, 사장님 답을 항목에 채운다.

화면(가게 등록 → AI와 대화로 채우기)에서 호출한다. 채울 값과 다음 질문만 돌려주고, 저장은 화면이 한다.
가게 정보는 사장님이 직접 입력한 값이라 LLM 에 보내도 된다 (센터 데이터 아님).
"""
from __future__ import annotations

import json

from google.genai import types

from . import llm
from .profile_assist import FIELDS, _coerce
from .settings import load_settings

# 꼭 알아야 하는 것 (먼저 묻는다) → 있으면 분석이 더 정확해지는 것
CORE = ["biz", "name", "bjd", "monthly_sales", "signature", "customers", "open_days", "hours"]
EXTRA = ["service", "seats", "staff", "rent", "price", "menus", "concept", "strengths", "worries", "goal",
         "weekend_share", "tourist_share", "time_shares", "peak_months", "channels", "open_year", "monthly_cnt", "address"]

SYSTEM = """너는 제주 소상공인이 가게를 등록하는 것을 옆에서 도와주는 상담원이다. 쉬운 말로, 한 번에 질문 하나만 한다.
사장님의 답에서 가게 정보에 해당하는 값을 뽑고, 다음에 물어볼 항목에 대한 질문을 만든다.

규칙
- 답은 JSON 객체 하나: {"filled": {항목: 값, ...}, "ask": "다음 질문", "choices": ["예시 답", ...]}
- filled 에는 사장님이 이번 답에서 분명히 말한 값만 넣는다. 한 번에 여러 항목을 말했으면 모두 뽑는다. 말하지 않은 것을 지어내지 않는다. 답이 엉뚱하거나 비어 있으면 filled 는 비운다.
- 값의 모양: text 는 문자열, number 는 숫자, list 는 문자열 배열, shares 는 {"오전": 숫자, "점심": 숫자, "오후": 숫자, "저녁": 숫자, "밤": 숫자}.
- 금액 단위: 월매출 · 임차료는 만원, 가격은 원. 목록 항목은 안내에 적힌 보기 안에서 고른다.
- ask 는 '다음에 물어볼 항목'을 묻는 한두 문장의 존댓말. 항목 이름이나 기술 용어를 쓰지 말고 사장님이 바로 답할 수 있게 구체적으로 묻는다. 답이 엉뚱했으면 부드럽게 다시 묻는다.
- 가게 이름 · 주소 · 동네처럼 사장님만 아는 것에는 choices 를 비운다. choices 는 그 질문에 눌러서 답할 수 있는 짧은 예시 0~6개. 목록 항목이면 안내의 보기에서, 주관식이면 흔한 예시를. 숫자 질문이면 비워도 된다.
- 다음에 물어볼 항목이 없으면 ask 는 빈 글자로 둔다.
"""


def _empty(v) -> bool:
    if isinstance(v, dict):
        for x in v.values():
            try:
                if float(x) > 0:
                    return False
            except (TypeError, ValueError):
                pass
        return True
    return v in (None, "", [])


def missing_of(profile: dict, skipped: list[str], more: bool) -> list[str]:
    """아직 비어 있고 건너뛰지 않은 항목을 중요한 순서로."""
    order = CORE + (EXTRA if more else [])
    return [k for k in order if _empty(profile.get(k)) and k not in skipped]


def _parse(text: str) -> dict:
    text = (text or "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        a, b = text.find("{"), text.rfind("}")
        try:
            return json.loads(text[a:b + 1]) if a >= 0 and b > a else {}
        except json.JSONDecodeError:
            return {}


def _summary(profile: dict, optional: list[str]) -> str:
    base = "필요한 정보는 다 채웠어요."
    if optional:
        names = " · ".join(FIELDS[k][1].split(" (")[0].split(".")[0] for k in optional[:4])
        return f"{base} 더 알려 주시면 분석이 더 정확해져요 (예: {names}). 계속 이야기해 볼까요?"
    return f"{base} 모든 칸이 채워졌어요."


def next_step(profile: dict, answer: str, target: str | None, skipped: list[str], more: bool = False) -> dict:
    """답 → {"filled", "ask", "choices", "missing", "target", "done"}. 허용한 항목만, 값 모양을 맞춰서."""
    s = load_settings()
    answer = (answer or "").strip()[:2000]
    filled: dict = {}
    after = dict(profile)
    if answer:
        current = {k: profile.get(k) for k in FIELDS if not _empty(profile.get(k))}
        guide = "\n".join(f"- {k} ({kind}): {desc}" for k, (kind, desc) in FIELDS.items())
        # 방금 한 질문의 항목을 알려 주면 "네" · "300" 같은 짧은 답도 맞는 칸에 들어간다
        asked = f"{target} ({FIELDS[target][1]})" if target in FIELDS else "없음"
        nxt_guess = [k for k in missing_of(profile, skipped, more) if k != target][:1]
        nxt = nxt_guess[0] if nxt_guess else None
        nxt_txt = f"{nxt} ({FIELDS[nxt][1]})" if nxt else "없음 (더 물을 것 없음)"
        prompt = (f"# 항목 목록\n{guide}\n\n# 지금 가게 정보\n{json.dumps(current, ensure_ascii=False)}\n\n"
                  f"# 방금 한 질문이 묻던 항목\n{asked}\n\n# 사장님 답\n{answer}\n\n# 다음에 물어볼 항목\n{nxt_txt}")
        data = _gen(s, prompt)
        for key, value in (data.get("filled") or {}).items():
            if key in FIELDS:
                fixed = _coerce(FIELDS[key][0], value)
                if fixed is not None and not _empty(fixed):
                    filled[key] = fixed
        after.update(filled)
        # 답을 받고 나서 정말 비어 있는 다음 항목 기준으로 질문이 필요하다
        miss = missing_of(after, skipped, more)
        if miss and miss[0] != nxt:
            data = _gen(s, f"# 항목 목록\n{guide}\n\n# 지금 가게 정보\n{json.dumps({k: after.get(k) for k in FIELDS if not _empty(after.get(k))}, ensure_ascii=False)}\n\n"
                           f"# 사장님 답\n(이미 반영함)\n\n# 다음에 물어볼 항목\n{miss[0]} ({FIELDS[miss[0]][1]})")
    else:
        miss = missing_of(after, skipped, more)
        if miss:
            guide = "\n".join(f"- {k} ({kind}): {desc}" for k, (kind, desc) in FIELDS.items())
            current = {k: after.get(k) for k in FIELDS if not _empty(after.get(k))}
            data = _gen(s, f"# 항목 목록\n{guide}\n\n# 지금 가게 정보\n{json.dumps(current, ensure_ascii=False)}\n\n"
                           f"# 사장님 답\n(아직 없음. 첫 질문이다)\n\n# 다음에 물어볼 항목\n{miss[0]} ({FIELDS[miss[0]][1]})")
        else:
            data = {}
    miss = missing_of(after, skipped, more)
    optional = [k for k in EXTRA if _empty(after.get(k)) and k not in skipped]
    if not miss:
        return {"filled": filled, "ask": _summary(after, optional), "choices": [], "missing": [], "optional": optional,
                "target": None, "done": True}
    choices = [str(c).strip()[:30] for c in (data.get("choices") or []) if str(c).strip()][:6] if isinstance(data.get("choices"), list) else []
    ask = str(data.get("ask") or "").strip()[:300] or f"{FIELDS[miss[0]][1].split(' (')[0]}을(를) 알려 주세요."
    return {"filled": filled, "ask": ask, "choices": choices, "missing": miss, "optional": optional, "target": miss[0], "done": False}


def _gen(s, prompt: str) -> dict:
    config = types.GenerateContentConfig(system_instruction=SYSTEM, response_mime_type="application/json")
    resp = llm.generate(s, prompt, config)
    data = _parse(resp.text)
    return data if isinstance(data, dict) else {}
