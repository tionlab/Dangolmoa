"""데이터 읽기 공용 함수. 툴들은 여기서 데이터를 가져다 씁니다.

데이터 위치 (backend/data/)
  meta/    센터 데이터 명세서(공개 자료) 등 메타정보
  dummy/   센터 명세서 스키마를 그대로 따른 가상 데이터  ← 개발·시연용
  public/  제주데이터허브 공개 데이터 (출처·전처리 내용을 README 에 기록)
  center/  (센터 PC 에서만) 센터 CSV — 저장소에 절대 넣지 않음. 바탕화면 · 다운로드 · '요청파일' 의 Results_*.csv 도 tools/_center.py 가 자동으로 찾음

센터 CSV 형식 (게시판 공식 답변): UTF-8, 쉼표 구분, 모든 값 큰따옴표, 결측값 NA,
파일명 Results_YYYYMMDD_HHMMSS.csv, 파티션 컬럼(pt_year, pt_month) 미포함.
"""
from __future__ import annotations

import json
from functools import lru_cache, wraps
from pathlib import Path

import pandas as pd

from tools import _center

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _center_cached(fn):
    """lru_cache 와 같되, 센터 PC 에서 센터 CSV 가 새로 생기거나 바뀌면 캐시를 비운다 (_center.signature)."""
    cached, seen = lru_cache(maxsize=None)(fn), [None]

    @wraps(fn)
    def wrapper():
        sig = _center.signature()
        if sig != seen[0]:
            cached.cache_clear()
            seen[0] = sig
        return cached()
    wrapper.cache_clear = cached.cache_clear
    return wrapper


@lru_cache(maxsize=None)
def center_spec() -> list[dict]:
    """제주빅데이터센터 데이터 명세서 (공개 자료, JSON 변환본)."""
    return json.loads((DATA_DIR / "meta" / "center_spec.json").read_text(encoding="utf-8"))


@_center_cached
def card_usage_emd() -> pd.DataFrame:
    """카드 이용 현황(읍면동)_v02 — 센터 CSV → 허브 공개 정리본(제주 전체 단위) → 더미 순으로 읽는다.

    반환 컬럼: base_year_month, dstrct_se, city, area_type, bjd, biz_cd, biz_nm,
              user_type, tour_type, age, sex, user_cnt, use_cnt, use_amt  (+ attrs: is_dummy, source)
    허브 공개판은 법정동 · 연령이 없어 bjd = "제주 전체", age = NA 다.
    """
    return _read("card_usage_emd_v02", ("user_cnt", "use_cnt", "use_amt"))


# 사장님 말 → 업종명(42개 업종) 연결. 툴에서 업종으로 거를 때 사용: df["biz_nm"].str.contains(biz_pattern(q))
BIZ_ALIASES = {
    "카페": "음료", "커피": "음료", "디저트": "빵|음료", "빵": "빵", "베이커리": "빵", "제과": "빵",
    "식당": "음식점", "밥집": "한식", "고깃집": "한식", "횟집": "일식|한식", "양식": "서양식", "레스토랑": "서양식|음식점",
    "숙박": "호텔|여관|콘도", "펜션": "여관|콘도", "렌터카": "자동차 임대", "렌트카": "자동차 임대",
    "기념품": "관광 민예품|선물", "편의점": "편의점", "마트": "슈퍼마켓|종합 소매", "술집": "주점", "주점": "주점",
}


def biz_pattern(query: str) -> str:
    q = (query or "").strip()
    for key, pat in BIZ_ALIASES.items():
        if key in q:
            return pat
    return q


# ═════════════════════════════════════════════════════════════════
#  점포관리(B) · 상품개발(C) 툴이 쓰는 데이터
#  읽는 순서: public/ (허브 공개 정리본, data/hub/build_public.py) → 센터 CSV (센터 PC, 공개데이터에 없는 항목만) → dummy/
#  public/_HUB_READY 가 있으면 "공개 데이터 모드": 센터 · 허브 어디에도 없는 자료는 더미 대신 빈 표를 돌려
#  툴이 그 부분을 건너뛰게 한다 (실데이터와 가상 데이터를 섞지 않는다).
#  반환 DataFrame 의 attrs: is_dummy(가상 여부) · source('center' | 'public' | 'dummy' | 'none')
# ═════════════════════════════════════════════════════════════════
HUB_READY = DATA_DIR / "public" / "_HUB_READY"


