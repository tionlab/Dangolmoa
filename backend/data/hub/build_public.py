"""제주데이터허브 공개 데이터 → 툴이 읽는 정리본(backend/data/public/*.csv)

입력: backend/data/hub/raw/ 의 허브 파일(CSV)과 fetch_hub.py 로 받은 API JSON.
출력 파일 이름은 툴 로더 키(tools/_datasets.py)와 같게 맞춘다. 센터 스키마와 같은 컬럼을 쓰되,
공개 자료에 없는 차원(법정동 · 연령 · 시간대 등)은 비워 두고(NA) 툴이 그 부분을 건너뛰게 한다.

    python -m data.hub.build_public        (backend 폴더에서)

출처 · 전처리 요약은 public/README.md 에 함께 쓴다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
OUT = HERE.parent / "public"

# ── 카드 업종(허브 카드 자료의 43개 업종) ↔ 업종코드 · 상가 표준산업분류 · 음식점 인허가 업종 ──
#   코드는 한국표준산업분류(KSIC) 앞자리를 따른다 (I56 음식점업 · G47 소매업 · I55 숙박업 …). 경기동향 업종군 연결에 쓴다.
BIZ = {
    "한식 음식점업": ("I56111", r"^한식", ["한식", "식육(숯불구이)", "횟집", "탕류(보신용)", "냉면집", "복어취급", "뷔페식"]),
    "중식 음식점업": ("I56112", r"^중식", ["중국식"]),
    "일식 음식점업": ("I56113", r"^일식", ["일식"]),
    "서양식 음식점업": ("I56114", r"^서양식", ["경양식", "패밀리레스트랑"]),
    "기타 외국식 음식점업": ("I56119", r"기타 외국식", ["외국음식전문점(인도,태국등)"]),
    "피자 햄버거 샌드위치 및 유사 음식점업": ("I56192", r"^피자", ["패스트푸드"]),
    "비알콜 음료점업": ("I56220", r"커피 전문점|비알코올 음료점업", ["커피숍", "까페", "다방", "전통찻집", "키즈카페", "떡카페", "라이브카페", "아이스크림"]),
    "기타 주점업": ("I56219", r"^기타 주점업|생맥주 전문점", ["호프/통닭", "정종/대포집/소주방", "감성주점"]),
    "일반유흥 주점업": ("I56211", r"일반 유흥 주점업", []),
    "빵 및 과자류 소매업": ("G47215", r"제과점업|빵 및 과자", ["과자점"]),
    "체인화 편의점": ("G47122", r"체인화 편의점", ["편의점"]),
    "슈퍼마켓": ("G47121", r"^슈퍼마켓", []),
    "관광 민예품 및 선물용품 소매업": ("G47842", r"기념품|관광 민예품", []),
    "화장품 및 방향제 소매업": ("G47812", r"화장품", []),
    "과실 및 채소 소매업": ("G47212", r"채소; 과실", []),
    "수산물 소매업": ("G47214", r"수산물 소매업", []),
    "육류 소매업": ("G47211", r"^육류 소매업", []),
    "건강보조식품 소매업": ("G47216", r"건강 보조", []),
    "기타음식료품위주종합소매업": ("G47129", r"음ㆍ식료품 위주 종합", []),
    "그외 기타 종합 소매업": ("G47190", r"그 외 기타 종합 소매업", []),
    "기타 대형 종합 소매업": ("G47119", r"대형 종합 소매업", []),
    "면세점": ("G47111", r"면세점", []),
    "호텔업": ("I55101", r"^호텔업", ["관광호텔"]),
    "여관업": ("I55102", r"^여관업", []),
    "휴양콘도 운영업": ("I55103", r"휴양 콘도", []),
    "자동차 임대업": ("N76110", r"자동차 임대|승용차 임대", []),
    "여행사업": ("N75210", r"^여행사업", []),
    "전시 및 행사 대행업": ("N75992", r"전시; 컨벤션", []),
    "스포츠 및 레크레이션 용품 임대업": ("N76291", r"스포츠 및 레크리에이션 용품 임대", []),
    "골프장 운영업": ("R91121", r"골프장 운영업", []),
    "그외 기타 스포츠시설 운영업": ("R91139", r"그 외 기타 스포츠시설", []),
    "그외 기타 분류안된 오락관련 서비스업": ("R91299", r"그 외 기타 분류 안된 오락관련", []),
    "기타 갬블링 및 베팅업": ("R91249", r"갬블링", []),
    "기타 수상오락 서비스업": ("R91291", r"수상 오락", []),
    "마사지업": ("S96122", r"마사지", []),
    "욕탕업": ("S96121", r"욕탕", []),
    "차량용 주유소 운영업": ("G47711", r"주유소", []),
    "차량용 가스 충전업": ("G47712", r"가스 충전", []),
    "내항 여객 운송업": ("H50112", r"내항 여객", []),
    "버스 운송업": ("H49231", r"버스 운송", []),
    "택시 운송업": ("H49232", r"택시 운송", []),
    "정기 항공 운송업": ("H51100", r"정기 항공", []),
}

# 관광지 → 법정동 (허브 관광지별 유입자 수의 관광지 이름). 한라산국립공원은 여러 동에 걸쳐 있어 뺀다.
SIGHTS = {
    "감귤박물관": "신효동", "국립제주박물관": "건입동", "기당미술관": "서홍동", "도립미술관": "연동", "마라해양도립공원": "대정읍",
    "만장굴관광지": "구좌읍", "민속자연사박물관": "일도이동", "박물관은살아있다": "색달동", "비자림": "구좌읍", "산방산": "안덕면",
    "삼양선사유적지": "삼양이동", "서귀포도립해양공원": "서귀동", "서귀포자연휴양림": "대포동", "서복전시관": "서귀동",
    "성산일출봉": "성산읍", "이중섭미술관": "서귀동", "일출랜드": "성산읍", "절물자연휴양림": "봉개동", "정방폭포": "동홍동",
    "제주국제평화센터": "중문동", "제주도립 김창열미술관": "한경면", "제주돌문화공원": "조천읍", "제주목관아지": "삼도이동",
    "제주별빛누리공원": "오등동", "제주추사관": "대정읍", "제주항일기념관": "조천읍", "제주현대미술관": "한경면",
    "중문대포해안주상절리대": "중문동", "천제연폭포": "중문동", "천지연폭포": "서귀동", "카멜리아힐": "안덕면", "퍼시픽랜드": "색달동",
    "한화아쿠아플라넷제주": "성산읍", "항몽 유적지": "애월읍", "해녀 박물관": "구좌읍",
}

LODGING = r"민박업|여관업|호텔업|휴양 콘도|기타 일반 및 생활 숙박시설"


def _csv(name: str, **kw) -> pd.DataFrame:
    p = RAW / name
    for enc in ("utf-8-sig", "cp949"):
        try:
            return pd.read_csv(p, encoding=enc, **kw)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"인코딩을 알 수 없음: {name}")


def _api(name: str) -> pd.DataFrame:
    body = json.loads((RAW / f"api_{name}.json").read_text(encoding="utf-8"))
    df = pd.DataFrame(body["data"])
    df.columns = [c.strip() for c in df.columns]
    return df


def _save(df: pd.DataFrame, name: str) -> str:
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / f"{name}.csv", index=False, encoding="utf-8", na_rep="NA")
    try:
        (OUT / f"{name}.csv").chmod(0o664)              # 팀 공용 계정(jeju)도 다시 만들 수 있게
    except OSError:
        pass
    return f"{name}.csv  {len(df):,}행"


def bjd_from_address(addr: str) -> str | None:
    """'제주특별자치도 제주시 애월읍 고내리 1' → '애월읍', '… 서귀포시 서귀동 …' → '서귀동'"""
    parts = str(addr or "").split()
    for i, p in enumerate(parts):
        if p in ("제주시", "서귀포시") and i + 1 < len(parts):
            nxt = re.sub(r"[(),]", "", parts[i + 1])
            return nxt if re.search(r"(읍|면|동)$", nxt) else None
    return None


# 착한가격 품목 이름 → 메뉴별 외식업 매출액의 대분류 (위에서부터 먼저 맞는 것)
MENU_RULES = [
    ("빙과류", r"빙수|아이스크림|젤라또"), ("구이류", r"떡갈비"), ("떡류", r"떡"), ("죽류", r"죽$"), ("만두류", r"만두"),
    ("면류", r"국수|냉면|짬뽕|짜장|우동|라면|칼국수|소바|파스타|스파게티|면$"),
    ("밥류", r"김밥|볶음밥|덮밥|비빔|국밥|백반|정식|밥$|초밥"), ("회류", r"물회|모듬회|광어|회$"),
    ("국/탕/찌개/전골류", r"탕|찌개|전골|해장국|국$|육개장"), ("구이류", r"구이|삼겹|갈비|목살|흑돼지|불고기|오겹"),
    ("튀김류", r"튀김|돈까스|돈가스|치킨|까스"), ("찜류", r"찜"), ("볶음류", r"볶음"), ("전/부침류", r"부침|파전|전$"),
    ("빵/과자류", r"빵|케이크|케익|쿠키|크로아상|치아바타|도넛|와플|머핀|타르트|마카롱|베이글|스콘|파이"),
    ("음료류", r"커피|아메리카노|라떼|에이드|주스|쥬스|스무디|식혜|수정과|에스프레소|모카|티$|차$"),
    ("주류", r"소주|맥주|막걸리"),
]


def goodprice_ref() -> pd.DataFrame:
    rows = json.loads((RAW / "api_goodprice.json").read_text(encoding="utf-8"))["data"]
    seen = {}
    for r in rows:
        for name, price in re.findall(r"([^,0-9]+?)\s*([\d,]+)\s*원", r.get("prdlstCn") or ""):
            name = re.sub(r"\s+", "", name).strip("·-:/()")
            p = int(price.replace(",", "") or 0)
            if len(name) >= 2 and 300 <= p <= 200_000:
                key = (r.get("bsshNm"), name)
                if key not in seen or str(r.get("slctnYr")) > seen[key][2]:   # 같은 업소 · 품목은 가장 최근 선정 연도 값
                    seen[key] = (name, p, str(r.get("slctnYr")))
    df = pd.DataFrame(seen.values(), columns=["menu", "price", "year"])
    df["item"] = df["menu"].map(lambda m: next((c for c, pat in MENU_RULES if re.search(pat, m)), None))
    df = df[df["item"].notna()]
    out = df.groupby("item").agg(good_price=("price", "median"), good_n=("price", "size")).reset_index()
    ex = df.groupby(["item", "menu"])["price"].agg(["median", "size"]).reset_index().sort_values("size", ascending=False)
    out["examples"] = out["item"].map(lambda c: " · ".join(f"{r.menu} {r['median']:,.0f}원" for _, r in ex[ex["item"] == c].head(3).iterrows()))
    out.insert(1, "avg_price", pd.NA)
    return out[out["good_n"] >= 3]


def tour_monthly() -> pd.DataFrame:
    """관광지별 월 유입자 수 (내국인 · 외국인) → 월 × 관광지 × 법정동. D1 시즌 캘린더가 쓴다."""
    pick = lambda n: _api(f"{n}_all") if (RAW / f"api_{n}_all.json").exists() else _api(n)   # noqa: E731 (여러 해 자료가 있으면 그것)
    kor = pick("tour_kor").groupby(["dtYearMonth", "sightsName"])["userCnt"].sum().rename("kor_cnt")
    frn = pick("tour_for").groupby(["dtYearMonth", "sightsName"])["userCnt"].sum().rename("for_cnt")
    tm = pd.concat([kor, frn], axis=1).fillna(0).astype(int).reset_index()
    tm["bjd"] = tm["sightsName"].map(SIGHTS)
    tm["dtYearMonth"] = tm["dtYearMonth"].astype(str).str.ljust(6, "0")   # 원본이 10월을 "20241" 로 준다
    return tm.rename(columns={"dtYearMonth": "base_year_month", "sightsName": "spot"})[["base_year_month", "spot", "bjd", "kor_cnt", "for_cnt"]]


def build() -> list[str]:
    done = []
    # 1) 지역 기준표: 법정동 → 행정동 · 시 · 권역 (상가(상권) 정보)
    sg = _csv("제주특별자치도 상가(상권) 정보.csv", dtype=str)
    reg = (sg.groupby(["법정동명", "시군구명"])["행정동명"].agg(lambda s: s.value_counts().index[0]).reset_index()
           .rename(columns={"법정동명": "bjd", "시군구명": "city", "행정동명": "emd"}))
    reg = reg.sort_values("bjd").drop_duplicates("bjd")
    reg["area_type"] = reg["bjd"].map(lambda b: "읍면" if re.search(r"(읍|면)$", b) else "도심")
    reg["dstrct_se"] = reg["city"] + " " + reg["area_type"].map({"읍면": "읍면", "도심": "동지역"})
    done.append(_save(reg[["bjd", "emd", "city", "dstrct_se", "area_type"]], "bjd_region"))
    city_of = dict(zip(reg["bjd"], reg["city"]))

    # 2) 카드 이용: 업종 × 이용자 구분 × 성별 × 월 (제주 전체). 법정동 · 연령은 공개 자료에 없음
    cd = _csv("업종별성별카드이용정보.csv")
    cd["biz_nm"] = cd["biz_nm"].str.replace("?", "", regex=False).str.strip()
    cd = cd[cd["biz_nm"].isin(BIZ)]
    tour = {"제주도민": "도민", "법인": "법인"}
    card = pd.DataFrame({
        "base_year_month": cd["base_year_month"].astype(str), "dstrct_se": "제주 전체", "city": "제주 전체", "area_type": "NA",
        "bjd": "제주 전체", "biz_cd": cd["biz_nm"].map(lambda b: BIZ[b][0]), "biz_nm": cd["biz_nm"], "user_type": cd["user_type"],
        "tour_type": cd["user_type"].map(lambda u: tour.get(u, "관광객")), "age": pd.NA, "sex": cd["sex"],
        "user_cnt": cd["user_count"], "use_cnt": cd["use_count"], "use_amt": cd["use_amount"],
    })
    card = card.groupby([c for c in card.columns if c not in ("user_cnt", "use_cnt", "use_amt")], dropna=False, as_index=False)[
        ["user_cnt", "use_cnt", "use_amt"]].sum()
    done.append(_save(card, "card_usage_emd_v02_hub"))

    # 3) 매장 수: 상가(상권) 정보를 카드 업종으로 묶어 시 · 법정동별로 센다 (스냅샷)
    snap = card["base_year_month"].max()
    sg["biz_nm"] = None
    for name, (_, pat, _) in BIZ.items():
        hit = sg["biz_nm"].isna() & sg["표준산업분류명"].str.contains(pat, na=False, regex=True)
        sg.loc[hit, "biz_nm"] = name
    known = sg[sg["biz_nm"].notna()]
    sc = known.groupby(["시군구명", "biz_nm"]).size().reset_index(name="store_cnt").rename(columns={"시군구명": "city"})
    sc.insert(0, "base_year_month", snap)
    sc.insert(2, "owner_gb", "전체")
    sc.insert(3, "biz_cd", sc["biz_nm"].map(lambda b: BIZ[b][0]))
    done.append(_save(sc[["base_year_month", "city", "owner_gb", "biz_cd", "biz_nm", "store_cnt"]], "store_count_hub"))
    sb = known.groupby(["법정동명", "biz_nm"]).size().reset_index(name="store_cnt").rename(columns={"법정동명": "bjd"})
    done.append(_save(sb, "store_bjd"))

    # 4) 개 · 폐업: 음식점 목록(통합) 인허가 · 폐업일자 → 연도 × 법정동 × 업종
    rs = _csv("제주특별자치도음식점목록(통합).csv", dtype=str)
    sub2biz = {s: name for name, (_, _, subs) in BIZ.items() for s in subs}
    rs["biz_nm"] = rs["업종구분소분류"].map(sub2biz)
    rs["bjd"] = rs["소재지전체주소"].map(bjd_from_address)
    rs = rs[rs["biz_nm"].notna() & rs["bjd"].isin(city_of)]
    rs["open_y"] = pd.to_numeric(rs["인허가일자"].str[:4], errors="coerce")
    rs["close_y"] = pd.to_numeric(rs["폐업일자"].str[:4], errors="coerce")
    rows = []
    for y in range(2015, int(rs["open_y"].max()) + 1):
        alive = (rs["open_y"] <= y) & (rs["close_y"].isna() | (rs["close_y"] > y))
        g = pd.DataFrame({"bjd": rs["bjd"], "biz_nm": rs["biz_nm"], "open": rs["open_y"] == y, "close": rs["close_y"] == y, "alive": alive})
        a = g.groupby(["bjd", "biz_nm"])[["open", "close", "alive"]].sum().reset_index()
        a.insert(0, "year", y)
        rows.append(a)
    oc = pd.concat(rows).rename(columns={"open": "open_cnt", "close": "close_cnt", "alive": "active_cnt"})
    oc.insert(1, "city", oc["bjd"].map(city_of))
    oc.insert(3, "biz_cd", oc["biz_nm"].map(lambda b: BIZ[b][0]))
    oc = oc[(oc[["open_cnt", "close_cnt", "active_cnt"]].sum(axis=1)) > 0]
    done.append(_save(oc[["year", "city", "bjd", "biz_cd", "biz_nm", "open_cnt", "close_cnt", "active_cnt"]], "biz_open_close_hub"))

    # 5) 경기동향(BSI): 업종군별 체감 · 전망 (전국) + 제주 지역 전체
    bs = _csv("소상공인시장진흥공단_소상공인 경기동향(BSI) 현황_20250620.csv")
    bs["base_year_month"] = bs["연도"].astype(str) + bs["월"].astype(str).str.zfill(2)
    groups = {"음식점업": "음식점업", "소매업": "소매업", "개인서비스업": "개인서비스업", "스포츠및오락관련": "스포츠 · 오락",
              "수리업": "수리업", "교육서비스업": "교육서비스업", "제주": "제주 전체"}
    out = []
    for col, grp in groups.items():
        if f"{col}체감" in bs.columns:
            out.append(pd.DataFrame({"base_year_month": bs["base_year_month"], "biz_group": grp,
                                     "bsi_now": bs[f"{col}체감"], "bsi_next": bs.get(f"{col}전망")}))
    done.append(_save(pd.concat(out).dropna(subset=["bsi_now"]), "bsi_hub"))

    # 6) 메뉴별 외식업 매출 (제주 전체 · 메뉴 대분류 · 월). 표본 점포 · 건수 · 단가는 공개 자료에 없음
    mn = _csv("메뉴별외식업매출액.csv")
    menu = pd.DataFrame({
        "base_year_month": mn["base_year_month"].astype(str), "menu_large_cd": "NA", "menu_large_nm": mn["menu_name"],
        "menu_mid_cd": "NA", "menu_mid_nm": mn["menu_name"], "menu_small_cd": "NA", "menu_small_nm": mn["menu_name"],
        "menu_sub_cd": "NA", "menu_sub_nm": mn["menu_name"], "menu_sub_sale_amt": mn["sale_amount_by_million"] * 1_000_000,
        "menu_sub_store_cnt": pd.NA, "menu_sub_use_cnt": pd.NA, "menu_sub_unit_price": pd.NA,
    })
    done.append(_save(menu, "pos_menu_sub_hub"))

    # 7) VISIT JEJU 검색어 트렌드: 일별 점수 → 월 평균 (성별 · 연령 전체)
    st = _csv("제주관광공사_제주관광정보시스템(VISIT JEJU)_검색어트랜드내역.CSV")
    st = st[(st["성별"] == "전체") & (st["연령대"] == "전체")]
    st = st.assign(base_year_month=st["통계일"].str[:7].str.replace("-", "")).groupby(["base_year_month", "키워드"])["점수"].mean()
    done.append(_save(st.round(2).reset_index().rename(columns={"키워드": "keyword", "점수": "search_idx"}), "search_trend_hub"))

    # 8) 유동인구 (행정동 · 일 · 성별 · 연령, 시간대 없음)
    fp = _api("float_pop")
    fpo = pd.DataFrame({
        "base_date": fp["baseDate"], "time": pd.NA, "dstrct_se": fp["city"], "emd_cd": pd.NA, "emd_nm": fp["city"] + " " + fp["emd"],
        "sex": fp["gender"].map({"남": "남성", "여": "여성"}), "age": fp["ageGroup"], "resd_pop_cnt": fp["resdPop"],
        "work_pop_cnt": fp["workPop"], "visit_pop_cnt": fp["visitPop"], "resd": "제주",
    })
    done.append(_save(fpo, "float_pop_emd_v02_hub"))

    # 9) 관광 접근성: 관광지 유입자(내 · 외국인, 1년 합) · 관광지 수 · 숙박업 수 → 법정동
    tv = pd.concat([_api("tour_kor"), _api("tour_for")])
    tv["bjd"] = tv["sightsName"].map(SIGHTS)
    tv = tv[tv["bjd"].notna()]
    vis = tv.groupby("bjd")["userCnt"].sum()
    spots = tv.groupby("bjd")["sightsName"].nunique()
    lodging = sg[sg["표준산업분류명"].str.contains(LODGING, na=False, regex=True)].groupby("법정동명").size()
    ta = pd.DataFrame({"bjd": reg["bjd"]})
    ta["spot_cnt"] = ta["bjd"].map(spots).fillna(0).astype(int)
    ta["visitor_cnt"] = ta["bjd"].map(vis).fillna(0).astype(int)
    ta["lodging_cnt"] = ta["bjd"].map(lodging).fillna(0).astype(int)
    done.append(_save(ta, "tour_access_hub"))

    done.append(_save(tour_monthly(), "tour_monthly_hub"))   # 9-2) 월별 관광지 유입 (D1)

    # 10) 버스: 법정동별 하루 평균 승차 인원 (2019년 9월)
    bus = _api("bus_emd")
    bus = bus[(bus["moveType"] == "승차") & bus["emd"].isin(city_of)]
    daily = bus.groupby(["emd", "baseDate"])["userCount"].sum().groupby("emd").mean()
    bu = pd.DataFrame({"bjd": reg["bjd"], "stop_cnt": pd.NA})
    bu["daily_board"] = bu["bjd"].map(daily).round(0)
    done.append(_save(bu, "bus_usage_hub"))

    # 11) 착한가격업소(제주시, 공공데이터포털 API): 품목 · 가격 글 → 메뉴 대분류별 가격 중앙값 (가격 참고용)
    if (RAW / "api_goodprice.json").exists():
        done.append(_save(goodprice_ref(), "price_ref_hub"))

    from data.hub import build_extra                    # 11/18 추가분 (시간대 · 요일 카드, 동네 카드, 입도객, 공항, 행사, 버스 …)
    done += build_extra.build()

    (OUT / "_HUB_READY").write_text("이 폴더의 정리본이 있으면 툴은 더미 대신 허브 공개 데이터를 쓴다.\n", encoding="utf-8")
    return done


if __name__ == "__main__":
    for line in build():
        print(line)
