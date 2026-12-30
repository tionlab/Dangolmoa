"""허브 공개 데이터 2부 읽기 (11/18 추가분). 만드는 법: data/hub/build_extra.py → data/public/*_hub.csv

센터에 같은 자료가 없는 공개 자료라 센터 CSV 우선 규칙이 없다. 파일이 없으면 빈 표를 돌려 툴이 그 부분을 건너뛴다.
"""
from __future__ import annotations

from functools import lru_cache

import pandas as pd

from tools._datasets import DATA_DIR

PUBLIC = DATA_DIR / "public"


def _load(name: str, numeric: tuple = (), text: tuple = ()) -> pd.DataFrame:
    p = PUBLIC / f"{name}.csv"
    if not p.exists():
        df = pd.DataFrame()
        df.attrs["source"] = "none"
        return df
    df = pd.read_csv(p, dtype={c: str for c in text}, na_values=["NA"])
    for c in numeric:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
    df.attrs["source"] = "public"
    return df


@lru_cache(maxsize=None)
def card_local() -> pd.DataFrame:
    """매쉬업 주제1 (허브 746): 월 × 법정동 × 업종 × 이용자 구분 카드 매출, 2017.01~2021.05"""
    return _load("card_local_hub", ("use_amt",), ("base_year_month", "bjd", "biz_cd", "biz_nm", "user_type", "tour_type"))


@lru_cache(maxsize=None)
def card_local_age() -> pd.DataFrame:
    """매쉬업 주제1 (허브 746): 2019년 법정동 × 업종 × 연령대 개인 카드 매출"""
    return _load("card_local_age_hub", ("use_amt",), ("bjd", "biz_nm", "age"))


@lru_cache(maxsize=None)
def air_jeju() -> pd.DataFrame:
    """국내 공항별 운항 통계(이용자) (허브 787): 제주공항 월별 도착 · 출발"""
    return _load("air_jeju_hub", ("arrive", "depart"), ("ym",))


@lru_cache(maxsize=None)
def visit_purpose() -> pd.DataFrame:
    """방문목적별 입도객 현황 (허브 580): 월 × 목적"""
    return _load("visit_purpose_hub", ("visitors",), ("ym", "purpose"))


@lru_cache(maxsize=None)
def visit_nation() -> pd.DataFrame:
    """국가별 입도객 현황 (허브 582): 월 × 국적 (외국인)"""
    return _load("visit_nation_hub", ("visitors",), ("ym", "nation"))


@lru_cache(maxsize=None)
def events() -> pd.DataFrame:
    """제주 주요 행사 (VISIT JEJU 축제행사): 이름 · 시작 · 끝 · 시작 월 · 최근 개최 해"""
    return _load("events_hub", ("month", "year"), ("name", "full_name", "start", "end", "host"))


@lru_cache(maxsize=None)
def visit_pop_trend() -> pd.DataFrame:
    """제주도 방문 내국인 유동인구 추이 (허브 520): 월 × 성별 × 연령 × 시간대 (제주 전체)"""
    return _load("visit_pop_trend_hub", ("visit_pop",), ("ym", "sex", "age", "time"))


@lru_cache(maxsize=None)
def foreign_visit() -> pd.DataFrame:
    """제주도 단기체류 방문 외국인 유동인구 추이 (허브 527): 월 × 국적 × 읍면동 (시간대 합)"""
    return _load("foreign_visit_hub", ("visit_pop",), ("ym", "nation", "emd"))


@lru_cache(maxsize=None)
def food_sex() -> pd.DataFrame:
    """업종별 성별 외식업 이용 정보 (허브 1047): 월 × 중분류 × 소분류 × 성별"""
    return _load("food_sex_hub", ("user_cnt", "use_cnt", "use_amt"), ("ym", "biz_mid_nm", "biz_small_nm", "sex"))


@lru_cache(maxsize=None)
def mz_words() -> pd.DataFrame:
    """MZ 세대 제주 여행 소셜 · 검색 연관어 (허브 879): 채널 × 대상 × 코로나 전후 × 순위"""
    return _load("mz_words_hub", ("rank", "count"), ("channel", "target", "period", "word"))


def month_index(values: pd.Series) -> dict[int, float]:
    """월(yyyymm) 값 → 1~12월 평균을 연 평균 1 로 맞춘 지수"""
    if values.empty:
        return {}
    by = values.groupby(values.index.astype(str).str[4:6].astype(int)).mean()
    mean = by.mean()
    return {int(m): float(v / mean) for m, v in by.items()} if mean else {}


def emd_of(bjd: str) -> str | None:
    """법정동 → 행정동 (외국인 유동인구 · 지역별 소비가 행정동 단위)"""
    p = PUBLIC / "bjd_region.csv"
    if not bjd or not p.exists():
        return None
    reg = pd.read_csv(p, dtype=str)
    hit = reg.loc[reg["bjd"] == bjd, "emd"]
    return hit.iloc[0] if len(hit) else None
