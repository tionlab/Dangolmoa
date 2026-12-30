"""외부 공개 API — 기상청 단기 · 중기예보, 공휴일.

- 기상청_단기예보 조회서비스 (공공데이터포털 15084084, 공공누리 1유형) → 오늘 ~ 약 3일 뒤
- 기상청_중기예보 조회서비스 (공공데이터포털 15059468, 공공누리 1유형) → 약 4 ~ 10일 뒤
  키: KMA_J_SERVICE_KEY → KMA_ASOS_SERVICE_KEY → KMA_SERVICE_KEY → DATA_GO_KR_SERVICE_KEY 순으로 처음 있는 것
      (모두 같은 공공데이터포털 인증키, 서비스마다 활용신청 필요)
- 공휴일: python-holidays 패키지 (MIT). 없으면 주말만 반영.
키가 없거나 호출이 실패하면 None 을 돌려주고, 호출한 쪽에서 날씨 미반영으로 처리한다.

예보 한 날의 모양: {"source", "rain"(bool), "pop"(최대 강수확률 %), "sky"(맑음/구름많음/흐림/비 …),
                   "tmin", "tmax", "tavg"(없으면 None)}
"""
from __future__ import annotations

import math
import os
from collections import Counter
from datetime import date, datetime, timedelta
from urllib.parse import unquote

import requests

VILAGE_URL = "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst"
MID_LAND_URL = "https://apis.data.go.kr/1360000/MidFcstInfoService/getMidLandFcst"
MID_TA_URL = "https://apis.data.go.kr/1360000/MidFcstInfoService/getMidTa"
MID_LAND_REG = "11G00000"                         # 중기 육상예보 구역: 제주도
MID_TA_REG = {"제주": "11G00201", "서귀포": "11G00401", "성산": "11G00101", "고산": "11G00501"}  # 중기 기온 지점
ISSUE_HOURS = [2, 5, 8, 11, 14, 17, 20, 23]
RAIN_POP = 60  # 하루 중 최대 강수확률이 이 이상이면 비 오는 날
SKY = {"1": "맑음", "3": "구름많음", "4": "흐림"}
PTY = {"1": "비", "2": "비/눈", "3": "눈", "4": "소나기"}


KEY_NAMES = ("KMA_J_SERVICE_KEY", "KMA_ASOS_SERVICE_KEY", "KMA_SERVICE_KEY", "DATA_GO_KR_SERVICE_KEY")
MIN_HOURS = 12  # 시간별 기온이 이보다 적은 날(오늘 남은 시간 · 예보 끝날)은 partial=True — 중기예보가 있으면 그쪽이 우선


def _key() -> str | None:
    key = next((os.getenv(n) for n in KEY_NAMES if os.getenv(n)), None)
    return unquote(key) if key else None  # Encoding/Decoding 키 모두 허용 (requests 가 다시 인코딩함)


PROXY_SVC = {VILAGE_URL: "vilage", MID_LAND_URL: "mid-land", MID_TA_URL: "mid-ta"}


def _items(url: str, params: dict) -> list[dict] | None:
    key = _key()
    if not key:                                         # 설치형 앱 · 제출물: 키가 없으니 우리 서버 대리 호출(/ext/kma)
        from tools import _ext
        d = _ext.get(f"kma/{PROXY_SVC[url]}", {"pageNo": 1, "numOfRows": 1500, "dataType": "JSON", **params})
        try:
            return d["response"]["body"]["items"]["item"]
        except (KeyError, TypeError):
            return None
    try:
        r = requests.get(url, params={"serviceKey": key, "pageNo": 1, "numOfRows": 1500, "dataType": "JSON", **params},
                         timeout=10)
        return r.json()["response"]["body"]["items"]["item"]
    except Exception:
        return None


def latlon_to_grid(lat: float, lon: float) -> tuple[int, int]:
    """위경도 → 기상청 격자(nx, ny). 기상청 공개 LCC 변환식."""
    re_, grid = 6371.00877, 5.0
    slat1, slat2, olon, olat, xo, yo = 30.0, 60.0, 126.0, 38.0, 43, 136
    d = math.pi / 180.0
    re = re_ / grid
    s1, s2, ol, oa = slat1 * d, slat2 * d, olon * d, olat * d
    sn = math.log(math.cos(s1) / math.cos(s2)) / math.log(math.tan(math.pi * 0.25 + s2 * 0.5) / math.tan(math.pi * 0.25 + s1 * 0.5))
    sf = math.tan(math.pi * 0.25 + s1 * 0.5) ** sn * math.cos(s1) / sn
    ro = re * sf / math.tan(math.pi * 0.25 + oa * 0.5) ** sn
    ra = re * sf / math.tan(math.pi * 0.25 + lat * d * 0.5) ** sn
    theta = lon * d - ol
    theta = (theta + math.pi) % (2 * math.pi) - math.pi
    theta *= sn
    return int(ra * math.sin(theta) + xo + 0.5), int(ro - ra * math.cos(theta) + yo + 0.5)


def _latest_base(now: datetime) -> tuple[str, str]:
    t = now - timedelta(minutes=15)  # 발표 후 약 10분 뒤 조회 가능
    for h in reversed(ISSUE_HOURS):
        if t.hour >= h:
            return t.strftime("%Y%m%d"), f"{h:02d}00"
    y = t - timedelta(days=1)
    return y.strftime("%Y%m%d"), "2300"


