"""제주빅데이터센터 데이터 명세서(엑셀, 공개 자료) → center_spec.json 변환.

원본: https://jejudatahub.net/center/data  의 '데이터 명세서 다운로드' (데이터명세서_kr.xlsx)
실행: .venv/bin/python data/meta/build_center_spec.py <데이터명세서_kr.xlsx 경로>
"""
import json
import re
import sys
from pathlib import Path

import openpyxl

OUT = Path(__file__).resolve().parent / "center_spec.json"


def cells(row):
    return [str(v).strip() for v in row if v is not None and str(v).strip() != ""]


def main(path: str) -> None:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    index = {}
    for r in wb[wb.sheetnames[0]].iter_rows(values_only=True):
        v = cells(r)
        if v and re.match(r"^\d-\d{2}$", v[0]):
            # [id, (카테고리), 데이터명, 반출, 제공처]
            index[v[0]] = {"name": v[-3], "export": v[-2], "provider": v[-1]}

    out = []
    for sheet in wb.sheetnames[1:]:
        m = re.match(r"^(\d-\d{2})\s+(.*)$", sheet)
        if not m:
            continue
        sid = m.group(1)
        desc, category, cols, in_cols = "", "", [], False
        for r in wb[sheet].iter_rows(values_only=True):
            v = cells(r)
            if not v:
                continue
            if v[0] == "설명" and len(v) > 1:
                desc = v[1].replace("\n", " ")
            elif v[0] == "카테고리" and len(v) > 1:
                category = v[1]
            elif v[0] == "No" and len(v) > 2 and ("컬럼" in v[1] or "Column" in v[1]):
                in_cols = True
            elif in_cols:
                if not re.match(r"^\d+$", v[0]):
                    in_cols = False
                    continue
                cols.append({"en": v[1] if len(v) > 1 else "", "ko": v[2] if len(v) > 2 else "",
                             "type": v[3] if len(v) > 3 else "", "example": v[4] if len(v) > 4 else "",
                             "note": v[5] if len(v) > 5 else ""})
        cols = [c for c in cols if c["en"] not in ("pt_year", "pt_month")]   # 다운로드 CSV 에는 파티션 컬럼 없음
        pm = re.search(r"기간\s*[:：]\s*([^/]+?)(?:\s{2,}|\s*/|$)", desc)
        info = index.get(sid, {})
        out.append({
            "id": sid, "category": category, "name": info.get("name", m.group(2).strip()),
            "export": info.get("export", ""), "provider": info.get("provider", ""),
            "period": pm.group(1).strip() if pm else "", "description": desc[:400], "columns": cols,
        })
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{OUT.name}: {len(out)} datasets")


if __name__ == "__main__":
    main(sys.argv[1])
