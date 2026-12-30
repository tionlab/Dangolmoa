"""제휴 추천 핵심 (팀원이 만든 jeju_partnership_tool 을 앱 구조에 맞춰 옮기고 글을 한국어로 바꾼 것).

역할 나눔: 후보 이름 · 주소 · 좌표 · 출처는 CSV 에서만 가져오고(사실), 제휴 혜택 · 방문 순서는 제안일 뿐이다(건의, "확인 필요").
- 후보 거르기: 반경 · 지정 업종 · 반려 기록 · 좌표 범위 · 같은 이름 · 주소 중복 · 우리 가게 자신.
- 다른 업종만: 후보 CSV 의 분류 칸(sector_preliminary)이 우리 업종과 다를 때만 후보. 분류 칸이 비거나 모르는 값이면 뺀다 (이름으로 다시 추정하지 않음).
  후보 거르기 · 모델 출력 검증 · 규칙 제안 · 최종 결과 네 곳에서 모두 막는다.
- 제안 만들기: 모델(planner 콜백)이 후보 id 로만 고르면 검증 후 쓰고, 모델이 없거나 틀리면 규칙으로 만든다 (_partner_plan.py).
- 거리는 직선거리이고 영업 중인지는 모른다.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from tools import _partner_plan as plan_mod

CATEGORY_KO = {"experience": "체험", "souvenir": "기념품", "cafe": "카페", "dessert": "디저트", "restaurant": "식당", "unknown": "분류 미정"}
EXCLUDED_FEEDBACK = {"closed", "wrong_location"}
PATTERNS = [
    ("experience", ("체험", "농장", "공방", "클래스", "승마", "낚시")),
    ("souvenir", ("기념품", "소품", "선물", "특산", "굿즈")),
    ("cafe", ("카페", "까페", "커피", "로스터", "티룸")),
    ("dessert", ("망고", "아이스크림", "베이커리", "디저트", "빵", "케이크", "마카롱", "젤라또", "쿠키")),
    ("restaurant", ("식당", "국수", "우럭", "흑돼지", "해장국", "고기", "횟집", "한식", "중식", "일식", "양식", "분식", "치킨", "주점", "맛집", "음식", "밥")),
]
KOREAN_OF = {v: k for k, v in CATEGORY_KO.items()}


def category_of(text: str) -> str | None:
    """이름이나 업종 글에서 큰 분류를 알 수 있을 때만 돌려준다 (이름 추정이며 상품 사실이 아니다)"""
    s = (text or "").lower().replace(" ", "")
    if s in CATEGORY_KO:
        return s
    if s in KOREAN_OF:
        return KOREAN_OF[s]
    return next((code for code, words in PATTERNS if any(w in s for w in words)), None)


def sector_category(value: str) -> str | None:
    """후보 CSV 분류 칸 값 → 분류 코드. 정해진 값(카페 · 디저트 · 식당 · 기념품 · 체험)일 때만, 그 밖은 None (확인 불가)"""
    s = (value or "").strip()
    code = KOREAN_OF.get(s) or (s.lower() if s.lower() in CATEGORY_KO else None)
    return None if code in (None, "unknown") else code


def _norm_name(name: str) -> str:
    return re.sub(r"\([^)]*\)|\s", "", (name or "").lower())


def is_same_store(store_name: str, name: str) -> bool:
    a, b = _norm_name(store_name), _norm_name(name)
    return len(a) >= 2 and len(b) >= 2 and (a == b or a in b or b in a)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0088 * 2 * math.asin(min(1.0, math.sqrt(a)))


COLUMNS = ["candidate_id", "name_ko", "sector_preliminary", "road_address", "latitude", "longitude", "source_file", "source_csv_line",
           "candidate_status", "excluded"]


def build_candidates(source_csv: str | Path, output_csv: str | Path, area: str = "") -> dict:
    """VISIT JEJU 여행장소 CSV → 후보 CSV. 이름으로 큰 분류를 추정할 수 있는 곳만 남긴다 (영업 중인지는 보증하지 않는다)"""
    source, rows, seen, stat = Path(source_csv), [], {}, Counter()
    with source.open(encoding="utf-8-sig", newline="") as f:
        for line, row in enumerate(csv.DictReader(f), 2):
            stat["source_rows"] += 1
            name, road, jibun = (row.get(k, "").strip() for k in ("장소명", "도로명주소", "지번주소"))
            if area and area not in road and area not in jibun:
                stat["area_mismatch"] += 1
                continue
            category = category_of(name)
            if not category or name in {"카페", "커피", "식당", "디저트", "아이스크림", "말고기"}:
                stat["unclassified"] += 1
                continue
            try:
                lat, lon = float(row["위도"]), float(row["경도"])
                if not (name and road and 33.0 <= lat <= 33.7 and 126.0 <= lon <= 127.1):
                    raise ValueError
            except (ValueError, KeyError):
                stat["invalid"] += 1
                continue
            if jibun and (("제주시" in road and "서귀포시" in jibun) or ("서귀포시" in road and "제주시" in jibun)):
                stat["invalid"] += 1
                continue
            norm = re.sub(r"\([^)]*\)", "", name).replace(" ", "")
            norm = re.sub(r"(?:제주)?[가-힣]{2,4}점$", "", norm)                 # 지점 이름 꼬리
            if any(haversine_km(lat, lon, a, b) <= 3 for a, b in seen.get(norm, [])):
                stat["duplicate"] += 1
                continue
            seen.setdefault(norm, []).append((lat, lon))
            rows.append({"candidate_id": "VJ-" + hashlib.sha1(f"{name}|{road}".encode()).hexdigest()[:10], "name_ko": name,
                         "sector_preliminary": CATEGORY_KO[category], "road_address": road, "latitude": lat, "longitude": lon,
                         "source_file": source.name, "source_csv_line": line, "candidate_status": "후보 (영업 여부 모름)", "excluded": False})
    out = Path(output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return {**stat, "candidates_written": len(rows), "output": str(out)}


def read_candidates(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = {"candidate_id", "name_ko", "road_address", "latitude", "longitude"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"후보 CSV 에 없는 칸: {', '.join(sorted(missing))}")
        return list(reader)


def load_feedback(path: str | Path | None) -> dict[str, str]:
    if not path or not Path(path).exists():
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: v.get("status", "") for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def record_feedback(candidate_id: str, status: str, path: str | Path, note: str = "") -> dict:
    """반려 기록. closed(폐업) · wrong_location(위치 오류)은 다음부터 빼고, declined 는 기록만, reopen 은 취소"""
    if status not in {"closed", "wrong_location", "declined", "reopen"}:
        raise ValueError("상태는 closed · wrong_location · declined · reopen 중 하나")
    target = Path(path)
    data = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    if status == "reopen":
        data.pop(candidate_id, None)
    else:
        data[candidate_id] = {"status": status, "note": note[:200]}
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(target)
    return data.get(candidate_id, {"status": "reopen"})


def _candidate(row: dict[str, str], category: str, distance: float) -> dict[str, Any]:
    """이름 · 위치 · 출처는 이 함수만 채운다 (모델이 바꿀 수 없다)"""
    return {"candidate_id": row["candidate_id"], "partner_name": row["name_ko"], "partner_category": category,
            "road_address": row["road_address"], "latitude": float(row["latitude"]), "longitude": float(row["longitude"]),
            "straight_line_km": round(distance, 2), "candidate_status": row.get("candidate_status") or "후보 (영업 여부 모름)",
            "source": {"file": row.get("source_file", ""), "csv_line": row.get("source_csv_line", "")}}


def shortlist(store: dict, rows: list[dict[str, str]], feedback: dict[str, str], radius: float, target: set[str], limit: int, store_cat: str):
    """(후보 목록, 걸러진 사유 개수, 조건에 맞는 전체 수). store_cat 과 같은 분류 · 분류를 모르는 곳은 넣지 않는다"""
    ids = Counter(r["candidate_id"] for r in rows)
    rej, seen, eligible = Counter(), set(), []
    for row in rows:
        if not row["candidate_id"].strip() or ids[row["candidate_id"]] != 1:
            rej["invalid"] += 1
            continue
        if str(row.get("excluded", "")).lower() in {"true", "1", "yes"} or feedback.get(row["candidate_id"]) in EXCLUDED_FEEDBACK:
            rej["excluded"] += 1
            continue
        key = (row["name_ko"].strip().lower(), row["road_address"].strip().lower())
        if key in seen:
            continue
        seen.add(key)
        if store.get("name") and is_same_store(store["name"], row["name_ko"]):
            rej["self"] += 1
            continue
        cat = sector_category(row.get("sector_preliminary", ""))
        if not cat:
            rej["unclassified"] += 1
            continue
        if cat == store_cat:
            rej["same_category"] += 1
            continue
        if target and cat not in target:
            rej["other_category"] += 1
            continue
        try:
            lat, lon = float(row["latitude"]), float(row["longitude"])
            if not (math.isfinite(lat) and math.isfinite(lon) and 33.0 <= lat <= 33.7 and 126.0 <= lon <= 127.1 and row["road_address"].strip()):
                raise ValueError
        except ValueError:
            rej["invalid"] += 1
            continue
        dist = haversine_km(store["latitude"], store["longitude"], lat, lon)
        if dist > radius:
            rej["outside_radius"] += 1
            continue
        eligible.append((row, cat, dist))
    eligible.sort(key=lambda t: (t[2], t[0]["candidate_id"]))
    return [_candidate(r, c, d) for r, c, d in eligible[:limit]], dict(rej), len(eligible)


def recommend(store: dict, goal: str, rows: list[dict[str, str]], *, feedback: dict[str, str], radius: float = 3, days: int = 7,
              max_results: int = 3, candidate_limit: int = 25, target: set[str] | None = None, planner=None) -> dict[str, Any]:
    """제휴 후보와 제안. planner(payload) → JSON 글 또는 dict (없거나 틀리면 규칙으로 대신). 우리 업종을 모르면 ValueError"""
    store_cat = category_of(str(store["category"]))
    if store_cat in (None, "unknown"):
        raise ValueError("우리 업종 분류를 알 수 없음")
    candidates, rejected, eligible = shortlist(store, rows, feedback, radius, target or set(), candidate_limit, store_cat)
    by_id = {c["candidate_id"]: c for c in candidates}
    generation, reason = "rule_fallback", "no_planner" if planner is None else "no_candidates"

    def render(plan):
        return [plan_mod.proposal(by_id[p["candidate_id"]], p, store_cat, goal, days) for p in plan]

    proposals = render(plan_mod.rule_plan(candidates, store_cat, max_results))
    if planner is not None and candidates:
        try:
            payload = plan_mod.payload({**store, "category": CATEGORY_KO[store_cat]}, goal, candidates, days, max_results)
            raw = planner(json.loads(json.dumps(payload, ensure_ascii=False)))
            proposals = render(plan_mod.validate(raw, candidates, max_results, store_cat))
            generation, reason = "model", None
        except Exception as exc:  # noqa: BLE001 (공급자 오류 글에 키 · 프롬프트가 섞일 수 있어 내용은 내보내지 않는다)
            reason = "invalid_model_output" if isinstance(exc, ValueError) else "planner_error"
    proposals = [p for p in proposals if p["partner_category"] != store_cat]      # 마지막 안전장치
    return {"candidates": candidates, "proposals": proposals, "eligible": eligible, "rejected": rejected,
            "generation": generation, "fallback_reason": reason, "source_rows": len(rows), "store_category": store_cat}
