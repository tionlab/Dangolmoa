"""센터 '카드 이용 현황(읍면동)_v02'(1-08) 스키마를 그대로 따른 가상 데이터 생성기.

실행:  cd backend && .venv/bin/python data/dummy/make_dummy.py
결과:  data/dummy/card_usage_emd_v02_dummy.csv

※ 실제 값이 아닙니다. 계절성·업종별 추세만 그럴듯하게 흉내 낸 개발·시연용 데이터입니다.
   컬럼 순서는 게시판 공식 답변의 실제 CSV 헤더와 같습니다(파티션 컬럼 미포함).
"""
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent / "card_usage_emd_v02_dummy.csv"
rng = np.random.default_rng(20261109)

MONTHS = pd.period_range("2023-11", "2025-10", freq="M")
BJD = [  # 법정동, 지역구분(7권역), 시군구, 도심구분, 기본 규모, 관광지 성격(0~1)
    ("노형동", "제주시 중부(서)", "제주시", "도심", 1.6, 0.35),
    ("연동", "제주시 중부(서)", "제주시", "도심", 1.5, 0.45),
    ("이도이동", "제주시 중부(동)", "제주시", "도심", 1.0, 0.15),
    ("애월읍", "제주시 서부", "제주시", "읍면", 0.9, 0.70),
    ("성산읍", "서귀포시 동부", "서귀포시", "읍면", 0.8, 0.80),
    ("중문동", "서귀포시 서부", "서귀포시", "도심", 0.9, 0.85),
]
BIZ = [  # 업종코드, 업종명, 기본 규모, 연 성장률, 관광 민감도
    ("I56111", "한식 음식점업", 3.0, -0.02, 0.8),
    ("I56220", "비알콜 음료점업", 1.4, 0.16, 1.0),
    ("I56114", "서양식 음식점업", 0.9, 0.08, 0.9),
    ("I56113", "일식 음식점업", 0.6, 0.03, 0.7),
    ("G47215", "빵 및 과자류 소매업", 0.5, 0.22, 1.1),
    ("G47122", "체인화 편의점", 1.2, 0.04, 0.6),
    ("G47121", "슈퍼마켓", 1.1, -0.03, 0.3),
    ("G47842", "관광 민예품 및 선물용품 소매업", 0.4, 0.09, 1.6),
    ("I55111", "호텔업", 1.3, 0.05, 1.7),
    ("L69110", "자동차 임대업", 0.7, -0.06, 1.8),
]
USERS = [  # 이용자구분, 관광구분, 비중, 관광객 여부
    ("제주도민", "도민", 0.42, False), ("내국인", "개별", 0.38, True), ("내국인", "단체", 0.06, True),
    ("중국", "개별", 0.08, True), ("일본", "개별", 0.06, True),
]
AGES = {"20": 0.22, "30": 0.25, "40": 0.23, "50": 0.18, "60": 0.12}
SEXES = {"남성": 0.48, "여성": 0.52}
SEASON = {1: 0.78, 2: 0.82, 3: 0.95, 4: 1.12, 5: 1.18, 6: 1.02, 7: 1.30, 8: 1.38, 9: 1.00, 10: 1.15, 11: 0.85, 12: 0.92}
TICKET = {"I56111": 32000, "I56220": 9500, "I56114": 38000, "I56113": 42000, "G47215": 14000, "G47122": 9000,
          "G47121": 28000, "G47842": 31000, "I55111": 185000, "L69110": 96000}

rows = []
for t, ym in enumerate(MONTHS):
    for bjd, dst, city, area, size, tourism in BJD:
        for code, name, bsize, growth, tsens in BIZ:
            trend = (1 + growth) ** (t / 12)
            for utype, ttype, ushare, is_tour in USERS:
                season = SEASON[ym.month] ** (tsens * (1.0 if is_tour else 0.25))
                tour_w = (tourism if is_tour else (1 - tourism) + 0.3)
                base_cnt = 18000 * size * bsize * trend * season * ushare * tour_w
                for age, ash in AGES.items():
                    for sex, ssh in SEXES.items():
                        cnt = base_cnt * ash * ssh * rng.lognormal(0, 0.18)
                        use_cnt = int(round(cnt))
                        user_cnt = int(round(use_cnt * rng.uniform(0.72, 0.9)))
                        use_amt = int(round(use_cnt * TICKET[code] * rng.lognormal(0, 0.08), -2))
                        rows.append((ym.strftime("%Y%m"), dst, city, area, bjd, code, name, utype, ttype,
                                     age, sex, user_cnt, use_cnt, use_amt))

cols = ["base_year_month", "dstrct_se", "city", "area_type", "bjd", "biz_cd", "biz_nm", "user_type",
        "tour_type", "age", "sex", "user_cnt", "use_cnt", "use_amt"]
pd.DataFrame(rows, columns=cols).to_csv(OUT, index=False, encoding="utf-8")
print(f"{OUT.name}: {len(rows):,} rows")
