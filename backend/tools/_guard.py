"""데이터 가드 (A3) — 센터 데이터 보호용 공용 함수.

규칙
  1) 센터 원본·조회 결과의 '수치'는 LLM(외부 모델)에게 보내지 않는다 → ToolResult.llm 에는 라벨만.
  2) 화면(ui)·리포트에 낼 집계표는 10 미만 칸을 가리고(마스킹), 필요하면 상위 단위로 다시 묶는다.
  3) 합계에서 빼서 작은 값을 역산할 수 있으면 그 표도 가린다.
"""
from __future__ import annotations

import math

K_MIN = 10   # 센터 반출 기준: 10 미만 값 금지


def mask_small(value, k: int = K_MIN):
    """10 미만이면 '<10' 으로 가린다."""
    try:
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return None
        return "<10" if float(value) < k else value
    except (TypeError, ValueError):
        return value


def level(x: float, low: float, high: float, labels=("낮음", "보통", "높음")) -> str:
    """수치 → 수준 라벨 (LLM 에는 이 라벨만 보낸다)."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "알 수 없음"
    return labels[0] if x < low else labels[2] if x > high else labels[1]


def growth_label(pct: float | None) -> str:
    if pct is None or (isinstance(pct, float) and math.isnan(pct)):
        return "비교 불가"
    if pct >= 20:
        return "급상승"
    if pct >= 5:
        return "상승"
    if pct > -5:
        return "보합"
    if pct > -20:
        return "하락"
    return "급하락"


# ── 자동 보호 (A3): 센터 CSV 가 있는 PC 에서는 모든 도메인 툴 결과에 한 번 더 건다 (툴이 깜빡해도 막히게) ──
import re as _re

_NUM = _re.compile(r"(?<![\d.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{3,}(?:\.\d+)?)(?![\d])")
_DATE = _re.compile(r"^(19|20)\d{2}((0[1-9]|1[0-2])((0[1-9]|[12]\d|3[01]))?)?$")   # 연도 · 연월 · 연월일은 수치가 아님
COUNT_COL = _re.compile(r"수$|건수|인구|점포|매장|이용자|표본|명\)?$|곳\)?$|인원")
HIDDEN = "(화면 참고)"


def _keep(m: _re.Match) -> bool:
    """날짜 · 순위('7위') · 순위의 모수('/ 73곳')는 수치가 아니라 둔다"""
    num, s, a, b = m.group(0), m.string, m.start(), m.end()
    if _DATE.match(num.replace(",", "")):
        return True
    return s[b:b + 1] == "위" or _re.search(r"/\s*$", s[max(0, a - 3):a]) is not None


def _scrub_text(s: str) -> str:
    return _NUM.sub(lambda m: m.group(0) if _keep(m) else HIDDEN, s)


def scrub_llm(obj):
    """LLM 에 갈 값에서 100 이상 수치(숫자 · 글자 속 숫자)를 지운다. 작은 수 · 날짜 · 순위(7위 / 73곳)는 둔다."""
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, (int, float)):
        return obj if abs(obj) < 100 else HIDDEN
    if isinstance(obj, str):
        return _scrub_text(obj)
    if isinstance(obj, dict):
        return {k: scrub_llm(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [scrub_llm(v) for v in obj]
    return obj


def _as_int(cell):
    try:
        s = str(cell).replace(",", "").strip()
        return int(s) if s.lstrip("-").isdigit() else None
    except (TypeError, ValueError):
        return None


def mask_table(block: dict) -> dict:
    """표 칸 중 개수 열(○○수 · 인구 · 점포 · 이용자 · 표본 · 명 · 곳)의 1~9 를 '<10' 으로 가리고,
    합계 행이 있는 열에서 가린 칸이 하나뿐이면 다음으로 작은 칸도 가린다 (합계에서 빼서 역산하는 것을 막음)."""
    cols, rows = block.get("columns") or [], [list(r) for r in block.get("rows") or []]
    has_total = any(str(r[0]).strip() in ("합계", "전체", "계", "총계") for r in rows if r)
    for j, name in enumerate(cols):
        if j == 0 or not COUNT_COL.search(str(name)):
            continue
        hit = [i for i, r in enumerate(rows) if j < len(r) and (v := _as_int(r[j])) is not None and 0 < v < K_MIN]
        for i in hit:
            rows[i][j] = "<10"
        if has_total and len(hit) == 1:
            rest = [(v, i) for i, r in enumerate(rows) if i not in hit and j < len(r) and str(r[0]).strip() not in ("합계", "전체", "계", "총계")
                    and (v := _as_int(r[j])) is not None and v > 0]
            if rest:
                rows[min(rest)[1]][j] = "가림"
    return {**block, "rows": rows}


def mask_ui(ui):
    """화면 결과 안의 모든 표에 mask_table 을 건다 (report 의 blocks 포함)."""
    if isinstance(ui, dict):
        if ui.get("kind") == "table":
            return mask_table(ui)
        return {k: (mask_ui(v) if k == "blocks" or isinstance(v, (dict, list)) else v) for k, v in ui.items()}
    if isinstance(ui, list):
        return [mask_ui(v) for v in ui]
    return ui
