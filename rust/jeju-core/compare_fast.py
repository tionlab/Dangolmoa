"""Rust(jeju-core) 와 Python 대체 구현의 결과가 비트까지 같은지 확인하고 속도를 잰다.
사용: cd backend && .venv/bin/python ../rust/jeju-core/compare_fast.py [--bench]
(JEJU_CORE_BIN 이나 target/release 의 실행 파일이 있어야 한다)"""
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from tools import _fast  # noqa: E402


def same(a, b):
    """None/NaN 은 같은 것으로, 나머지는 == (비트 같음)"""
    return a == b


def make_hist(rng, n, nan_rate=0.0):
    dates = sorted(rng.sample(range(17000, 17000 + n * 2), n))
    daytype = [rng.randrange(3) for _ in dates]
    visit = [None if rng.random() < nan_rate else rng.uniform(100, 5000) for _ in dates]
    hist = {"date": dates, "key7": [rng.randrange(7) for _ in dates], "holiday": [rng.random() < 0.05 for _ in dates],
            "rainy": [rng.random() < 0.2 for _ in dates], "ratio": [rng.uniform(0.3, 2.0) for _ in dates]}
    return dates, daytype, visit, hist


def main():
    rng = random.Random(7)
    ok = 0
    for case in range(60):
        n = rng.choice([0, 1, 2, 3, 5, 40, 300, 900])
        dates, daytype, visit, hist = make_hist(rng, n, rng.choice([0, 0.1, 0.9]))
        a, b = _fast.baseline(dates, daytype, visit, 28, force="rust"), _fast.baseline(dates, daytype, visit, 28, force="python")
        assert same(a, b), ("baseline", case, n)
        qs = [{"key7": rng.randrange(7), "holiday": rng.random() < 0.3, "rain": rng.random() < 0.4,
               "before": rng.choice([None, 17000 + rng.randrange(max(n, 1) * 2)])} for _ in range(30)]
        if n:
            a, b = _fast.similar_days(hist, qs, force="rust"), _fast.similar_days(hist, qs, force="python")
            assert same(a, b), ("similar", case, n)
        ok += 1
    print(f"같음: {ok}/60 가지 입력 (baseline · similar-days, 비트까지 동일)")
    if "--bench" in sys.argv:
        dates, daytype, visit, hist = make_hist(rng, 900)
        qs = [{"key7": i % 7, "holiday": i % 9 == 0, "rain": i % 3 == 0, "before": 17000 + 1800} for i in range(365)]
        for name, fn in (("baseline 900일", lambda f: _fast.baseline(dates, daytype, visit, 28, force=f)),
                         ("similar-days 365질문", lambda f: _fast.similar_days(hist, qs, force=f))):
            res = {}
            for f in ("rust", "python"):
                fn(f)
                t = time.perf_counter()
                for _ in range(5):
                    fn(f)
                res[f] = (time.perf_counter() - t) / 5 * 1000
            print(f"{name}: Rust {res['rust']:.1f} ms · Python {res['python']:.1f} ms · {res['python'] / res['rust']:.0f}배")


main()
