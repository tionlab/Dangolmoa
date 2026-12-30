"""D2 방문객 예측 전용 데이터 읽기 (유동인구 · 날씨 · 읍면동 기준표).

읽는 순서: data/center (센터 CSV) → data/public (허브 · 기상청 공개) → data/dummy (가상).
반환 DataFrame 의 attrs 에 is_dummy / source / dataset 을 남긴다.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data"

# (폴더, 파일명, 데이터명) — 앞에 있을수록 우선
VISITOR_SOURCES = [
    ("center", "emd_pop_v02.csv", "내국인 유동인구(읍면동)_v02 [제주빅데이터센터]"),
    ("public", "hub_583_emd_pop.csv", "읍면동 단위 내국인 유동인구 [제주데이터허브 API 583]"),
    ("dummy", "emd_pop_dummy.csv", "읍면동 유동인구 [더미]"),
]
# 4번째 값: 관측소 이름을 emd_meta 의 어느 열에서 가져올지 (observatory = 동네 AWS, asos = 기상청 ASOS)
WEATHER_SOURCES = [
    ("center", "weather_daily.csv", "일일 날씨 [제주빅데이터센터]", "observatory"),
    ("public", "kma_asos_daily.csv", "기상청 ASOS 일자료 [공공데이터포털 15059093]", "asos"),
    ("public", "hub_579_weather.csv", "일별 기상 정보 [제주데이터허브 API 579]", "observatory"),
    ("dummy", "weather_dummy.csv", "일별 기상 [더미]", "observatory"),
]


def _first_existing(sources: list[tuple]) -> tuple:
    for folder, fname, label, *rest in sources:
        p = DATA / folder / fname
        if p.exists():
            return (p, folder, label, *rest)
    raise FileNotFoundError(f"데이터 파일 없음: {[s[1] for s in sources]}")


def _tag(df: pd.DataFrame, folder: str, label: str) -> pd.DataFrame:
    df.attrs.update(is_dummy=(folder == "dummy"), source=folder, dataset=label)
    return df


@lru_cache(maxsize=None)
def emd_meta() -> pd.DataFrame:
    """지원 읍면동 → 시 · 동네 관측소 · ASOS 관측소 · 좌표"""
    return pd.read_csv(DATA / "meta" / "emd_meta.csv")


def resolve_emd(name: str) -> str | None:
    """읍면동 또는 법정동 이름 → 지원하는 읍면동. 못 찾으면 None. (예: 대포동 → 중문동)"""
    name = (name or "").strip()
    supported = set(emd_meta()["emd"])
    if name in supported:
        return name
    region = DATA / "public" / "bjd_region.csv"
    if region.exists():
        df = pd.read_csv(region)
        hit = df.loc[df["bjd"] == name, "emd"]
        if len(hit) and hit.iloc[0] in supported:
            return hit.iloc[0]
    return None


@lru_cache(maxsize=32)
def _visitors_raw() -> tuple[pd.DataFrame, str, str]:
    path, folder, label = _first_existing(VISITOR_SOURCES)
    raw = pd.read_csv(path, dtype={"baseDate": str}, usecols=["baseDate", "emd", "visitPop"])
    return raw, folder, label


def emd_daily_visitors(emd: str) -> pd.DataFrame:
    """읍면동 일별 방문인구 합계 → columns [date, visit]."""
    raw, folder, label = _visitors_raw()
    raw = raw[raw["emd"] == emd]
    df = (raw.groupby("baseDate", as_index=False)["visitPop"].sum()
             .rename(columns={"baseDate": "date", "visitPop": "visit"}))
    df["date"] = pd.to_datetime(df["date"], format="%Y%m%d")
    return _tag(df.sort_values("date").reset_index(drop=True), folder, label)


def weather_daily(stations) -> pd.DataFrame:
    """관측소 일별 날씨 → columns [date, tavg, rain]. stations: emd_meta 한 행 (observatory, asos 열)."""
    path, folder, label, name_col = _first_existing(WEATHER_SOURCES)
    station = stations[name_col]
    raw = pd.read_csv(path, dtype={"baseDate": str})
    raw = raw[raw["observatoryName"] == station]
    df = raw.rename(columns={"baseDate": "date", "averageTemperature": "tavg", "dailyRainfall": "rain"})
    df["date"] = pd.to_datetime(df["date"], format="%Y%m%d")
    df = _tag(df[["date", "tavg", "rain"]].sort_values("date").reset_index(drop=True), folder, label)
    df.attrs["station"] = station
    return df
