"""D2 방문객 예측.

닮은 날 방식 (C, 2026-11-18 비교 실험 scripts/compare_weekday_d2.py 로 결정):
  기준선('평소') = 앞뒤 4주 같은 요일 유형(평일/토/일·공휴일) 평균
  닮은 날 = 같은 요일(월은 월끼리 … 공휴일은 일요일 묶음) · 공휴일 · 비 여부가 같은 과거 날
그날들의 '평소 대비 방문인구 비율' 중앙값을 예측 지수로 쓴다.
날씨: 단기예보(~3일) → 중기예보(~10일) 순으로 예측에 반영하고, 그 뒤는 과거 ASOS 로 '지난 몇 해 이맘때' 를 참고로만 보여 준다.
닮은 날 가운데 평소보다 많았던 날의 비율로 "손님이 (조금) 많을 것 같아요" 의 강도를 정한다 (캘린더 페이지가 ui["days"] 를 읽음).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from tools import _glance
from tools import _d2_cache, _fast, _forecast, _ui
from tools import _visitor_data as vd
from tools._base import ToolResult, table, tool

MIN_SIMILAR = 5          # 닮은 날이 이보다 적으면 조건을 하나씩 푼다
BASELINE_DAYS = 28       # 기준선: 앞뒤 4주 같은 요일 유형 평균
UP, DOWN = 1.05, 0.95    # 평소 대비 ±5% 를 넘으면 "많음" / "적음"
LIKELY = 0.60            # 닮은 날의 60% 이상이 한쪽이면 강하게("조금" 없이)
LEVELS = [(0.80, "매우 한산"), (0.95, "한산"), (1.05, "평소"), (1.20, "붐빔"), (float("inf"), "매우 붐빔")]
PREP = {"매우 한산": "평소보다 줄여서", "한산": "조금 줄여서", "평소": "평소대로",
        "붐빔": "조금 넉넉히", "매우 붐빔": "넉넉히"}
WEEKDAY = "월화수목금토일"
BASIS = "여기서 '손님'은 가게 매출이 아니라 우리 동네(읍면동)를 찾는 내국인 방문 인구 기준입니다."
CAVEATS_BASE = [BASIS, "하루 전체 기준입니다(시간대별 예측은 시간 단위 데이터가 들어오면 추가)."]


def _daytype(d: date, hol: dict) -> str:
    if d in hol or d.weekday() == 6:
        return "일·공휴일"
    return "토" if d.weekday() == 5 else "평일"


def _key7(d: date, hol: dict) -> int:
    """닮은 날을 찾는 요일 열쇠: 월 0 … 일 6, 공휴일은 일요일(6)과 같은 묶음"""
    return 6 if d in hol else d.weekday()


def _level(x: float) -> str:
    return next(label for cut, label in LEVELS if x < cut)


def _history(emd: str, stations, hol: dict) -> pd.DataFrame:
    vis = vd.emd_daily_visitors(emd)
    wx = vd.weather_daily(stations)
    df = vis.merge(wx, on="date", how="left")
    df.attrs = {**vis.attrs, "weather_dataset": wx.attrs["dataset"], "weather_dummy": wx.attrs["is_dummy"],
                "weather_station": wx.attrs["station"]}
    df["daytype"] = [_daytype(d.date(), hol) for d in df["date"]]
    df["holiday"] = [d.date() in hol for d in df["date"]]
    df["key7"] = [_key7(d.date(), hol) for d in df["date"]]
    df["month"] = df["date"].dt.month
    df["rainy"] = df["rain"].fillna(0) >= 1.0
    # 기준선 계산(날마다 앞뒤 4주 같은 요일 유형 평균)은 순수 반복 계산이라 Rust(jeju-core)가 맡는다. 없으면 같은 결과의 Python 구현
    day_no = (df["date"].values.astype("datetime64[D]") - np.datetime64("1970-01-01")).astype(int)
    df["baseline"] = _fast.baseline(day_no, df["daytype"].map({"평일": 0, "토": 1, "일·공휴일": 2}), df["visit"], BASELINE_DAYS)
    df["baseline"] = df["baseline"].astype(float)
    df["ratio"] = df["visit"] / df["baseline"]
    return df.dropna(subset=["ratio"])


def _predict_day(hist: pd.DataFrame, key7: int, holiday: bool, fc: dict | None) -> dict:
    # 시즌은 기준선(앞뒤 4주)에 이미 들어 있어 조건에서 뺀다 — 넣으면 백테스트 오차가 커짐
    # 기준선은 요일 유형(평일/토/일·공휴일)으로 두고, 닮은 날만 같은 요일끼리 찾는다 (요일별 차이를 살림)
    # 공휴일은 일요일 묶음 안에서 공휴일끼리 찾는다
    conds = [("weekday", lambda h: h["key7"] == key7, None)]
    if holiday:
        conds.append(("holiday", lambda h: h["holiday"], "공휴일"))
    if fc and fc["rain"]:
        # 비 예보가 있는 날만 '비 온 날' 끼리 비교한다. 맑은 날까지 '비 안 온 날' 로 좁히면 오히려 나빠짐
        # (11/18 백테스트: 비 온 날 적중 36.8→56.6%, 맑은 날 45.5→41.0% → 비 예보만 쓰면 전체 43.3→48.3%)
        conds.append(("rainy", lambda h: h["rainy"], "비"))
    relaxed = []
    while True:
        mask = pd.Series(True, index=hist.index)
        for _, f, _ in conds:
            mask &= f(hist)
        sim = hist[mask]
        if len(sim) >= MIN_SIMILAR or len(conds) == 1:
            break
        relaxed.append(conds.pop()[2])
    q = sim["ratio"].quantile([0.25, 0.5, 0.75]) if len(sim) else pd.Series([1.0, 1.0, 1.0], index=[0.25, 0.5, 0.75])
    return {"index": float(q[0.5]), "low": float(q[0.25]), "high": float(q[0.75]),
            "n": len(sim), "n_more": int((sim["ratio"] > UP).sum()), "n_less": int((sim["ratio"] < DOWN).sum()),
            "relaxed": relaxed, "used": [c[0] for c in conds],
            "similar_dates": sim.sort_values("date", ascending=False)["date"].dt.strftime("%Y-%m-%d").head(7).tolist()}


def _outlook(p: dict) -> tuple[str, str, bool]:
    """방향은 중앙값(지수)으로, 강도는 닮은 날 중 그쪽이었던 비율로 → (more / less / same, 한 줄 문구, 강한지)"""
    if p["index"] >= UP:
        strong = bool(p["n"]) and p["n_more"] / p["n"] >= LIKELY
        return "more", f"평소보다 손님이 {'' if strong else '조금 '}많을 것 같아요", strong
    if p["index"] < DOWN:
        strong = bool(p["n"]) and p["n_less"] / p["n"] >= LIKELY
        return "less", f"평소보다 손님이 {'' if strong else '조금 '}적을 것 같아요", strong
    return "same", "평소랑 비슷할 것 같아요", False


def _season_label(hist: pd.DataFrame, month: int) -> str | None:
    by_month = hist.groupby("month")["visit"].mean()
    if month not in by_month.index or len(by_month) < 6:
        return None
    r = by_month[month] / by_month.mean()
    return "성수기" if r > 1.1 else "비수기" if r < 0.9 else None


def _cond_words(d: date, hol: dict, f: dict | None, p: dict) -> list[str]:
    """닮은 날을 고른 조건을 사람이 읽는 말로"""
    words = ["일요일 · 공휴일" if d in hol else f"{WEEKDAY[d.weekday()]}요일"]
    if "holiday" in p["used"]:
        words = ["공휴일"]
    if "rainy" in p["used"]:
        words.append("비 온 날")
    return words


def _normal(hist: pd.DataFrame, d: date, window: int = 7) -> dict | None:
    """지난 몇 해 이맘때 날씨: 과거 같은 날짜 ±7일의 평균기온 · 비 온 날 비율 (예보가 없는 날 참고용, 예측에는 안 씀)"""
    doy = hist["date"].dt.dayofyear
    t = d.timetuple().tm_yday
    gap = (doy - t).abs()
    near = hist[(gap <= window) | (gap >= 366 - window)].dropna(subset=["tavg"])
    if len(near) < 10:
        return None
    return {"source": "과거", "tavg": round(float(near["tavg"].mean()), 1),
            "rain_share": round(100 * float(near["rainy"].mean())), "years": int(near["date"].dt.year.nunique())}


def _weather_view(f: dict | None, p: dict, normal: dict | None) -> dict | None:
    """캘린더에 보여 줄 날씨 한 덩어리. 예보가 있으면 예보(예측에 반영 여부 포함), 없으면 지난 몇 해 기록 참고."""
    if f:
        return {**{k: f.get(k) for k in ("source", "rain", "pop", "sky", "tmin", "tmax", "tavg")},
                "used": "rainy" in p["used"]}
    return {**normal, "used": False} if normal else None


@tool(
    name="d2_visitor_forecast",
    title="방문객 예측",
    description="이번 주말·다음 주 손님이 많을지, 재료를 얼마나 준비할지, 영업시간을 조정할지 물을 때 사용. "
                "읍면동의 일별 방문 수요를 평소 같은 요일 대비 수준으로 예보한다 (날씨 예보 · 공휴일 반영).",
    params={
        "emd": {"type": "string", "description": "읍면동 (예: 애월읍). 비우면 가게 법정동으로 찾음"},
        "bjd": {"type": "string", "description": "가게 법정동 (예: 대포동 → 중문동으로 계산)"},
        "start_date": {"type": "string", "description": "예측 시작일 YYYY-MM-DD, 비우면 오늘"},
        "days": {"type": "integer", "description": "며칠을 볼지 (기본 7, 최대 28)"},
        "base_customers": {"type": "integer", "description": "평소 하루 손님 수 (넣으면 예상 손님 범위를 계산)"},
    },
    required=[],
)
@_glance.adds(_glance.d2)   # 「한눈에」 탭: 숫자 타일 + 결론 카드 (_glance.py)
def run(emd: str = "", bjd: str = "", start_date: str = "", days: int = 7,
        base_customers: int | None = None) -> ToolResult:
    meta = vd.emd_meta().set_index("emd")
    target_emd = vd.resolve_emd(emd) or vd.resolve_emd(bjd)
    if not target_emd:
        asked = emd or bjd or "(비어 있음)"
        ui = _ui.report("방문객 예측", [_ui.notice(
            f"'{asked}'은(는) 아직 지원하지 않습니다. 지원 읍면동: {', '.join(meta.index)}", "warn")])
        ui["meta"] = {"supported": meta.index.tolist(), "unsupported": asked}
        return ToolResult(llm={"error": f"'{asked}'은(는) 아직 방문객 예측을 지원하지 않는 지역입니다.",
                               "지원 읍면동": meta.index.tolist()},
                          ui=ui, caveats=["data/meta/emd_meta.csv 에 읍면동을 추가하고 유동인구를 받으면 지원됩니다."])
    emd = target_emd
    m = meta.loc[emd]
    start = date.fromisoformat(start_date) if start_date else date.today()
    days = max(1, min(int(days or 7), 28))
    # 오늘부터 28일 안의 요청(캘린더 28일 · 홈 7일 · 채팅)은 서버가 30분마다 미리 계산해 둔 28일 결과에서 잘라 쓴다 (_d2_cache.py)
    if start == date.today():
        snap = _d2_cache.latest(emd)
        if not (snap and _d2_cache.fresh(snap)):
            full = compute_fresh(emd)
            _d2_cache.save(emd, full)
            snap = _d2_cache.as_snapshot(emd, full)
        return _d2_cache.to_result(snap, days, base_customers)
    return _compute(emd, m, meta, start, days, base_customers)


def compute_fresh(emd: str) -> ToolResult:
    """저장용: 오늘부터 28일을 새로 계산 (_d2_cache.refresh 가 부름)"""
    meta = vd.emd_meta().set_index("emd")
    return _compute(emd, meta.loc[emd], meta, date.today(), _d2_cache.DAYS, None)


def _compute(emd: str, m, meta: pd.DataFrame, start: date, days: int, base_customers: int | None) -> ToolResult:
    targets = [start + timedelta(days=i) for i in range(days)]

    hol = _forecast.kr_holidays(sorted({start.year - 3, start.year - 2, start.year - 1, start.year, start.year + 1}))
    caveats = list(CAVEATS_BASE)
    if hol is None:
        hol = {}
        caveats.append("공휴일 정보를 불러오지 못해 주말만 반영했습니다(holidays 패키지 필요).")

    hist = _history(emd, m, hol)
    short = _forecast.short_term_forecast(m["lat"], m["lon"]) or {}
    mid = _forecast.mid_term_forecast(m["asos"]) or {}
    # 우선순위: 온전한 단기예보 > 중기예보 > 몇 시간치만 있는 단기예보(오늘 남은 시간 · 예보 끝날)
    fc = {d: v for d, v in short.items() if v.get("partial")}
    fc.update(mid)
    fc.update({d: v for d, v in short.items() if not v.get("partial")})
    if not fc:
        caveats.append("기상청 예보를 불러오지 못해 날씨가 예측에 반영되지 않았습니다(공공데이터포털 키 확인).")
    elif any(d not in fc for d in targets):
        caveats.append("기상청 예보는 약 10일 뒤까지라 그 이후 날짜는 날씨 미반영입니다(지난 몇 해 이맘때 날씨는 참고로만 표시).")

    period = f"{hist['date'].min():%Y-%m-%d}~{hist['date'].max():%Y-%m-%d}"
    rows, llm_days, cal_days, bar_items = [], [], [], []
    for d in targets:
        dt = _daytype(d, hol)
        f = fc.get(d)
        p = _predict_day(hist, _key7(d, hol), d in hol, f)
        label = _level(p["index"])
        outlook, headline, strong = _outlook(p)
        factors = [f"공휴일({hol[d]})" if d in hol else f"{WEEKDAY[d.weekday()]}요일"]
        if f:
            factors.append("비 예보" if f["rain"] else "비 소식 없음")
        weather = _weather_view(f, p, _normal(hist, d))
        season = _season_label(hist, d.month)
        if season:
            factors.append(season)
        weak = p["n"] < MIN_SIMILAR
        llm_days.append({"날짜": d.isoformat(), "요일": WEEKDAY[d.weekday()], "손님 전망": headline, "수준": label,
                         "준비량": PREP[label], "요인": factors, "날씨반영": bool(f), "근거부족": weak})
        expected = (f"{round(base_customers * p['low'])}~{round(base_customers * p['high'])}명"
                    if base_customers else "")
        cal_days.append({
            "date": d.isoformat(), "weekday": WEEKDAY[d.weekday()], "outlook": outlook, "headline": headline, "strong": strong,
            "level": label, "prep": PREP[label], "factors": factors, "conds": _cond_words(d, hol, f, p),
            "n": p["n"], "n_more": p["n_more"], "n_less": p["n_less"],
            "p_more": round(100 * p["n_more"] / p["n"]) if p["n"] else None,
            "p_less": round(100 * p["n_less"] / p["n"]) if p["n"] else None,
            "index": round(p["index"], 3), "low": round(p["low"], 3), "high": round(p["high"], 3),
            "weather": weather,
            "relaxed": [r for r in p["relaxed"] if r], "similar_dates": p["similar_dates"], "weak": weak,
            "expected": expected, "holiday": hol.get(d), "daytype": dt,
        })
        rows.append([d.isoformat(), WEEKDAY[d.weekday()], headline, label, f"{p['index']:.2f}",
                     f"{p['low']:.2f}~{p['high']:.2f}", f"{p['n_more']}/{p['n']}일", expected or "-",
                     "예보" if f else "미반영", ", ".join(p["similar_dates"])])
        bar_items.append({"label": f"{d:%m/%d}({WEEKDAY[d.weekday()]})", "value": round((p["index"] - 1) * 100, 1),
                          "display": f"{label} · {p['index'] - 1:+.0%}",
                          "tone": "good" if outlook == "more" else "bad" if outlook == "less" else ""})

    quiet = [x["날짜"] for x in llm_days if x["수준"] in ("매우 한산", "한산")]
    busy = [x["날짜"] for x in llm_days if x["수준"] in ("붐빔", "매우 붐빔")]
    if any(x["근거부족"] for x in llm_days):
        caveats.append(f"닮은 날이 {MIN_SIMILAR}일 미만인 날짜는 근거가 부족합니다.")
    dummy = bool(hist.attrs.get("is_dummy") or hist.attrs.get("weather_dummy"))
    if dummy:
        caveats.append("더미 데이터로 계산한 결과입니다.")

    evidence = [
        {"dataset": hist.attrs["dataset"], "region": emd, "period": period, "n_days": len(hist)},
        {"dataset": hist.attrs["weather_dataset"], "region": f"{hist.attrs['weather_station']} 관측소"},
        {"dataset": "기상청 단기예보 (공공데이터포털 15084084)", "used": bool(short)},
        {"dataset": "기상청 중기예보 (공공데이터포털 15059468)", "used": bool(mid)},
        {"dataset": "공휴일 (python-holidays)", "used": bool(hol)},
    ]
    ui = _ui.report(f"{emd} 방문객 예측", [
        _ui.notice(BASIS),
        _ui.bars("평소 같은 요일 대비 (+ 많음 / − 적음)", bar_items, note="닮은 날 방문 인구 비율의 중앙값"),
        table(["날짜", "요일", "손님 전망", "수준", "지수", "범위(25~75%)", "평소보다 많았던 닮은 날", "예상 손님",
               "날씨", "참고한 날"], rows, title="일별 예보"),
    ], summary=f"붐비는 날 {len(busy)}일 · 한산한 날 {len(quiet)}일")
    ui["days"] = cal_days                       # 캘린더 페이지용 (화면 전용)
    ui["meta"] = {"emd": emd, "period": period, "n_days": len(hist), "dataset": hist.attrs["dataset"],
                  "weather_dataset": hist.attrs["weather_dataset"], "station": hist.attrs["weather_station"],
                  "forecast": bool(fc), "short": bool(short), "mid": bool(mid), "dummy": dummy,
                  "generated_at": datetime.now().isoformat(timespec="minutes"), "supported": meta.index.tolist(), "basis": BASIS}
    return ToolResult(
        llm={"지역": emd, "기준": "평소 같은 요일 대비 동네 방문인구", "일별": llm_days,
             "한산한 날": quiet or "없음", "붐비는 날": busy or "없음"},
        ui=ui, evidence=evidence, caveats=caveats, dummy=dummy,
    )


def backtest(emd: str, months: int = 12) -> dict:
    """최근 months개월을 한 달씩 굴려 평가: 각 날짜는 그 달 1일 이전 데이터만으로 예측 → 실제 비율과 비교.
    날씨는 실측값을 예보처럼 쓴다(낙관적 추정)."""
    m = vd.emd_meta().set_index("emd").loc[emd]
    hist = _history(emd, m, _forecast.kr_holidays(list(range(2015, 2031))) or {})
    first = (hist["date"].max() + pd.Timedelta(days=1)).replace(day=1) - pd.DateOffset(months=months)
    test = hist[hist["date"] >= first]
    err, err_naive, hit, hit_naive = [], [], 0, 0
    day_no = lambda ts: int((ts - pd.Timestamp("1970-01-01")).days)  # noqa: E731
    hd = {"date": [day_no(x) for x in hist["date"]], "key7": hist["key7"], "holiday": hist["holiday"], "rainy": hist["rainy"], "ratio": hist["ratio"]}
    qs = [{"key7": r["key7"], "holiday": r["holiday"], "rain": r["rainy"], "before": day_no(r["date"].replace(day=1))} for _, r in test.iterrows()]
    for (_, r), p in zip(test.iterrows(), _fast.similar_days(hd, qs, MIN_SIMILAR, UP, DOWN)):  # 닮은 날 찾기 365번 → Rust
        err.append(abs(p["index"] - r["ratio"]))
        err_naive.append(abs(1.0 - r["ratio"]))
        hit += _level(p["index"]) == _level(r["ratio"])
        hit_naive += _level(r["ratio"]) == "평소"
    n = len(test)
    mae, mae_naive = sum(err) / n, sum(err_naive) / n
    return {"emd": emd, "test_days": n, "period": f"{test['date'].min():%Y-%m-%d}~{test['date'].max():%Y-%m-%d}",
            "mae": round(mae, 4), "mae_naive(평소=1.0)": round(mae_naive, 4), "improvement": f"{1 - mae / mae_naive:+.1%}",
            "label_accuracy": round(hit / n, 3), "label_accuracy_naive": round(hit_naive / n, 3),
            "dummy": bool(hist.attrs.get("is_dummy"))}
