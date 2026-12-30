"""허브 공개 데이터 정리본 2부 (11/18 추가분) → backend/data/public/*.csv

build_public.py 가 끝에 이 build() 를 부른다. 따로 돌릴 때: python -m data.hub.build_extra (backend 폴더에서)
입력 파일 이름은 허브에서 받은 그대로다 (raw/). 출처 · 기간은 public/README.md 표에 있다.
"""
from __future__ import annotations

import glob

import pandas as pd

from data.hub.build_public import OUT, RAW, _api, _csv, _save, bjd_from_address

TOUR = {"제주도민": "도민", "법인": "법인"}
MASHUP1 = "제주특별자치도_주제1_제주 예비창업자를 위한 업종별 카드 매출과 매장수 데이터 활용_매쉬업결과_*.csv"


def _tour_type(user_type: pd.Series) -> pd.Series:
    return user_type.map(lambda u: TOUR.get(u, "관광객"))


def card_time() -> pd.DataFrame:
    """시간대별 카드 이용금액 (허브 502, 제주 전체 · 업종 구분 없음) → 센터 1-14 컬럼"""
    d = _csv("시간대별카드이용금액현황.csv")
    return pd.DataFrame({
        "base_year_month": d["base_year_month"].astype(str), "dstrct_se": "제주 전체", "bjd": "제주 전체", "biz_cd": "NA", "biz_nm": "전체",
        "user_type": d["user_type"], "tour_type": _tour_type(d["user_type"]), "time": d["time_type"],
        "age": d["age_range"].replace("알수없음", pd.NA), "sex": pd.NA, "user_cnt": pd.NA, "use_cnt": pd.NA,
        "use_amt": d["use_amout_by_million"] * 1_000_000,
    })


def card_week() -> pd.DataFrame:
    """요일별 카드 이용 건수 (허브 504, 제주 전체 · 업종 구분 없음 · 금액 없음) → 센터 1-12 컬럼"""
    d = _csv("요일별카드이용건수비교.csv")
    return pd.DataFrame({
        "base_year_month": d["base_year_month"].astype(str), "dstrct_se": "제주 전체", "bjd": "제주 전체", "biz_cd": "NA", "biz_nm": "전체",
        "user_type": pd.NA, "tour_type": pd.NA, "week": d["day_of_week"], "age": d["age_range"].replace("알수없음", pd.NA),
        "sex": d["sex"].replace("알수없음", pd.NA), "user_cnt": pd.NA, "use_cnt": d["use_count"], "use_amt": pd.NA,
    })


def card_local() -> tuple[pd.DataFrame, pd.DataFrame]:
    """매쉬업 주제1 업종별 카드 매출과 매장수 (허브 746, 2017.01~2021.05) → 법정동 × 업종 × 이용자 × 연령 × 월 카드 매출.
    매장 수는 원본이 시 단위라 빼고(상가 정보로 대신), 성별은 합친다. 연령은 2019년 동 × 업종 × 연령 합으로 따로 낸다."""
    frames = []
    for p in sorted(glob.glob(str(RAW / MASHUP1))):
        if p.endswith("(1).csv"):          # 같은 해 사본(이용자수 · 건수 컬럼만 빠짐)
            continue
        d = pd.read_csv(p, encoding="cp949", dtype=str, usecols=["년월", "시도명", "지역구분", "읍면동명", "업종코드", "업종명",
                                                                  "이용자 구분", "연령대", "이용금액"])
        d["이용금액"] = pd.to_numeric(d["이용금액"], errors="coerce").fillna(0)
        frames.append(d.groupby(["년월", "시도명", "지역구분", "읍면동명", "업종코드", "업종명", "이용자 구분", "연령대"],
                                dropna=False, as_index=False)["이용금액"].sum())
    d = pd.concat(frames, ignore_index=True)
    age = pd.to_numeric(d["연령대"], errors="coerce")
    d = pd.DataFrame({
        "base_year_month": d["년월"].str.replace("-", "").str[:6], "city": d["시도명"], "area_type": d["지역구분"], "bjd": d["읍면동명"],
        "biz_cd": d["업종코드"], "biz_nm": d["업종명"], "user_type": d["이용자 구분"], "tour_type": _tour_type(d["이용자 구분"]),
        "age": age.map(lambda a: str(int(a)) if a == a else pd.NA), "use_amt": d["이용금액"],
    })
    keys = ["base_year_month", "city", "area_type", "bjd", "biz_cd", "biz_nm", "user_type", "tour_type"]
    month = d.groupby(keys, dropna=False, as_index=False)["use_amt"].sum()          # 월 × 동 × 업종 × 이용자 (연령 합)
    y2019 = d[d["base_year_month"].str[:4] == "2019"].dropna(subset=["age"])        # 연령 구조는 코로나 이전 2019년 한 해
    age_t = y2019[y2019["tour_type"] != "법인"].groupby(["bjd", "biz_nm", "age"], as_index=False)["use_amt"].sum()
    month["use_amt"], age_t["use_amt"] = month["use_amt"].round(0).astype("int64"), age_t["use_amt"].round(0).astype("int64")
    return month, age_t