def _read(key: str, numeric: tuple = (), where: str | None = None) -> pd.DataFrame:  # noqa: ARG001 (where: 예전 호출 호환)
    df, source = None, "dummy"
    # 공개데이터를 먼저 쓰고, 공개데이터에 없는 항목(반출이 필요한 자료)만 센터 CSV 로 채운다 (센터 PC 에서만, _center.mode)
    files = sorted((DATA_DIR / "public").glob(f"{key}*.csv"))
    if files:
        df = pd.concat([pd.read_csv(p, dtype=str, na_values=["NA"]) for p in files], ignore_index=True)
        source = "public"
    else:
        center_files = _center.files(key)   # 센터 PC: data/center · 바탕화면 · 다운로드 · '요청파일' 에서 자동으로 찾음
        if center_files:
            df, source = _center.read(center_files), "center"
    if df is None:
        dummy_path = DATA_DIR / "dummy" / f"{key}_dummy.csv"
        if HUB_READY.exists():
            cols = pd.read_csv(dummy_path, nrows=0).columns if dummy_path.exists() else []
            df, source = pd.DataFrame({c: pd.Series(dtype=str) for c in cols}), "none"
        else:
            df = pd.read_csv(dummy_path, dtype=str)
    for col in numeric:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    if "base_year_month" in df.columns:
        df["base_year_month"] = df["base_year_month"].astype(str).str[:6]
    df.attrs["is_dummy"] = source == "dummy"
    df.attrs["source"] = source
    return df


def from_hub(df: pd.DataFrame) -> bool:
    """허브 공개 정리본에서 읽었는지"""
    return df.attrs.get("source") == "public"


def missing(df: pd.DataFrame) -> bool:
    """공개 데이터 모드에서 이 자료가 없어 빈 표인지"""
    return df.attrs.get("source") == "none"


@lru_cache(maxsize=None)
def bjd_region() -> pd.DataFrame | None:
    """법정동 → 행정동 · 시 · 권역 기준표 (허브 상가(상권) 정보로 만든 것). 없으면 None"""
    p = DATA_DIR / "public" / "bjd_region.csv"
    return pd.read_csv(p, dtype=str) if p.exists() else None


@lru_cache(maxsize=None)
def store_bjd() -> pd.DataFrame:
    """법정동 × 업종 점포 수 (상가(상권) 정보 스냅샷). 없으면 빈 표"""
    p = DATA_DIR / "public" / "store_bjd.csv"
    if not p.exists():
        return pd.DataFrame({"bjd": pd.Series(dtype=str), "biz_nm": pd.Series(dtype=str), "store_cnt": pd.Series(dtype=float)})
    df = pd.read_csv(p, dtype={"bjd": str, "biz_nm": str})
    df["store_cnt"] = pd.to_numeric(df["store_cnt"], errors="coerce").fillna(0)
    return df


@lru_cache(maxsize=None)
def region_spend() -> pd.DataFrame | None:
    """관광빅데이터플랫폼 「제주 지역별 소비」 (BC카드 개인) 정리본: 월 × 행정동 × 관광객 구분 × 대분류 업종 소비금액.
    public/ijto_region_spend.csv (팀 수집본). 없으면 None"""
    p = DATA_DIR / "public" / "ijto_region_spend.csv"
    if not p.exists():
        return None
    df = pd.read_csv(p, dtype={"ym": str, "emd": str, "tour_gb": str, "industry": str})
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0)
    return df


def spend_industry(biz_cd: str) -> str:
    """카드 업종코드 → 지역별 소비 자료의 대분류 업종"""
    c = str(biz_cd or "")
    return ("음식점업" if c.startswith("I56") else "소매업" if c.startswith("G47") else "숙박업" if c.startswith("I55")
            else "예술스포츠여가업" if c.startswith("R91") else "기타서비스업")


def area_card(df: pd.DataFrame) -> bool:
    """카드 자료에 법정동 단위 값이 있는지 (허브 공개판은 제주 전체 단위라 False)"""
    return bool(set(df["bjd"].dropna().unique()) - {"제주 전체"})


_CNT = ("user_cnt", "use_cnt", "use_amt")


@_center_cached
def card_usage_week() -> pd.DataFrame:
    """카드 이용 현황(요일별)_v02 (센터 1-12). week: 월요일~일요일, 공휴일"""
    return _read("card_usage_week_v02", _CNT)


@_center_cached
def card_usage_time() -> pd.DataFrame:
    """카드 이용 현황(시간대)_v02 (센터 1-14). time: 오전, 점심, 오후, 저녁, 밤"""
    return _read("card_usage_time_v02", _CNT)


@_center_cached
def card_usage_grid() -> pd.DataFrame:
    """카드 이용 현황(500m격자) (센터 1-10)."""
    return _read("card_usage_grid500", _CNT)


