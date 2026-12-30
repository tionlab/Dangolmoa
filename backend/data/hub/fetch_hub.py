"""제주데이터허브 공개 API 받아 오기 → backend/data/hub/raw/api_*.json

키는 backend/.env 의 JEJU_HUB_PROJECT_KEY (허브 마이페이지 > 프로젝트 관리 > 프로젝트키). 저장소 · 제출 zip 에 넣지 않는다.
요청 주소: https://open.jejudatahub.net/api/proxy/{dataKey}/{projectKey}?startDate=..&endDate=..&number=쪽&limit=100

    python -m data.hub.fetch_hub            (backend 폴더에서)
받은 뒤 python -m data.hub.build_public 으로 툴이 읽는 정리본(public/*.csv)을 만든다.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
BASE = "https://open.jejudatahub.net/api/proxy"

# 이름 → (dataKey, 시작, 끝, 설명). 기간은 데이터가 있는 범위 안에서 최근 것.
APIS = {
    "float_pop": ("Daaa1t3at3tt8a8DD3t55538t35Dab1t", "20251001", "20251031", "읍면동 단위 내국인 유동인구 (허브 583)"),
    "tour_kor": ("bt11Daa5at1tat515DDtaa9D5aa99t11", "202401", "202412", "관광지별 내국인 유입자 수 (허브 591)"),
    "tour_for": ("12ta2a2t291tDbbabtbD9t1a219tbDbt", "202401", "202412", "관광지별 외국인 유입자 수 (허브 592)"),
    "tour_kor_all": ("bt11Daa5at1tat515DDtaa9D5aa99t11", "202101", "202510", "관광지별 내국인 유입자 수 여러 해 (허브 591) · D1 시즌"),
    "tour_for_all": ("12ta2a2t291tDbbabtbD9t1a219tbDbt", "202101", "202510", "관광지별 외국인 유입자 수 여러 해 (허브 592) · D1 시즌"),
    "bus_emd": ("bta5D55aD1bt7tD5a7a7ba1717a7a5tt", "20190901", "20190930", "읍면동별 버스 탑승자수 (허브 577)"),
    "visit_purpose": ("DtaDa0555D801Da508DbDtt5t1bat1ta", "201801", "202512", "방문목적별 입도객 현황 (허브 580) · D1"),
    "visit_nation": ("tbata552bat15Daa585t52D5a5t818t2", "202101", "202512", "국가별 입도객 현황 (허브 582) · D1"),
    "bus_station": ("DD11ab6a6t11D16baaa1a2tD26ata161", "", "", "버스 정류소 기본 정보 (허브 612) · 정류소 좌표 → 법정동"),
}


def _load_env() -> None:
    env = HERE.parents[1] / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def fetch(name: str, key: str) -> list[dict]:
    data_key, start, end, _ = APIS[name]
    rows, page = [], 1
    while True:
        dates = {"startDate": start, "endDate": end} if start else {}   # 기간이 없는 자료(정류소 정보 등)
        q = urllib.parse.urlencode({**dates, "number": page, "limit": 100})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(f"{BASE}/{data_key}/{key}?{q}", timeout=60) as r:
                    body = json.loads(r.read().decode("utf-8"))
                break
            except Exception as e:  # noqa: BLE001
                if attempt == 3:
                    raise RuntimeError(f"{name} {page}쪽 실패: {e}") from e
                time.sleep(2 + attempt * 3)
        rows += body.get("data") or []
        if not body.get("hasMore"):
            break
        page += 1
        time.sleep(0.15)
    return rows


GOODPRICE = "https://apis.data.go.kr/6510000/goodPriceStoreService/getGoodPirceStoreList"   # 공공데이터포털 15109183 (오퍼레이션 이름 철자가 원래 Pirce)


def fetch_goodprice() -> list[dict]:
    """제주특별자치도 제주시_착한가격업소 조회 서비스 (공공데이터포털). 키: DATA_GO_KR_SERVICE_KEY (인코딩된 일반 인증키)"""
    key = os.environ.get("DATA_GO_KR_SERVICE_KEY", "").strip()
    if not key:
        sys.exit("DATA_GO_KR_SERVICE_KEY 가 없습니다 (backend/.env).")
    rows, page = [], 1
    while True:
        url = f"{GOODPRICE}?serviceKey={key}&pageNo={page}&numOfRows=500&dataType=JSON"
        with urllib.request.urlopen(url, timeout=60) as r:
            body = json.loads(r.read().decode("utf-8"))["response"]["body"]
        items = (body.get("items") or {}).get("item") or []
        rows += items if isinstance(items, list) else [items]
        if not items or len(rows) >= int(body.get("totalCount", 0)):
            break
        page += 1
        time.sleep(0.2)
    return rows


def main(names: list[str]) -> None:
    _load_env()
    RAW.mkdir(parents=True, exist_ok=True)
    if not names or "goodprice" in names:
        rows = fetch_goodprice()
        meta = {"name": "goodprice", "title": "제주시 착한가격업소 (공공데이터포털 15109183)", "rows": len(rows),
                "fetched_at": time.strftime("%Y-%m-%d %H:%M")}
        (RAW / "api_goodprice.json").write_text(json.dumps({"meta": meta, "data": rows}, ensure_ascii=False), encoding="utf-8")
        print(f"goodprice: {len(rows):,}행")
        names = [n for n in names if n != "goodprice"]
        if not names and "goodprice" in sys.argv[1:]:
            return
    key = os.environ.get("JEJU_HUB_PROJECT_KEY", "").strip()
    if not key:
        sys.exit("JEJU_HUB_PROJECT_KEY 가 없습니다 (backend/.env).")
    for name in names or list(APIS):
        t = time.time()
        rows = fetch(name, key)
        meta = {"name": name, "title": APIS[name][3], "start": APIS[name][1], "end": APIS[name][2], "rows": len(rows),
                "fetched_at": time.strftime("%Y-%m-%d %H:%M")}
        (RAW / f"api_{name}.json").write_text(json.dumps({"meta": meta, "data": rows}, ensure_ascii=False), encoding="utf-8")
        print(f"{name}: {len(rows):,}행 ({time.time() - t:.0f}초)")


if __name__ == "__main__":
    main(sys.argv[1:])