def air_jeju() -> pd.DataFrame:
    """국내 공항별 운항 통계(이용자) (허브 787) → 제주공항 월별 도착 · 출발 이용자"""
    d = _csv("국내 공항별 운항 통계(이용자).csv")
    d = d[d["공항"] == "제주"].pivot_table(index="기준일(월)", columns="도착출발구분", values="이용자수(명)", aggfunc="sum")
    return pd.DataFrame({"ym": d.index.astype(str), "arrive": d.get("도착"), "depart": d.get("출발")}).reset_index(drop=True)


def visit_purpose() -> pd.DataFrame:
    """방문목적별 입도객 현황 (허브 580 API)"""
    d = _api("visit_purpose")
    return pd.DataFrame({"ym": d["dtYearMonth"], "purpose": d["visitPurpose"], "visitors": pd.to_numeric(d["visitorCnt"], errors="coerce")})


def visit_nation() -> pd.DataFrame:
    """국가별 입도객 현황 (허브 582 API, 외국인)"""
    d = _api("visit_nation")
    return pd.DataFrame({"ym": d["dtYearMonth"], "nation": d["nationality"], "visitors": pd.to_numeric(d["visitorCnt"], errors="coerce")})


def events() -> pd.DataFrame:
    """제주특별자치도 주요 행사 정보 (VISIT JEJU 축제행사) → 행사 이름 정리(회차 · 연도 뺌) · 시작 월 · 최근 개최 해"""
    d = _csv("제주특별자치도주요행사정보.csv", dtype=str).dropna(subset=["시작일"])
    base = d["콘텐츠명"].str.replace(r"^\s*(\d{4}\s*년?\s*)?(제\s*\d+\s*회\s*)?(\d{4}\s*년?\s*)?", "", regex=True).str.strip()
    out = pd.DataFrame({"name": base, "full_name": d["콘텐츠명"].str.strip(), "start": d["시작일"], "end": d["종료일"].fillna(d["시작일"]),
                        "host": d["주최"].fillna(d["주관"])})
    out["month"] = out["start"].str[5:7].astype(int)
    out["year"] = out["start"].str[:4].astype(int)
    return out.sort_values("start").drop_duplicates("name", keep="last").sort_values(["month", "start"])


def visit_pop_trend() -> pd.DataFrame:
    """제주도 방문 내국인 유동인구 추이 (허브 520, 제주 전체 · 월 × 성별 × 연령 × 시간대)"""
    d = _csv("제주도방문내국인유동인구추이.csv")
    return d.rename(columns={"base_year_month": "ym", "age_range": "age", "time_range": "time", "visit_population_count": "visit_pop"}).assign(
        ym=lambda x: x["ym"].astype(str))


def foreign_visit() -> pd.DataFrame:
    """제주도 단기체류 방문 외국인 유동인구 추이 (허브 527) → 월 × 국적 × 읍면동 (시간대 합 = 하루 연인원 지수)"""
    d = _csv("제주도 단기체류 방문 외국인 유동인구 추이.csv")
    d["emd"] = d["emd_name"].str.split().str[-1]
    g = d.groupby(["base_date", "nationality", "emd"], as_index=False)["visit_population_count"].sum()
    return g.rename(columns={"base_date": "ym", "nationality": "nation", "visit_population_count": "visit_pop"}).assign(
        ym=lambda x: x["ym"].astype(str), visit_pop=lambda x: x["visit_pop"].round(1))