@_center_cached
def store_count() -> pd.DataFrame:
    """제주도 내 업종별 매장 수 (센터 1-17). 시군구 단위."""
    return _read("store_count", ("store_cnt",))


@_center_cached
def pos_usage_emd() -> pd.DataFrame:
    """외식업 포스 이용 현황(읍면동) (센터 1-19). sale_amt 총매출액, store_cnt 표본수, use_cnt 이용건수"""
    return _read("pos_usage_emd", ("sale_amt", "store_cnt", "use_cnt"))


@_center_cached
def pos_menu_emd() -> pd.DataFrame:
    """외식업 포스 메뉴 이용 현황(읍면동) (센터 1-24). 점포당 매출액 · 판매건수 · 판매단가"""
    return _read("pos_menu_emd", ("store_sale_amt", "store_sale_cnt", "unit_price"))


@_center_cached
def pos_menu_sub() -> pd.DataFrame:
    """외식업 포스 메뉴 매출(세분류) (센터 1-29). 제주 전체 메뉴별 총매출액 · 표본수 · 이용건수 · 판매단가"""
    return _read("pos_menu_sub", ("menu_sub_sale_amt", "menu_sub_store_cnt", "menu_sub_use_cnt", "menu_sub_unit_price"))


@_center_cached
def online_card_biz() -> pd.DataFrame:
    """온라인 카드 이용 현황(제주기업) (센터 1-31)."""
    return _read("online_card_jeju_biz", ("user_count", "usage_count", "usage_amount"))


@_center_cached
def float_pop_emd() -> pd.DataFrame:
    """내국인 유동인구(읍면동)_v02 (센터 4-11 · 허브 공개 API 와 같은 자료). 행정동 × 일 × 시간"""
    return _read("float_pop_emd_v02", ("resd_pop_cnt", "work_pop_cnt", "visit_pop_cnt"))


@lru_cache(maxsize=None)
def bsi() -> pd.DataFrame:
    """소상공인 경기동향(BSI) 정리본 (허브 공개). biz_group, bsi_now 체감, bsi_next 전망"""
    return _read("bsi", ("bsi_now", "bsi_next"))


@lru_cache(maxsize=None)
def biz_open_close() -> pd.DataFrame:
    """상가(상권) 정보 · 인허가 개폐업 정리본 (허브 공개). 연도 × 법정동 × 업종의 개업 · 폐업 · 영업 점포 수"""
    return _read("biz_open_close", ("year", "open_cnt", "close_cnt", "active_cnt"))


@lru_cache(maxsize=None)
def tour_access() -> pd.DataFrame:
    """관광지별 유입자 수 · 숙박업 위치 정리본 (허브 공개). 법정동별 관광지 수 · 연 유입자 수 · 숙박업 수"""
    return _read("tour_access", ("spot_cnt", "visitor_cnt", "lodging_cnt"))


@lru_cache(maxsize=None)
def tour_monthly() -> pd.DataFrame:
    """관광지별 월 유입자 수 정리본 (허브 공개 591 · 592). 월 × 관광지 × 법정동의 내국인 · 외국인 유입자 수"""
    return _read("tour_monthly", ("kor_cnt", "for_cnt"))


@lru_cache(maxsize=None)
def bus_usage() -> pd.DataFrame:
    """버스 정류소별 이용 현황 정리본 (센터 3-04, 반출 가능). 법정동별 정류소 수 · 일평균 승차"""
    return _read("bus_usage", ("daily_board",))


@lru_cache(maxsize=None)
def search_trend() -> pd.DataFrame:
    """VISIT JEJU 검색어 트렌드 정리본 (허브 공개). 월 × 키워드 검색 지수"""
    return _read("search_trend", ("search_idx",))


@lru_cache(maxsize=None)
def review_keywords() -> pd.DataFrame:
    """음식점 리뷰 분석 정리본 (허브 공개). 업종 태그별 언급 키워드 · 비중 · 긍부정"""
    return _read("review_keywords", ("mention_share",))


@lru_cache(maxsize=None)
def price_ref() -> pd.DataFrame:
    """물가 · 착한가격업소 가격 정리본 (허브 공개). 품목별 평균가 · 착한가격 평균"""
    return _read("price_ref", ("avg_price", "good_price"))


@lru_cache(maxsize=None)
def cost_structure() -> pd.DataFrame:
    """프랜차이즈 업종 통계 비용 구조 정리본 (허브 공개). 업종별 원재료 · 인건비 · 임차료 비율(%)"""
    return _read("cost_structure", ("material_pct", "labor_pct", "rent_pct", "other_pct", "margin_pct"))


def any_dummy(*frames: pd.DataFrame) -> bool:
    return any(f.attrs.get("is_dummy", False) for f in frames)


