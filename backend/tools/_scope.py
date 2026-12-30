"""분석 단위 · 기간 공용 함수.

규칙 (기획서): 표본이 부족하면 법정동 → 권역 → 제주 전체 순으로 분석 단위를 자동으로 넓히고, 그 사실을 화면에 표시한다.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Callable

import pandas as pd

from tools import _datasets


class ToolInputError(ValueError):
    """입력이 맞지 않을 때. options 에 고를 수 있는 값을 담는다."""

    def __init__(self, message: str, options: list | None = None):
        super().__init__(message)
        self.options = options or []


@lru_cache(maxsize=None)
def region_map() -> dict[str, tuple[str, str]]:
    """법정동 → (권역, 시군구). 허브 상가(상권) 정보로 만든 기준표(73개 법정동)가 있으면 그것을, 없으면 카드 자료에서."""
    reg = _datasets.bjd_region()
    if reg is not None and not reg.empty:
        return {r.bjd: (r.dstrct_se, r.city) for r in reg.itertuples()}
    df = _datasets.card_usage_emd()[["bjd", "dstrct_se", "city"]].drop_duplicates()
    return {r.bjd: (r.dstrct_se, r.city) for r in df.itertuples() if r.bjd != "제주 전체"}


def bjd_list() -> list[str]:
    return sorted(region_map())


def find_bjd(name: str) -> str:
    """사장님이 적은 동네 이름 → 데이터의 법정동 이름. 비어 있으면 '' (제주 전체)"""
    q = (name or "").strip().replace(" ", "")
    if not q or q in ("제주", "제주도", "제주전체", "전체"):
        return ""
    names = bjd_list()
    for n in names:
        if n == q:
            return n
    for n in names:
        stem = n.rstrip("동읍면리")
        if q in n or n in q or (len(stem) >= 2 and stem in q):
            return n
    raise ToolInputError(f"'{name}' 은(는) 데이터에 없는 동네입니다.", names)


def split_months(df: pd.DataFrame, n: int = 12, col: str = "base_year_month") -> tuple[list[str], list[str]]:
    """(최근 n개월, 그 직전 n개월). 직전 기간이 모자라면 빈 목록"""
    months = sorted(df[col].dropna().unique())
    recent = months[-n:]
    prev = months[-2 * n:-n] if len(months) >= 2 * n else []
    return recent, prev


def period_text(months: list[str]) -> str:
    if not months:
        return "-"
    return str(months[0]) if months[0] == months[-1] else f"{months[0]}~{months[-1]}"


def widen(df: pd.DataFrame, bjd: str, enough: Callable[[pd.DataFrame], bool], bjd_col: str = "bjd"):
    """bjd 로 걸러 보고 표본이 부족하면 권역 → 제주 전체로 넓힌다.

    반환: (걸러진 DataFrame, 단위 이름, 넓힌 단계 0·1·2)
    """
    if not bjd:
        return df, "제주 전체", 0
    regions = region_map()
    sub = df[df[bjd_col] == bjd]
    if not sub.empty and enough(sub):
        return sub, bjd, 0
    dst = regions.get(bjd, ("", ""))[0]
    if dst:
        members = [b for b, (d, _) in regions.items() if d == dst]
        sub = df[df[bjd_col].isin(members)]
        if len(members) > 1 and not sub.empty and enough(sub):
            return sub, f"{dst} 권역", 1
    return df, "제주 전체", 2


def widen_note(bjd: str, unit: str, step: int, what: str) -> str | None:
    if step == 0 or not bjd:
        return None
    return f"{bjd}의 {what} 표본이 부족해 분석 단위를 '{unit}'(으)로 넓혔습니다."


def pct_change(cur: float, prev: float) -> float | None:
    if not prev or prev <= 0:
        return None
    return (cur / prev - 1) * 100
