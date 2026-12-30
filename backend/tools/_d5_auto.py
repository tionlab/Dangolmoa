"""D5 대본 자동 작성: 사용자가 슬라이드 · 대본을 비워 두었을 때 가게 정보 + 홍보 재료(D2)로 4~5장을 만든다.

앱 LLM 이 쓰고, 실패하면 틀에 맞춘 대본으로 대신한다. 쓰는 재료는 가게 정보와 공개 자료(검색 키워드 · 행사)뿐이다.
"""
from __future__ import annotations

import json
import logging
import re

log = logging.getLogger("d5_auto")


def material(biz: str, product: str, store_name: str, bjd: str, strengths: str) -> dict:
    try:
        from tools import d2_promo_copy
        r = d2_promo_copy.run(biz=biz or "가게", product=product or "대표 메뉴", store_name=store_name, bjd=bjd, strengths=strengths)
        return r.llm if isinstance(r.llm, dict) else {}
    except Exception as e:  # noqa: BLE001
        log.warning("홍보 재료를 못 받음: %s", e)
        return {}


def _template(shop: str, biz: str, bjd: str, product: str, strengths: str, menus: str, address: str, hours: str, mat: dict) -> list[dict]:
    pts = [p.strip() for p in re.split(r"[,\n·]", strengths or "") if p.strip()][:3]
    menu = [m.strip() for m in re.split(r"[,\n]", menus or "") if m.strip()][:3]
    words = [w if isinstance(w, str) else w[0] for w in (mat.get("이달의_키워드") or [])][:2]
    events = [e.get("행사") or e.get("이름") if isinstance(e, dict) else str(e) for e in (mat.get("이달의_행사") or [])][:1]
    where = bjd or "제주"
    deck = [{"title": shop, "points": [f"{where}의 {biz or '가게'}"], "narration": f"안녕하세요. {where}에 있는 {shop}입니다."}]
    if product or menu:
        deck.append({"title": "이 집의 대표 메뉴", "points": [product, *menu][:4] if product else menu,
                     "narration": f"대표 메뉴는 {product or menu[0]}입니다." + (f" {', '.join(menu[:2])}도 함께 즐겨 보세요." if menu else "")})
    if pts:
        deck.append({"title": "우리 가게만의 매력", "points": pts, "narration": " ".join(f"{p}." for p in pts[:2])})
    if words or events:
        deck.append({"title": "이번 달 제주", "points": [*(f"#{w}" for w in words), *events],
                     "narration": (f"이번 달에는 {events[0]}도 열립니다. " if events else "") + (f"{words[0]} 찾는 분들께 잘 어울려요." if words else "")})
    deck.append({"title": "찾아오시는 길", "points": [p for p in (address, hours) if p] or [where],
                 "narration": f"{address or where}에서 기다리겠습니다." + (f" 영업 시간은 {hours}입니다." if hours else "")})
    return deck


def write(store_name: str, biz: str, bjd: str, product: str, strengths: str, menus: str, address: str, hours: str) -> tuple[list[dict], str]:
    """(슬라이드 목록, 만든 방식 'LLM' | '틀')"""
    shop = store_name or "우리 가게"
    mat = material(biz, product, shop, bjd, strengths)
    info = {"가게": shop, "업종": biz, "동네": bjd, "대표_메뉴": product, "메뉴": menus, "강점": strengths, "주소": address, "영업_시간": hours,
            "이달의_키워드": mat.get("이달의_키워드"), "이달의_행사": mat.get("이달의_행사"), "금지_표현": mat.get("금지_표현_기준")}
    prompt = ("제주 가게의 발표형 홍보 영상 대본을 쓴다. 아래 자료만 쓰고 없는 사실(가격 · 수상 · 효능)은 만들지 않는다. "
              "슬라이드 4~5장: 첫 장 표지(가게 이름 + 한 줄), 가운데 요점 2~3개씩, 마지막 장 방문 안내. "
              "narration 은 한 장에 1~2문장, 20~70자의 공손한 말투. points 는 화면에 쓸 짧은 구절. "
              'JSON 만 출력: {"title": 영상 제목, "slides": [{"title", "points": [..], "narration"}]}\n\n자료: ' + json.dumps(info, ensure_ascii=False, default=str))
    try:
        from google.genai import types

        from agent import llm
        from agent.settings import load_settings
        s = load_settings()
        resp = llm.generate(
            s, prompt,
            types.GenerateContentConfig(response_mime_type="application/json", temperature=0.6,
                                               thinking_config=llm.thinking("low", s.model),
                                               http_options=types.HttpOptions(timeout=30_000)))
        data = json.loads(resp.text or "{}")
        slides = data.get("slides") if isinstance(data, dict) else None
        if isinstance(slides, list) and len(slides) >= 2:
            return slides[:6], "LLM"
    except Exception as e:  # noqa: BLE001 (키 · 프롬프트가 섞일 수 있어 내용은 남기지 않는다)
        log.warning("대본 자동 작성 실패 → 틀 사용: %s", type(e).__name__)
    return _template(shop, biz, bjd, product, strengths, menus, address, hours, mat), "틀"
