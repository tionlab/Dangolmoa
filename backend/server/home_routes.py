"""홈 대시보드 — 사장님이 아침에 한 번 보면 되는 것만: 이번 주 손님 예보 · 우리 매출 위치 · 시즌 흐름과 이달 행사 · 요즘 뜨는 품목 ·
이달 제철 농산물 · 다가오는 일정, 그리고 이것을 에이전트가 짧게 정리한 「오늘의 브리핑」.

  GET /api/home/{store_id}         그림용 자료 (툴 결과에서 필요한 블록만 골라 담음, 몇 초)
  GET /api/home/{store_id}/brief   브리핑 글 (앱 LLM, 실패하면 규칙 문장). 가게 · 날짜별로 6시간 저장
툴 결과는 툴과 같은 규칙(센터 수치 보호 · llm/ui 나눔)을 그대로 따른다. 브리핑에는 llm 쪽 요약만 넘긴다.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from datetime import date, timedelta

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from server import page_db, store_db

log = logging.getLogger("home")
router = APIRouter()
_cache: dict[str, tuple[float, dict]] = {}
TTL = 6 * 3600
_shared: dict[str, tuple[float, asyncio.Task]] = {}   # 홈 자료 · 브리핑이 같은 툴 결과를 나눠 쓴다
SHARED_TTL = 10 * 60


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _call(name: str, args: dict):
    from tools import load
    t = load().get(name)
    if t is None:
        return None
    try:
        return t.call({k: v for k, v in args.items() if v not in (None, "", [], {})})
    except Exception as e:  # noqa: BLE001
        log.warning("홈 자료 %s 실패: %s", name, e)
        return None


def _blocks(r, *kinds_titles) -> list:
    """결과 블록 중 (종류, 제목에 들어간 말) 이 맞는 것만"""
    if r is None or not isinstance(r.ui, dict):
        return []
    out = []
    for b in r.ui.get("blocks", []):
        for kind, word in kinds_titles:
            if b.get("kind") == kind and (not word or word in (b.get("title") or "")):
                out.append(b)
                break
    return out


async def _gather(profile: dict) -> dict:
    biz, bjd, month = profile.get("biz") or "", profile.get("bjd") or "", date.today().month
    jobs = {
        "forecast": ("d2_visitor_forecast", {"bjd": bjd, "days": 7}),
        "season": ("d1_season_calendar", {"biz": biz, "bjd": bjd}),
        "trend": ("c1_trend_items", {"biz": biz, "bjd": bjd, "top_n": 5}),
        "produce": ("e3_seasonal_produce", {"month": month}),
    }
    if biz and _num(profile.get("monthly_sales")) > 0:
        jobs["sales"] = ("b1_sales_diagnosis", {"biz": biz, "bjd": bjd, "monthly_sales": _num(profile.get("monthly_sales")),
                                                "monthly_cnt": _num(profile.get("monthly_cnt")) or None,
                                                "weekend_share": _num(profile.get("weekend_share")) or None,
                                                "tourist_share": profile.get("tourist_share") if profile.get("tourist_share") not in ("", None) else None,
                                                "time_shares": profile.get("time_shares") or None})
    names = list(jobs)
    results = await asyncio.gather(*[asyncio.to_thread(_call, *jobs[n]) for n in names])
    return dict(zip(names, results))


async def _gather_shared(store_id: str, profile: dict) -> dict:
    """같은 가게 · 같은 가게 정보 · 같은 날이면 툴 묶음을 한 번만 돌린다. 화면이 /home 과 /brief 를 동시에 불러도
    먼저 시작한 계산을 함께 기다린다 (10분 보관)."""
    key = hashlib.sha1(json.dumps([store_id, date.today().isoformat(), profile], ensure_ascii=False, default=str,
                                  sort_keys=True).encode()).hexdigest()
    now = time.time()
    hit = _shared.get(key)
    if hit is None or now - hit[0] > SHARED_TTL or (hit[1].done() and (hit[1].cancelled() or hit[1].exception() is not None)):
        if len(_shared) > 200:
            _shared.clear()
        hit = (now, asyncio.ensure_future(_gather(profile)))
        _shared[key] = hit
    return await asyncio.shield(hit[1])   # 한쪽 요청이 끊겨도 계산은 계속 (다른 쪽이 기다리는 중일 수 있음)


def _upcoming(store_id: str) -> list:
    ev, _ = page_db.get(store_id, "calendar")
    today, end = date.today().isoformat(), (date.today() + timedelta(days=14)).isoformat()
    return sorted([e for e in (ev or []) if today <= str(e.get("date", "")) <= end], key=lambda e: e.get("date", ""))[:8]


def _data(store_id: str, profile: dict, res: dict) -> dict:
    f, s, t, p, b = (res.get(k) for k in ("forecast", "season", "trend", "produce", "sales"))
    month = f"{date.today().month}월"
    sl = s.llm if s is not None and isinstance(s.llm, dict) else {}
    nxt = f"{date.today().month % 12 + 1}월"
    tl = t.llm if t is not None and isinstance(t.llm, dict) else {}
    rising = [x.get("품목") for x in tl.get("뜨는_품목", [])][:5] or [x.get("품목") for x in tl.get("덜_줄어든_품목", [])][:5]
    pl = p.llm if p is not None and isinstance(p.llm, dict) else {}
    return {
        "forecast": {"bars": _blocks(f, ("bars", "")), "busy": (f.llm or {}).get("붐비는 날") if f else None,
                     "quiet": (f.llm or {}).get("한산한 날") if f else None, "area": (f.llm or {}).get("지역") if f else None,
                     "ok": bool(f is not None and _blocks(f, ("bars", "")))},
        "season": {"lines": _blocks(s, ("lines", "시즌")), "now": (sl.get("월별_구분") or {}).get(month), "next": (sl.get("월별_구분") or {}).get(nxt),
                   "events_now": (sl.get("달별_주요행사") or {}).get(month, [])[:4], "events_next": (sl.get("달별_주요행사") or {}).get(nxt, [])[:3],
                   "peak": sl.get("성수기"), "off": sl.get("비수기"), "month": month, "next_month": nxt},
        "sales": {"stats": _blocks(b, ("stats", ""))[:1], "causes": _blocks(b, ("cards", "원인"))[:1], "ok": b is not None},
        "trend": {"items": rising, "rising": bool(tl.get("뜨는_품목")), "bars": _blocks(t, ("bars", "품목"))[:1]},
        "produce": {"items": pl.get("추천_품목") or [], "month": pl.get("월")},
        "calendar": _upcoming(store_id),
        "days": (f.ui or {}).get("days", []) if f is not None and isinstance(f.ui, dict) else [],   # 손님 예보 날짜별 (date · outlook · headline · prep · holiday)
    }


@router.get("/api/home/{store_id}")
async def home(store_id: str):
    if not store_db.valid_id(store_id):
        return JSONResponse({"ok": False, "error": "가게 키가 올바르지 않습니다."}, status_code=400)
    profile, _ = await asyncio.to_thread(store_db.get, store_id)
    profile = profile or {}
    res = await _gather_shared(store_id, profile)
    data = await asyncio.to_thread(_data, store_id, profile, res)
    return {"ok": True, **data}


def _rule_brief(profile: dict, d: dict) -> dict:
    lines = []
    fc = d["forecast"]
    if fc.get("busy"):
        lines.append(f"이번 주 손님이 많을 날: {' · '.join(map(str, fc['busy']))[:60]}. 재료를 넉넉히 준비하세요.")
    if fc.get("quiet"):
        lines.append(f"한산할 날: {' · '.join(map(str, fc['quiet']))[:60]}. 단골 쿠폰이나 평일 세트로 빈 시간을 채워 보세요.")
    se = d["season"]
    if se.get("now"):
        lines.append(f"지금은 {se['now']}이고 다음 달은 {se.get('next') or '-'}입니다." + (f" 이달 행사: {', '.join(se['events_now'][:2])}." if se.get("events_now") else ""))
    if d["trend"]["items"]:
        lines.append(f"요즘 뜨는 품목: {', '.join(d['trend']['items'][:3])}." if d["trend"]["rising"]
                     else f"관련 품목이 모두 작년보다 줄었고, 그나마 덜 줄어든 것은 {', '.join(d['trend']['items'][:2])}입니다.")
    todo = []
    if d["calendar"]:
        todo += [f"{e['date'][5:]} {e['title']}" for e in d["calendar"][:3]]
    if d["produce"]["items"]:
        todo.append(f"손님 증정용 제철 농산물: {', '.join(map(str, d['produce']['items'][:3]))}")
    return {"headline": f"{profile.get('name') or '사장님'} 가게 오늘의 브리핑", "lines": lines[:4], "todo": todo[:4], "by": "규칙"}


def _llm_brief(profile: dict, d: dict) -> dict | None:
    from google.genai import types

    from agent import llm
    from agent.settings import load_settings
    facts = {"가게": {k: profile.get(k) for k in ("name", "biz", "bjd", "signature", "worries", "goal") if profile.get(k)},
             "이번주_손님예보": {"붐비는날": d["forecast"].get("busy"), "한산한날": d["forecast"].get("quiet")},
             "시즌": {k: d["season"].get(k) for k in ("month", "now", "next", "events_now", "events_next", "peak", "off")},
             **({"뜨는_품목": d["trend"]["items"]} if d["trend"]["rising"] else {"품목_흐름": f"뜨는 품목 없음(모두 전년보다 감소). 덜 줄어든 순: {', '.join(d['trend']['items'][:3])}"}),
             "제철_농산물": d["produce"]["items"], "다가오는_일정": d["calendar"],
             "매출_진단": "있음" if d["sales"]["ok"] else "가게 매출 미입력"}
    prompt = ("제주 소상공인 사장님에게 아침마다 보여 줄 「오늘의 브리핑」을 쓴다. 아래 자료만 쓰고 숫자를 지어내지 않는다. "
              "공손하고 쉬운 말, 기술 용어 · 툴 이름 금지. JSON 만: "
              '{"headline": "한 줄 제목(25자 이내)", "lines": ["핵심 요약 3~4줄, 각 60자 이내"], "todo": ["이번 주 할 일 2~4개, 각 40자 이내"], '
              '"ask": ["오늘 사장님이 AI 도우미에게 물어볼 만한 질문 4개, 사장님 말투(…알려 줘 · …해 줘), 각 30자 이내, 오늘 자료(손님 예보 · 행사 · 일정 · 업종)에 맞춰"]}\n\n자료: '
              + json.dumps(facts, ensure_ascii=False, default=str))
    s = load_settings()
    resp = llm.generate(
        s, prompt,
        types.GenerateContentConfig(response_mime_type="application/json", temperature=0.5,
                                           thinking_config=llm.thinking("low", s.model), http_options=types.HttpOptions(timeout=25_000)))
    out = json.loads(resp.text or "{}")
    if isinstance(out, dict) and isinstance(out.get("lines"), list) and out["lines"]:
        return {"headline": str(out.get("headline") or "오늘의 브리핑")[:40], "lines": [str(x)[:90] for x in out["lines"][:4]],
                "todo": [str(x)[:60] for x in (out.get("todo") or [])[:4]], "ask": [str(x)[:40] for x in (out.get("ask") or [])[:4]], "by": "에이전트"}
    return None


# 새벽 미리 만들기: 아래 _dawn_loop (매일 05:00 · 켜진 직후, 최근 이틀 안에 바뀐 가게 최대 10곳, 결과는 store_data 'home_brief' 에 저장)
def _auto_events(store_id: str, d: dict) -> int:
    """브리핑을 만들 때 우리 가게 일정 자동 추가: 앞으로 7일 중 손님이 붐빌 날 · 공휴일 (메모 포함).
    한 번 넣은 자동 일정은 기록해 두고(calendar_auto), 사장님이 지워도 다시 넣지 않는다."""
    import re
    import time as _t
    events, _ = page_db.get(store_id, "calendar")
    events = events if isinstance(events, list) else []
    done, _ = page_db.get(store_id, "calendar_auto")
    done = set(done if isinstance(done, list) else [])
    have = {(e.get("date"), re.sub(r"\s", "", e.get("title", ""))) for e in events}
    add = []
    for day in d.get("days") or []:
        date_ = str(day.get("date") or "")
        cands = []
        if day.get("outlook") == "more":
            cands.append(("손님 많을 듯", f"동네 방문객 예보: {day.get('headline', '')} · 재료는 {day.get('prep', '넉넉히')} 준비", "일정"))
        if day.get("holiday"):
            cands.append((f"공휴일 · {day['holiday']}", "공휴일이라 손님 흐름이 평소와 다를 수 있어요", "일정"))
        for title, memo, kind in cands:
            key = f"{date_}|{title}"
            if not re.match(r"\d{4}-\d{2}-\d{2}$", date_) or key in done or (date_, re.sub(r"\s", "", title)) in have:
                continue
            add.append({"id": f"auto{int(_t.time() * 1000)}{len(add)}", "date": date_, "title": title, "kind": kind, "memo": memo, "auto": True})
            done.add(key)
    if add:
        page_db.save(store_id, "calendar", events + add)
        page_db.save(store_id, "calendar_auto", sorted(done)[-200:])
    return len(add)


@router.get("/api/home/{store_id}/brief")
async def brief(store_id: str):
    if not store_db.valid_id(store_id):
        return JSONResponse({"ok": False, "error": "가게 키가 올바르지 않습니다."}, status_code=400)
    profile, _ = await asyncio.to_thread(store_db.get, store_id)
    profile = profile or {}
    if not profile.get("biz"):                          # 가게 등록 전: AI 를 부르지 않는다 (무료 한도 아끼기)
        return {"ok": False, "error": "가게를 등록하면 오늘의 브리핑을 만들어 드려요."}
    events, _ = await asyncio.to_thread(page_db.get, store_id, "calendar")
    mine = [e for e in (events or []) if not (isinstance(e, dict) and e.get("auto"))]   # 자동 일정은 키에서 뺀다 (새벽에 만든 것이 그대로 쓰이게)
    key = hashlib.sha1(json.dumps([store_id, date.today().isoformat(), profile, mine], ensure_ascii=False, default=str, sort_keys=True).encode()).hexdigest()
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < TTL:
        return {"ok": True, **hit[1], "cached": True}
    saved, _ = await asyncio.to_thread(page_db.get, store_id, "home_brief")   # 새벽에 미리 만든 것 (앱을 다시 켜도 남음)
    if isinstance(saved, dict) and saved.get("key") == key and isinstance(saved.get("brief"), dict):
        _cache[key] = (time.time(), saved["brief"])
        return {"ok": True, **saved["brief"], "cached": True}
    res = await _gather_shared(store_id, profile)
    d = await asyncio.to_thread(_data, store_id, profile, res)
    try:
        added = await asyncio.to_thread(_auto_events, store_id, d)       # 우리 가게 관련 일정 자동 추가 (손님 많을 날 · 공휴일)
    except Exception as e:  # noqa: BLE001
        log.warning("자동 일정 추가 실패: %s", e)
        added = 0
    try:
        b = await asyncio.wait_for(asyncio.to_thread(_llm_brief, profile, d), timeout=35) or _rule_brief(profile, d)
    except Exception as e:  # noqa: BLE001
        log.warning("브리핑 LLM 실패 → 규칙 문장: %s", type(e).__name__)
        b = _rule_brief(profile, d)
    if len(_cache) > 500:
        _cache.clear()
    b = {**b, "added_events": added}
    _cache[key] = (time.time(), b)
    await asyncio.to_thread(page_db.save, store_id, "home_brief", {"date": date.today().isoformat(), "key": key, "brief": b})
    return {"ok": True, **b}


# ── 새벽 미리 만들기: 매일 05:00(그리고 서버 · 앱이 켜진 직후 한 번) 최근 가게들의 오늘 브리핑을 만들어 둔다 ──
#  홈을 열면 「정리하고 있어요」 대기 없이 바로 뜬다. 앱이 꺼져 있던 날은 켜질 때 만든다.
#  공용 서버도 같은 방식이다 (가게 수만큼 LLM 을 부르므로 최근 이틀 · 10곳으로 제한).
DAWN_HOUR = 5


def _secs_until(hour: int) -> float:
    from datetime import datetime
    now = datetime.now()
    nxt = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if nxt <= now:
        nxt += timedelta(days=1)
    return (nxt - now).total_seconds()


async def _prewarm() -> None:
    # 무료 키라 하루 한도가 있다: 공용 서버는 최근 이틀 안에 쓴 가게 10곳까지만, 설치형 앱은 내 가게뿐
    ids = await asyncio.to_thread(store_db.recent_ids, 2, 10)
    for sid in ids:
        saved, _ = await asyncio.to_thread(page_db.get, sid, "home_brief")
        if isinstance(saved, dict) and saved.get("date") == date.today().isoformat():
            continue
        try:
            await brief(sid)
            log.info("새벽 브리핑 준비: %s…", sid[:6])
        except Exception as e:  # noqa: BLE001
            log.warning("새벽 브리핑 실패 %s…: %s", sid[:6], type(e).__name__)


async def _dawn_loop() -> None:
    await asyncio.sleep(60)
    while True:
        try:
            await _prewarm()
        except Exception:  # noqa: BLE001
            log.exception("새벽 브리핑")
        await asyncio.sleep(_secs_until(DAWN_HOUR))


@router.on_event("startup")
async def _start_dawn() -> None:
    asyncio.get_running_loop().create_task(_dawn_loop())


_wx: dict[tuple, tuple[float, dict | None]] = {}
WX_TTL = 3600
CITY = {"제주시": (33.4996, 126.5312), "서귀포시": (33.2541, 126.5600)}


def _today_weather(profile: dict) -> dict | None:
    """홈 맨 위 한 줄용 오늘 날씨: 기상청 단기예보를 가게 동네 좌표로 (지원 읍면동이 아니면 제주시 · 서귀포시 중심). 1시간 저장"""
    from tools import _forecast
    from tools import _visitor_data as vd
    where = f"{profile.get('bjd') or ''} {profile.get('address') or ''}"
    place = "서귀포시" if "서귀포" in where else "제주시"
    lat, lon = CITY[place]
    try:
        meta = vd.emd_meta()
        hit = meta[[bool(e) and str(e) in where for e in meta["emd"]]]
        if len(hit):
            r = hit.iloc[0]
            lat, lon, place = float(r["lat"]), float(r["lon"]), str(r["emd"])
    except Exception:
        pass
    key = (round(lat, 3), round(lon, 3), date.today().isoformat())
    hit = _wx.get(key)
    if hit and time.time() - hit[0] < WX_TTL:
        return hit[1]
    try:
        w = (_forecast.short_term_forecast(lat, lon) or {}).get(date.today())
    except Exception:
        log.exception("오늘 날씨")
        w = None
    out = {"place": place, "sky": w.get("sky"), "rain": w.get("rain"), "pop": w.get("pop"),
           "tmin": w.get("tmin"), "tmax": w.get("tmax")} if w else None
    _wx[key] = (time.time(), out)
    return out


@router.get("/api/home/{store_id}/today")
async def today(store_id: str):
    """홈 맨 위 한 줄: 오늘 날씨 (가벼움, 브리핑 · 툴 계산을 기다리지 않는다)"""
    if not store_db.valid_id(store_id):
        return JSONResponse({"ok": False}, status_code=400)
    profile, _ = await asyncio.to_thread(store_db.get, store_id)
    return {"ok": True, "weather": await asyncio.to_thread(_today_weather, profile or {})}
