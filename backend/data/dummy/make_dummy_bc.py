"""점포관리(B) · 상품개발(C) 툴이 쓰는 가상 데이터 생성기.

실행:  cd backend && .venv/bin/python data/dummy/make_dummy_bc.py
결과:  data/dummy/<데이터 키>_dummy.csv  (아래 OUTPUTS 참고)

※ 실제 값이 아닙니다. 센터 데이터는 명세서(v13)의 컬럼명·순서를 그대로 따랐고(파티션 컬럼 제외),
   허브·외부 공개 데이터는 툴이 읽기 쉬운 정리본 모양으로 만들었습니다.
   규모·추세는 make_dummy.py(카드 이용 현황 읍면동) 와 맞춰 두었습니다.
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
rng = np.random.default_rng(20261112)

SCALE = 18000                      # make_dummy.py 와 같은 결제 건수 규모
BC_SHARE = 0.17                    # 카드 매출 → 전체 매출 환산에 쓰는 가정 점유율
MONTHS = pd.period_range("2023-11", "2025-10", freq="M")     # 24개월 (make_dummy.py 와 동일)
MONTHS36 = pd.period_range("2022-11", "2025-10", freq="M")   # 메뉴 · 온라인 · 검색은 36개월

BJD = [  # 법정동, 지역구분, 시군구, 도심구분, 규모, 관광 성격, 법정동코드, 행정동코드, 행정동명
    ("노형동", "제주시 중부(서)", "제주시", "도심", 1.6, 0.35, "50110123", "50110660", "제주시 노형동"),
    ("연동", "제주시 중부(서)", "제주시", "도심", 1.5, 0.45, "50110122", "50110650", "제주시 연동"),
    ("이도이동", "제주시 중부(동)", "제주시", "도심", 1.0, 0.15, "50110108", "50110540", "제주시 이도2동"),
    ("애월읍", "제주시 서부", "제주시", "읍면", 0.9, 0.70, "50110253", "50110253", "제주시 애월읍"),
    ("성산읍", "서귀포시 동부", "서귀포시", "읍면", 0.8, 0.80, "50130259", "50130259", "서귀포시 성산읍"),
    ("중문동", "서귀포시 서부", "서귀포시", "도심", 0.9, 0.85, "50130113", "50130580", "서귀포시 중문동"),
]
BIZ = [  # 업종코드, 업종명, 규모, 연 성장률, 관광 민감도, 건당 금액, 점포당 월 카드 건수, 연 폐업률
    ("I56111", "한식 음식점업", 3.0, -0.02, 0.8, 32000, 130, 0.12),
    ("I56220", "비알콜 음료점업", 1.4, 0.16, 1.0, 9500, 270, 0.16),
    ("I56114", "서양식 음식점업", 0.9, 0.08, 0.9, 38000, 90, 0.13),
    ("I56113", "일식 음식점업", 0.6, 0.03, 0.7, 42000, 85, 0.10),
    ("G47215", "빵 및 과자류 소매업", 0.5, 0.22, 1.1, 14000, 150, 0.11),
    ("G47122", "체인화 편의점", 1.2, 0.04, 0.6, 9000, 600, 0.07),
    ("G47121", "슈퍼마켓", 1.1, -0.03, 0.3, 28000, 250, 0.08),
    ("G47842", "관광 민예품 및 선물용품 소매업", 0.4, 0.09, 1.6, 31000, 60, 0.12),
    ("I55111", "호텔업", 1.3, 0.05, 1.7, 185000, 120, 0.04),
    ("L69110", "자동차 임대업", 0.7, -0.06, 1.8, 96000, 80, 0.06),
]
USERS = [  # 이용자구분, 관광구분, 비중, 관광객 여부
    ("제주도민", "도민", 0.42, False), ("내국인", "개별", 0.38, True), ("내국인", "단체", 0.06, True),
    ("중국", "개별", 0.08, True), ("일본", "개별", 0.06, True),
]
SEASON = {1: 0.78, 2: 0.82, 3: 0.95, 4: 1.12, 5: 1.18, 6: 1.02, 7: 1.30, 8: 1.38, 9: 1.00, 10: 1.15, 11: 0.85, 12: 0.92}

TIMES = ["오전", "점심", "오후", "저녁", "밤"]
TIME_PROFILE = {
    "I56111": [.06, .36, .10, .40, .08], "I56220": [.18, .24, .34, .18, .06], "I56114": [.03, .33, .12, .44, .08],
    "I56113": [.02, .30, .08, .48, .12], "G47215": [.26, .24, .30, .16, .04], "G47122": [.16, .18, .20, .24, .22],
    "G47121": [.14, .18, .28, .34, .06], "G47842": [.14, .24, .36, .22, .04], "I55111": [.20, .16, .30, .24, .10],
    "L69110": [.34, .22, .26, .14, .04],
}
TOUR_TIME_SHIFT = np.array([-.02, .01, .05, -.03, -.01])      # 관광객은 오후 쪽으로 쏠림
WEEKS = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일", "공휴일"]
WEEK_LOCAL = np.array([.135, .135, .135, .140, .150, .150, .125, .030])
WEEK_TOUR = np.array([.110, .110, .115, .125, .150, .190, .165, .035])


def base_cnt(t, ym, size, tourism, bsize, growth, tsens, ushare, is_tour):
    trend = (1 + growth) ** (t / 12)
    season = SEASON[ym.month] ** (tsens * (1.0 if is_tour else 0.25))
    tour_w = tourism if is_tour else (1 - tourism) + 0.3
    return SCALE * size * bsize * trend * season * ushare * tour_w


def save(name, rows, cols):
    path = HERE / f"{name}_dummy.csv"
    pd.DataFrame(rows, columns=cols).to_csv(path, index=False, encoding="utf-8")
    print(f"{path.name}: {len(rows):,} rows")


# ── 1-12 카드 이용 현황(요일별)_v02 · 1-14 카드 이용 현황(시간대)_v02 (최근 12개월) ──
week_rows, time_rows = [], []
for t, ym in enumerate(MONTHS):
    if t < 12:
        continue
    for bjd, dst, city, area, size, tourism, *_ in BJD:
        for code, name, bsize, growth, tsens, ticket, *_ in BIZ:
            for utype, ttype, ushare, is_tour in USERS:
                cnt = base_cnt(t, ym, size, tourism, bsize, growth, tsens, ushare, is_tour)
                wprof = WEEK_TOUR if is_tour else WEEK_LOCAL
                for w, share in zip(WEEKS, wprof):
                    c = int(round(cnt * share * rng.lognormal(0, 0.10)))
                    week_rows.append((ym.strftime("%Y%m"), dst, bjd, code, name, utype, ttype, w, "NA", "알수없음",
                                      int(c * 0.82), c, int(round(c * ticket * rng.lognormal(0, 0.05), -2))))
                tprof = np.array(TIME_PROFILE[code]) + (TOUR_TIME_SHIFT if is_tour else 0)
                tprof = np.clip(tprof, 0.01, None)
                tprof = tprof / tprof.sum()
                for tm, share in zip(TIMES, tprof):
                    c = int(round(cnt * share * rng.lognormal(0, 0.10)))
                    mult = 1.18 if tm == "저녁" else 0.92 if tm == "오전" else 1.0     # 저녁 객단가가 높음
                    time_rows.append((ym.strftime("%Y%m"), dst, bjd, code, name, utype, ttype, tm, "NA", "알수없음",
                                      int(c * 0.82), c, int(round(c * ticket * mult * rng.lognormal(0, 0.05), -2))))
save("card_usage_week_v02", week_rows,
     ["base_year_month", "dstrct_se", "bjd", "biz_cd", "biz_nm", "user_type", "tour_type", "week", "age", "sex",
      "user_cnt", "use_cnt", "use_amt"])
save("card_usage_time_v02", time_rows,
     ["base_year_month", "dstrct_se", "bjd", "biz_cd", "biz_nm", "user_type", "tour_type", "time", "age", "sex",
      "user_cnt", "use_cnt", "use_amt"])

# ── 1-10 카드 이용 현황(500m격자) (최근 12개월, 법정동마다 격자 4곳) ──
grid_rows = []
for i, (bjd, dst, city, area, size, tourism, *_) in enumerate(BJD):
    grids = [f"다{'가나다라마바'[i]}{52 + k}{31 + i}" for k in range(4)]
    for code, name, bsize, growth, tsens, ticket, *_ in BIZ:
        w = rng.dirichlet([4, 3, 2, 1])
        for t, ym in enumerate(MONTHS):
            if t < 12:
                continue
            for utype, ttype, ushare, is_tour in USERS[:2]:
                cnt = base_cnt(t, ym, size, tourism, bsize, growth, tsens, ushare if not is_tour else 0.58, is_tour)
                for g, gw in zip(grids, w):
                    c = int(round(cnt * gw * rng.lognormal(0, 0.12)))
                    grid_rows.append((ym.strftime("%Y%m"), city, area, bjd, g, code, name, utype, "NA", "알수없음",
                                      int(c * 0.82), c, int(round(c * ticket * rng.lognormal(0, 0.05), -2))))
save("card_usage_grid500", grid_rows,
     ["base_year_month", "city", "area_type", "bjd", "grid_500m", "biz_cd", "biz_nm", "user_type", "age", "sex",
      "user_cnt", "use_cnt", "use_amt"])

# ── 영업 점포 수 (법정동×업종×연도) → 개 · 폐업 (허브 상가정보 · 인허가 정리본) / 1-17 업종별 매장 수 ──
YEARS = [2021, 2022, 2023, 2024, 2025]
active = {}
oc_rows = []
for bjd, dst, city, area, size, tourism, *_ in BJD:
    for code, name, bsize, growth, tsens, ticket, per_store, close_rate in BIZ:
        mid = sum(SCALE * size * bsize * (1 + growth) ** 1.5 * ush * (tourism if tour else (1 - tourism) + 0.3)
                  for _, _, ush, tour in USERS)
        n_2025 = mid / per_store * rng.uniform(0.8, 1.25)
        net = growth * 0.6 + rng.normal(0, 0.02)
        cr = float(np.clip(close_rate + rng.normal(0, 0.02), 0.03, 0.25))
        prev = None
        for y in YEARS:
            n = max(3, int(round(n_2025 * (1 + net) ** (y - 2025))))
            active[(bjd, code, y)] = n
            close = int(round(n * cr))
            opened = max(0, close + (n - prev)) if prev is not None else int(round(n * (cr + max(net, 0))))
            oc_rows.append((y, city, bjd, code, name, opened, close, n))
            prev = n
save("biz_open_close", oc_rows, ["year", "city", "bjd", "biz_cd", "biz_nm", "open_cnt", "close_cnt", "active_cnt"])

store_rows = []
OWNERS = [("제주도민 개인", 0.62), ("내국인 개인", 0.20), ("법인", 0.18)]
for ym in MONTHS:
    for city in ("제주시", "서귀포시"):
        for code, name, *_ in BIZ:
            total = sum(active[(b[0], code, ym.year)] for b in BJD if b[2] == city)
            for owner, share in OWNERS:
                store_rows.append((ym.strftime("%Y%m"), city, owner, code, name, int(round(total * share))))
save("store_count", store_rows, ["base_year_month", "city", "owner_gb", "biz_cd", "biz_nm", "store_cnt"])

# ── 1-19 외식업 포스 이용 현황(읍면동) ──
POS_BIZ = [  # 중분류코드, 중분류명, 소분류코드, 소분류명, 연결 카드업종, 점포 비중, 건당 금액
    ("Q13", "커피/음료", "Q13001", "커피전문점/카페/다방", "I56220", 0.85, 9800),
    ("Q13", "커피/음료", "Q13003", "전통찻집/주스", "I56220", 0.15, 8500),
    ("Q15", "한식", "Q15001", "한식/백반/한정식", "I56111", 0.40, 30000),
    ("Q15", "한식", "Q15007", "해장국/감자탕", "I56111", 0.15, 24000),
    ("Q15", "한식", "Q15012", "국수/칼국수", "I56111", 0.15, 21000),
    ("Q02", "고기요리", "Q02001", "갈비/삼겹살", "I56111", 0.30, 62000),
    ("Q10", "일식/수산물", "Q10002", "횟집", "I56113", 0.55, 78000),
    ("Q10", "일식/수산물", "Q10001", "일식/초밥", "I56113", 0.45, 41000),
    ("Q07", "양식", "Q07001", "스테이크/파스타전문", "I56114", 0.70, 39000),
    ("Q14", "패스트푸드", "Q14001", "햄버거/피자", "I56114", 0.30, 21000),
    ("Q11", "제과/제빵/떡/케익", "Q11001", "제과점", "G47215", 1.00, 14500),
    ("Q06", "분식", "Q06001", "분식", "I56111", 0.12, 12000),
    ("Q12", "중식", "Q12001", "중국음식", "I56111", 0.10, 23000),
    ("Q01", "간이주점", "Q01005", "호프/맥주", "I56111", 0.12, 41000),
]
BIZ_BY_CODE = {b[0]: b for b in BIZ}
pos_rows = []
for bjd, dst, city, area, size, tourism, bjd_cd, *_ in BJD:
    city_cd = "5011" if city == "제주시" else "5013"
    for mid_cd, mid_nm, small_cd, small_nm, card, share, ticket in POS_BIZ:
        _, _, bsize, growth, tsens, card_ticket, per_store, _ = BIZ_BY_CODE[card]
        level = rng.uniform(0.85, 1.2)
        for t, ym in enumerate(MONTHS):
            stores = max(2, int(round(active[(bjd, card, ym.year)] * share * 0.35)))
            season = SEASON[ym.month] ** (tsens * (0.25 + 0.75 * tourism))
            per_cnt = per_store / BC_SHARE * card_ticket / ticket * level * season * (1 + growth * 0.4) ** (t / 12)
            use_cnt = int(round(stores * per_cnt * rng.lognormal(0, 0.05)))
            sale = int(round(use_cnt * ticket * (1 + 0.15 * tourism) * rng.lognormal(0, 0.03), -3))
            pos_rows.append((ym.strftime("%Y%m"), city_cd, city, bjd_cd, bjd, mid_cd, mid_nm, small_cd, small_nm,
                             sale, stores, use_cnt))
save("pos_usage_emd", pos_rows,
     ["base_year_month", "city_cd", "city_nm", "bjd_cd", "bjd_nm", "biz_mid_cd", "biz_mid_nm", "biz_small_cd",
      "biz_small_nm", "sale_amt", "store_cnt", "use_cnt"])

# ── 메뉴 (1-24 메뉴 이용 현황 읍면동 · 1-29 메뉴 매출 세분류) ──
from dummy_menus import MENUS  # noqa: E402  (메뉴 기준표: dummy_menus.py)
SEAS_S = {1: .72, 2: .76, 3: .90, 4: 1.02, 5: 1.12, 6: 1.22, 7: 1.36, 8: 1.40, 9: 1.10, 10: .98, 11: .80, 12: .72}
SEAS_W = {1: 1.30, 2: 1.22, 3: 1.02, 4: .92, 5: .86, 6: .80, 7: .76, 8: .76, 9: .90, 10: 1.02, 11: 1.18, 12: 1.30}
SEAS_F = {m: 1 + (SEASON[m] - 1) * 0.35 for m in range(1, 13)}
LARGE_CD = {}
for m in MENUS:
    LARGE_CD.setdefault(m[0], chr(ord("A") + len(LARGE_CD)))


def menu_level(t36, ym, growth, accel, seas):
    lvl = (1 + growth) ** ((t36 - 35) / 12)
    lvl *= {"s": SEAS_S, "w": SEAS_W, "f": SEAS_F}[seas][ym.month]
    if t36 >= 33:
        lvl *= 1 + accel * (t36 - 32) / 3
    return lvl


sub_rows, emd_rows = [], []
for idx, (large, mid, small, sub, price, vol, growth, accel, seas, jeju) in enumerate(MENUS):
    lcd = LARGE_CD[large]
    codes = (lcd, f"{lcd}{idx % 9 + 1:02d}", f"{lcd}{idx % 9 + 1:02d}{idx % 7 + 1:02d}", f"{lcd}{idx % 9 + 1:02d}{idx % 7 + 1:02d}{idx + 1:03d}")
    base_stores = max(6, int(vol * 0.9 * rng.uniform(0.6, 1.3)))
    for t, ym in enumerate(MONTHS36):
        lvl = menu_level(t, ym, growth, accel, seas)
        stores = max(3, int(round(base_stores * (1 + growth * 0.5) ** ((t - 35) / 12))))
        cnt = int(round(stores * vol * lvl * rng.lognormal(0, 0.03)))
        unit = int(round(price * 1.03 ** ((t - 35) / 12) * rng.lognormal(0, 0.01), -1))
        sub_rows.append((ym.strftime("%Y%m"), codes[0], large, codes[1], mid, codes[2], small, codes[3], sub,
                         cnt * unit, stores, cnt, unit))
        if t >= 12:
            for bjd, dst, city, area, size, tourism, bjd_cd, *_ in BJD:
                aff = 1 + (0.5 * tourism - 0.2) * (1 if jeju else -0.4)
                c = int(round(vol * lvl * aff * rng.lognormal(0, 0.08)))
                u = int(round(unit * (0.97 + 0.12 * tourism) * rng.lognormal(0, 0.02), -1))
                emd_rows.append((ym.strftime("%Y%m"), "5011" if city == "제주시" else "5013", city, bjd_cd, bjd,
                                 codes[0], large, codes[1], mid, codes[2], small, codes[3], sub, c * u, c, u))
save("pos_menu_sub", sub_rows,
     ["base_year_month", "menu_large_cd", "menu_large_nm", "menu_mid_cd", "menu_mid_nm", "menu_small_cd",
      "menu_small_nm", "menu_sub_cd", "menu_sub_nm", "menu_sub_sale_amt", "menu_sub_store_cnt", "menu_sub_use_cnt",
      "menu_sub_unit_price"])
save("pos_menu_emd", emd_rows,
     ["base_year_month", "city_cd", "city_nm", "bjd_cd", "bjd_nm", "menu_large_cd", "menu_large_nm", "menu_mid_cd",
      "menu_mid_nm", "menu_small_cd", "menu_small_nm", "menu_sub_cd", "menu_sub_nm", "store_sale_amt",
      "store_sale_cnt", "unit_price"])

# ── 1-31 온라인 카드 이용 현황(제주기업) ──
GOODS = [  # 대분류, 중분류, 소분류, 건당 금액, 월 건수, 연 성장률, 최근 가속, 계절
    ("식품", "과일", "감귤", 28000, 5200, 0.02, 0.00, "w"), ("식품", "과일", "한라봉", 38000, 2600, 0.06, 0.00, "w"),
    ("식품", "과일", "천혜향", 42000, 1900, 0.09, 0.02, "w"), ("식품", "과일", "레드향", 45000, 1200, 0.22, 0.06, "w"),
    ("식품", "가공식품", "감귤초콜릿", 12000, 2100, -0.10, -0.03, "f"), ("식품", "가공식품", "오메기떡", 22000, 1500, 0.12, 0.03, "f"),
    ("식품", "가공식품", "감귤칩", 9000, 900, 0.31, 0.10, "f"), ("식품", "가공식품", "흑돼지육포", 18000, 700, 0.26, 0.07, "f"),
    ("식품", "가공식품", "우도땅콩과자", 11000, 800, 0.34, 0.12, "f"), ("식품", "수산물", "옥돔", 65000, 600, -0.04, 0.00, "w"),
    ("식품", "수산물", "은갈치", 58000, 800, 0.03, 0.00, "f"), ("식품", "음료/차", "제주녹차", 19000, 1100, 0.08, 0.02, "f"),
    ("식품", "음료/차", "감귤주스", 16000, 1300, 0.01, 0.00, "s"), ("뷰티", "스킨케어", "동백오일", 24000, 900, 0.18, 0.05, "f"),
    ("뷰티", "스킨케어", "마스크팩", 15000, 1000, -0.08, 0.00, "f"), ("생활", "기념품", "캔들/디퓨저", 21000, 650, 0.25, 0.08, "f"),
    ("생활", "기념품", "캐릭터굿즈", 14000, 750, 0.41, 0.14, "f"), ("패션", "잡화", "감물염색소품", 32000, 400, 0.15, 0.04, "f"),
    ("패션", "잡화", "해녀굿즈", 17000, 500, 0.37, 0.12, "f"),
]
AGE_W = {"20": .20, "30": .28, "40": .24, "50": .17, "60": .11}
on_rows = []
for gi, (large, medium, small, ticket, vol, growth, accel, seas) in enumerate(GOODS):
    for t, ym in enumerate(MONTHS36):
        lvl = menu_level(t, ym, growth, accel, seas)
        for utype, ush in (("내국인", 0.78), ("제주도민", 0.22)):
            for age, aw in AGE_W.items():
                for sex, sw in (("남", 0.40), ("여", 0.60)):
                    c = int(round(vol * lvl * ush * aw * sw * rng.lognormal(0, 0.10)))
                    on_rows.append((ym.strftime("%Y%m"), utype, "제주시", large, medium, small, f"{10 + gi // 6}{10 + gi}",
                                    "일반", "NA", age, sex, "NA", "NA", int(c * 0.9), c,
                                    int(round(c * ticket * rng.lognormal(0, 0.04), -2))))
save("online_card_jeju_biz", on_rows,
     ["base_year_month", "user_type", "city", "goods_large_type", "goods_medium_type", "goods_small_type",
      "goods_code", "goods_attribute", "day_of_week", "age", "sex", "job", "family_type", "user_count",
      "usage_count", "usage_amount"])

# ── 4-11 내국인 유동인구(읍면동)_v02 (최근 28일 · 시간별) ──
POP = {"노형동": (55000, 12000, 30000), "연동": (43000, 16000, 34000), "이도이동": (50000, 15000, 26000),
       "애월읍": (37000, 4000, 18000), "성산읍": (15000, 2500, 12000), "중문동": (11000, 5000, 15000)}
HOUR_VISIT = np.array([.15, .10, .08, .08, .10, .18, .35, .55, .75, .90, 1.0, 1.1, 1.15, 1.1, 1.05, 1.05, 1.1, 1.2,
                       1.25, 1.1, .9, .7, .45, .25])
HOUR_WORK = np.array([.05, .04, .04, .04, .05, .1, .3, .7, 1.0, 1.1, 1.1, 1.0, 1.05, 1.1, 1.1, 1.05, 1.0, .8, .5, .3,
                      .2, .12, .08, .06])
HOUR_RESD = np.array([1.0, 1.0, 1.0, 1.0, 1.0, .98, .92, .8, .68, .62, .6, .6, .6, .6, .6, .62, .66, .72, .8, .86, .9,
                      .94, .97, 1.0])
POP_AGE = {"20": .26, "30": .27, "40": .26, "50": .21}
fp_rows = []
for day in pd.date_range("2025-10-01", periods=28):
    wk = 1.18 if day.dayofweek >= 5 else 1.0
    for bjd, dst, city, area, size, tourism, _, emd_cd, emd_nm in BJD:
        resd, work, visit = POP[bjd]
        for h in range(24):
            for sex in ("남성", "여성"):
                for age, aw in POP_AGE.items():
                    for home, hs in (("제주", 1 - tourism * 0.6), ("그외", tourism * 0.6)):
                        noise = rng.lognormal(0, 0.06)
                        v = visit * HOUR_VISIT[h] * (wk if home == "그외" else 1 + (wk - 1) * 0.4) * hs * aw * 0.5 * noise
                        w = work * HOUR_WORK[h] * (0.45 if day.dayofweek >= 5 else 1) * aw * 0.5 * noise if home == "제주" else 0
                        r = resd * HOUR_RESD[h] * aw * 0.5 * noise if home == "제주" else 0
                        fp_rows.append((day.strftime("%Y%m%d"), f"{h + 1}", dst, emd_cd, emd_nm, sex, age,
                                        round(r, 4), round(w, 4), round(v, 4), home))
save("float_pop_emd_v02", fp_rows,
     ["base_date", "time", "dstrct_se", "emd_cd", "emd_nm", "sex", "age", "resd_pop_cnt", "work_pop_cnt",
      "visit_pop_cnt", "resd"])

# ── 허브 · 외부 공개 데이터 정리본 ──
bsi_rows = []
BSI_BASE = {"음식점업": 68, "소매업": 72, "숙박업": 80, "개인서비스업": 76}
for t, ym in enumerate(MONTHS):
    for grp, base in BSI_BASE.items():
        now = base + (SEASON[ym.month] - 1) * 28 - t * 0.25 + rng.normal(0, 2.5)
        bsi_rows.append((ym.strftime("%Y%m"), grp, round(now, 1), round(now + rng.normal(4, 3), 1)))
save("bsi", bsi_rows, ["base_year_month", "biz_group", "bsi_now", "bsi_next"])

SEARCH_OVR = {"크로플": -0.30, "말차라떼": 0.70, "밀크티": 0.12, "딱새우회": 0.04, "베이글": 0.10, "하이볼": 0.55}
st_rows = []
for name, growth, seas in [(m[3], m[6], m[8]) for m in MENUS] + [(g[2], g[5], g[7]) for g in GOODS]:
    if any(r[1] == name for r in st_rows):
        continue
    g = SEARCH_OVR.get(name, growth * 0.8 + rng.normal(0, 0.05))
    for t, ym in enumerate(MONTHS36):
        idx = 100 * (1 + g) ** ((t - 35) / 12) * {"s": SEAS_S, "w": SEAS_W, "f": SEAS_F}[seas][ym.month]
        st_rows.append((ym.strftime("%Y%m"), name, round(idx * rng.lognormal(0, 0.06), 1)))
save("search_trend", st_rows, ["base_year_month", "keyword", "search_idx"])

REVIEW = {
    "커피/음료": [("바다 전망", 24, "긍정"), ("사진 명소", 19, "긍정"), ("제주 재료 음료", 15, "긍정"), ("디저트", 13, "긍정"),
               ("주차", 9, "부정"), ("가격", 8, "부정"), ("웨이팅", 7, "부정"), ("조용한 분위기", 5, "긍정")],
    "제과/제빵/떡/케익": [("갓 구운 빵", 26, "긍정"), ("제주 재료", 18, "긍정"), ("선물 포장", 14, "긍정"), ("품절", 12, "부정"),
                     ("가격", 10, "부정"), ("주차", 8, "부정"), ("사진 명소", 7, "긍정")],
    "한식": [("현지 맛", 25, "긍정"), ("푸짐한 양", 20, "긍정"), ("신선한 재료", 16, "긍정"), ("친절", 12, "긍정"),
           ("웨이팅", 10, "부정"), ("가격", 9, "부정"), ("주차", 8, "부정")],
    "고기요리": [("흑돼지 품질", 30, "긍정"), ("직원이 구워 줌", 17, "긍정"), ("멜젓", 12, "긍정"), ("가격", 14, "부정"),
             ("웨이팅", 11, "부정"), ("환기", 8, "부정"), ("주차", 8, "부정")],
    "일식/수산물": [("신선도", 31, "긍정"), ("바다 전망", 15, "긍정"), ("푸짐한 상차림", 14, "긍정"), ("가격", 18, "부정"),
               ("친절", 10, "긍정"), ("주차", 7, "부정"), ("웨이팅", 5, "부정")],
    "양식": [("분위기", 24, "긍정"), ("제주 재료", 18, "긍정"), ("기념일", 14, "긍정"), ("가격", 16, "부정"),
           ("예약", 12, "부정"), ("사진 명소", 9, "긍정"), ("주차", 7, "부정")],
    "기념품": [("제주다운 디자인", 27, "긍정"), ("선물 포장", 20, "긍정"), ("가격", 17, "부정"), ("작가 상품", 13, "긍정"),
            ("택배 발송", 12, "긍정"), ("종류", 11, "긍정")],
    "공통": [("친절", 22, "긍정"), ("가격", 18, "부정"), ("주차", 16, "부정"), ("청결", 15, "긍정"), ("웨이팅", 12, "부정"),
           ("위치", 10, "긍정"), ("제주 재료", 7, "긍정")],
}
save("review_keywords", [(k, kw, sh, s) for k, lst in REVIEW.items() for kw, sh, s in lst],
     ["biz_tag", "keyword", "mention_share", "sentiment"])

price_rows = []
for m in MENUS:
    if m[4] <= 16000 and m[5] >= 80:
        price_rows.append((m[3], int(round(m[4] * rng.uniform(0.98, 1.06), -2)), int(round(m[4] * rng.uniform(0.78, 0.88), -2))))
save("price_ref", price_rows, ["item", "avg_price", "good_price"])

COST = {"I56111": (36, 27, 9, 14), "I56220": (30, 28, 13, 13), "I56114": (35, 27, 11, 13), "I56113": (40, 25, 9, 13),
        "G47215": (38, 24, 10, 14), "G47122": (72, 9, 5, 8), "G47121": (76, 8, 4, 6), "G47842": (52, 15, 12, 10),
        "I55111": (18, 32, 14, 22), "L69110": (22, 20, 8, 34)}
save("cost_structure", [(c, BIZ_BY_CODE[c][1], *v, 100 - sum(v)) for c, v in COST.items()],
     ["biz_cd", "biz_nm", "material_pct", "labor_pct", "rent_pct", "other_pct", "margin_pct"])

TOUR = {"노형동": (4, 1_900_000, 86, 62, 41000), "연동": (5, 2_600_000, 124, 71, 52000), "이도이동": (2, 600_000, 31, 48, 33000),
        "애월읍": (11, 4_100_000, 210, 54, 9800), "성산읍": (9, 5_300_000, 186, 39, 6200), "중문동": (13, 6_200_000, 148, 33, 8100)}
save("tour_access", [(b, *v[:3]) for b, v in TOUR.items()], ["bjd", "spot_cnt", "visitor_cnt", "lodging_cnt"])
save("bus_usage", [(b, v[3], v[4]) for b, v in TOUR.items()], ["bjd", "stop_cnt", "daily_board"])