def _pcp_mm(v: str) -> float:
    if v in ("강수없음", "", None):
        return 0.0
    if "미만" in v:
        return 0.5
    return float(v.replace("mm", "").split("~")[0])


def parse_short(items: list[dict]) -> dict[date, dict]:
    days: dict[date, dict] = {}
    for it in items:
        d = datetime.strptime(it["fcstDate"], "%Y%m%d").date()
        day = days.setdefault(d, {"tmp": [], "pop": 0, "pcp": 0.0, "sky": Counter(), "pty": Counter(),
                                  "tmn": None, "tmx": None})
        cat, val, hour = it["category"], it["fcstValue"], int(str(it.get("fcstTime", "1200"))[:2])
        if cat == "TMP":
            day["tmp"].append(float(val))
        elif cat == "POP":
            day["pop"] = max(day["pop"], int(val))
        elif cat == "PCP":
            day["pcp"] += _pcp_mm(val)
        elif cat == "TMN":
            day["tmn"] = float(val)
        elif cat == "TMX":
            day["tmx"] = float(val)
        elif cat == "SKY":                          # 낮 시간 하늘에 가중치
            day["sky"][SKY.get(str(val), "")] += 3 if 9 <= hour <= 18 else 1
        elif cat == "PTY" and str(val) != "0":
            day["pty"][PTY.get(str(val), "비")] += 1
    out = {}
    for d, v in days.items():
        if not v["tmp"]:
            continue
        rain = v["pop"] >= RAIN_POP or v["pcp"] >= 1.0
        sky = v["pty"].most_common(1)[0][0] if rain and v["pty"] else (v["sky"].most_common(1)[0][0] if v["sky"] else "")
        out[d] = {"source": "단기예보", "rain": rain, "pop": v["pop"], "sky": sky or None,
                  "tmin": v["tmn"] if v["tmn"] is not None else min(v["tmp"]),
                  "tmax": v["tmx"] if v["tmx"] is not None else max(v["tmp"]),
                  "tavg": round(sum(v["tmp"]) / len(v["tmp"]), 1), "partial": len(v["tmp"]) < MIN_HOURS}
    return out


def short_term_forecast(lat: float, lon: float) -> dict[date, dict] | None:
    """오늘 ~ 약 3일 뒤의 일별 예보. 실패하면 None."""
    nx, ny = latlon_to_grid(lat, lon)
    base_date, base_time = _latest_base(datetime.now())
    items = _items(VILAGE_URL, {"base_date": base_date, "base_time": base_time, "nx": nx, "ny": ny})
    return parse_short(items) if items else None


def _mid_tmfc(now: datetime) -> datetime:
    """중기예보 발표 시각 (06시 · 18시, 발표 후 약 30분 뒤 조회)"""
    t = now - timedelta(minutes=30)
    if t.hour >= 18:
        return t.replace(hour=18, minute=0, second=0, microsecond=0)
    if t.hour >= 6:
        return t.replace(hour=6, minute=0, second=0, microsecond=0)
    return (t - timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0)


def parse_mid(land: dict, ta: dict | None, issued: date) -> dict[date, dict]:
    """중기 육상예보 · 기온 한 줄씩 → 일별. 필드 이름(rnSt4Am, wf8, taMin5 …)의 숫자가 발표일로부터 며칠 뒤인지."""
    out = {}
    for k in range(3, 11):
        pops = [land.get(f) for f in (f"rnSt{k}Am", f"rnSt{k}Pm", f"rnSt{k}") if land.get(f) not in (None, "")]
        wfs = [land.get(f) for f in (f"wf{k}Am", f"wf{k}Pm", f"wf{k}") if land.get(f)]
        if not pops and not wfs:
            continue
        pop = max(int(p) for p in pops) if pops else None
        wet = [w for w in wfs if any(x in w for x in ("비", "소나기", "눈"))]
        sky = wet[0] if wet else (wfs[-1] if wfs else None)
        tmin = ta.get(f"taMin{k}") if ta else None
        tmax = ta.get(f"taMax{k}") if ta else None
        out[issued + timedelta(days=k)] = {
            "source": "중기예보", "rain": bool(wet) or (pop or 0) >= RAIN_POP, "pop": pop, "sky": sky,
            "tmin": float(tmin) if tmin not in (None, "") else None,
            "tmax": float(tmax) if tmax not in (None, "") else None, "tavg": None}
    return out


def mid_term_forecast(asos_station: str) -> dict[date, dict] | None:
    """약 4 ~ 10일 뒤의 일별 예보 (오전 · 오후 중 큰 강수확률). 실패하면 None."""
    tm = _mid_tmfc(datetime.now())
    tmfc = tm.strftime("%Y%m%d%H%M")
    land = _items(MID_LAND_URL, {"regId": MID_LAND_REG, "tmFc": tmfc})
    if not land:
        return None
    ta = _items(MID_TA_URL, {"regId": MID_TA_REG.get(asos_station, "11G00201"), "tmFc": tmfc})
    return parse_mid(land[0], ta[0] if ta else None, tm.date())


def kr_holidays(years: list[int]) -> dict[date, str] | None:
    try:
        import holidays
    except ImportError:
        return None
    return dict(holidays.KR(years=years, language="ko"))