def bus_usage(reg: pd.DataFrame) -> pd.DataFrame:
    """이용자 유형별 버스정류소 이용 인원 (허브 743, 일별) + 버스 정류소 기본 정보 (허브 612 API, 주소)
    → 법정동별 정류소 수 · 하루 평균 이용 인원 (최근 12개월)"""
    st = _api("bus_station")
    st["bjd"] = st["stationAddress"].map(lambda a: bjd_from_address("제주특별자치도 " + str(a)))
    name2bjd = st.dropna(subset=["bjd"]).groupby("stationName")["bjd"].agg(lambda s: s.mode().iloc[0])
    stops = st.dropna(subset=["bjd"]).groupby("bjd")["stationId"].nunique()
    # 6억 바이트 파일 · 정류소 이름에 따옴표 없는 쉼표가 있어(거슨새미오름,안돌오름) 줄 단위로 앞 1칸 · 뒤 2칸을 떼어 읽는다. 최근 3년만 모은다
    acc: dict[tuple[str, str], int] = {}
    with open(RAW / "이용자유형별버스정류소이용인원현황.csv", encoding="utf-8-sig") as f:
        next(f)
        for line in f:
            if line[:8] < "20230101":
                continue
            date, rest = line.rstrip("\n").split(",", 1)
            name, _, cnt = rest.rsplit(",", 2)
            acc[(date, name)] = acc.get((date, name), 0) + int(float(cnt or 0))
    daily = pd.DataFrame([(d, n, c) for (d, n), c in acc.items()], columns=["base_date", "station_name", "user_count"])
    last = daily["base_date"].max()
    since = str(int(last[:4]) - 1) + last[4:]
    daily = daily[daily["base_date"] > since]
    daily["bjd"] = daily["station_name"].map(name2bjd)
    per_day = daily.dropna(subset=["bjd"]).groupby(["bjd", "base_date"])["user_count"].sum().groupby("bjd").mean()
    out = pd.DataFrame({"bjd": reg["bjd"]})
    out["stop_cnt"] = out["bjd"].map(stops).fillna(0).astype(int)
    out["daily_board"] = out["bjd"].map(per_day).round(0)
    out.attrs["period"] = f"{since[:6]}~{last[:6]}"
    return out


def place_count() -> pd.Series:
    """VISIT JEJU 여행장소 (허브 1349) → 법정동별 장소 수"""
    d = _csv("제주관광공사_제주관광정보시스템(VISIT JEJU)_여행장소.csv", dtype=str)
    return d["지번주소"].fillna(d["도로명주소"]).map(bjd_from_address).value_counts()


def food_sex() -> pd.DataFrame:
    """업종별 성별 외식업 이용 정보 (허브 1047, 2019.01~2024.12) → 월 × 중분류 × 소분류 × 성별"""
    d = _csv("업종별성별외식업이용정보.csv")
    return d.rename(columns={"연월": "ym", "중분류업종명": "biz_mid_nm", "소분류업종명": "biz_small_nm", "성별": "sex",
                             "이용자수": "user_cnt", "이용건수": "use_cnt", "이용금액": "use_amt"}).assign(ym=lambda x: x["ym"].astype(str))


def mz_words() -> pd.DataFrame:
    """MZ 세대 제주 여행 소셜 · 검색 연관어 (허브 879) → 채널 · 대상 · 코로나 전후별 연관어 순위"""
    d = _csv("mz_trip_assoc.csv")
    who = (d["keyword1"].fillna("") + " " + d["keyword2"].fillna("")).str.strip()
    return pd.DataFrame({"channel": d["channel"], "target": who, "period": d["period"], "rank": d["rank"], "word": d["ass_word"],
                         "count": d["count"]})


def build() -> list[str]:
    reg = pd.read_csv(OUT / "bjd_region.csv")
    done = [_save(card_time(), "card_usage_time_v02_hub"), _save(card_week(), "card_usage_week_v02_hub"),
            *[_save(t, n) for t, n in zip(card_local(), ("card_local_hub", "card_local_age_hub"))], _save(air_jeju(), "air_jeju_hub"), _save(visit_purpose(), "visit_purpose_hub"),
            _save(visit_nation(), "visit_nation_hub"), _save(events(), "events_hub"), _save(visit_pop_trend(), "visit_pop_trend_hub"),
            _save(foreign_visit(), "foreign_visit_hub"), _save(food_sex(), "food_sex_hub"), _save(mz_words(), "mz_words_hub")]
    bus = bus_usage(reg)
    done.append(_save(bus, "bus_usage_hub") + f"  ({bus.attrs['period']})")
    ta = pd.read_csv(OUT / "tour_access_hub.csv")              # build_public 이 만든 관광 접근성에 여행장소 수를 붙인다
    ta["place_cnt"] = ta["bjd"].map(place_count()).fillna(0).astype(int)
    done.append(_save(ta, "tour_access_hub"))
    src = next(RAW.glob("*VISIT JEJU*여행장소*.csv"), None)                # e4 제휴 추천 후보 (이름으로 업종 추정)
    if src is not None:
        from tools import _partner
        r = _partner.build_candidates(src, OUT / "partner_candidates_hub.csv")
        (OUT / "partner_candidates_hub.csv").chmod(0o664)
        done.append(f"partner_candidates_hub.csv  후보 {r['candidates_written']}곳")
    return done


if __name__ == "__main__":
    for line in build():
        print(line)