# 사장님 말 → 외식업 POS 업종(중분류 · 소분류 이름) 연결
POS_ALIASES = {
    "카페": "커피", "커피": "커피", "찻집": "찻집", "디저트": "제과|커피", "빵": "제과", "베이커리": "제과", "제과": "제과",
    "고깃집": "고기요리|갈비", "흑돼지": "고기요리|갈비", "고기": "고기요리", "횟집": "횟집", "회": "횟집", "초밥": "일식/초밥",
    "일식": "일식", "국수": "국수", "해장국": "해장국", "밥집": "한식", "식당": "한식", "한식": "한식", "양식": "양식|스테이크",
    "파스타": "스테이크/파스타", "레스토랑": "양식|스테이크", "분식": "분식", "중식": "중식|중국", "중국집": "중식|중국",
    "술집": "주점|호프", "주점": "주점|호프", "호프": "호프", "햄버거": "햄버거", "피자": "햄버거/피자",
}

# 사장님 말 → 메뉴 대분류 이름 연결 (C1 · C3)
MENU_ALIASES = {
    "카페": "커피류|음료류|디저트류|빵류|빵/과자류|빙과류", "커피": "커피류|음료류|디저트류", "찻집": "음료류|디저트류|떡류", "디저트": "디저트류|빵류|음료류|빵/과자류|빙과류|떡류",
    "빵": "빵류|디저트류", "베이커리": "빵류|디저트류", "제과": "빵류|디저트류", "고깃집": "구이류|밥류|주류", "흑돼지": "구이류|밥류",
    "횟집": "회/해산물류|회류|탕/찌개류|국/탕/찌개/전골류|주류", "일식": "회/해산물류|회류|밥류", "초밥": "회/해산물류|회류", "국수": "면류|탕/찌개류|국/탕/찌개/전골류",
    "해장국": "탕/찌개류|국/탕/찌개/전골류|밥류", "밥집": "밥류|면류|탕/찌개류|국/탕/찌개/전골류|구이류", "식당": "밥류|면류|탕/찌개류|국/탕/찌개/전골류|구이류",
    "한식": "밥류|면류|탕/찌개류|국/탕/찌개/전골류|구이류", "양식": "양식류", "레스토랑": "양식류", "파스타": "양식류", "분식": "분식류|면류|밥류",
    "술집": "주류|구이류|회/해산물류|회류", "주점": "주류|구이류|회/해산물류|회류", "호프": "주류|양식류",
}

# 사장님 말 → 리뷰 키워드 업종 태그
REVIEW_TAGS = {
    "카페": "커피/음료", "커피": "커피/음료", "찻집": "커피/음료", "디저트": "제과/제빵/떡/케익", "빵": "제과/제빵/떡/케익",
    "베이커리": "제과/제빵/떡/케익", "제과": "제과/제빵/떡/케익", "고깃집": "고기요리", "흑돼지": "고기요리", "횟집": "일식/수산물",
    "일식": "일식/수산물", "초밥": "일식/수산물", "양식": "양식", "레스토랑": "양식", "파스타": "양식", "기념품": "기념품",
    "선물": "기념품", "소품": "기념품", "한식": "한식", "식당": "한식", "밥집": "한식", "국수": "한식", "해장국": "한식",
}

# 카드 업종코드 앞자리 → 경기동향(BSI) 업종군
BSI_GROUP = {"I56": "음식점업", "G47": "소매업", "I55": "숙박업"}


def _alias(table: dict, query: str) -> str | None:
    q = (query or "").strip()
    for key, pat in table.items():
        if key in q:
            return pat
    return None


def pos_biz_pattern(query: str) -> str | None:
    """외식업 POS 업종 이름에 쓸 정규식. 외식업이 아니면 None"""
    return _alias(POS_ALIASES, query)


def menu_pattern(query: str) -> str | None:
    return _alias(MENU_ALIASES, query)


def review_tag(query: str) -> str:
    return _alias(REVIEW_TAGS, query) or "공통"


def bsi_group(biz_cd: str) -> str:
    return BSI_GROUP.get(str(biz_cd)[:3], "개인서비스업")


# 법정동 → 행정동 이름이 다른 곳 (유동인구는 행정동 단위)
BJD_TO_EMD = {"이도이동": "이도2동", "이도일동": "이도1동", "일도이동": "일도2동", "일도일동": "일도1동", "삼도이동": "삼도2동",
              "삼도일동": "삼도1동", "용담이동": "용담2동", "용담일동": "용담1동"}


def emd_keyword(bjd: str) -> str:
    return BJD_TO_EMD.get(bjd, bjd)
