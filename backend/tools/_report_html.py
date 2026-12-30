"""화면용 결과 블록(_ui) → 인쇄용 HTML (A4 리포트). 브라우저의 인쇄 › PDF 로 저장한다. 밖에서 가져오는 파일이 없다(오프라인 PC 에서도 열림)."""
from __future__ import annotations

from html import escape as e

CSS = """
body{font-family:'Malgun Gothic','Apple SD Gothic Neo','Noto Sans KR',sans-serif;color:#1c2126;margin:0;background:#eff1f3;line-height:1.55;font-size:13px}
.sheet{max-width:820px;margin:20px auto;background:#fff;padding:36px 44px;border-radius:14px}
h1{font-size:25px;margin:0 0 4px}h2{font-size:17px;margin:30px 0 10px;padding-top:14px;border-top:2px solid #1c2126}h3{font-size:13.5px;margin:16px 0 6px}
.sub{color:#8b95a0;font-size:12px}.tag{display:inline-block;background:#e0f4f4;color:#0a7d84;border-radius:99px;padding:1px 10px;font-weight:700;font-size:11.5px;margin-right:6px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px}.stat{border:1px solid #e3e7eb;border-radius:10px;padding:9px 12px}
.stat b{font-size:19px;display:block}.stat span{color:#8b95a0;font-size:11.5px}
.bar{display:grid;grid-template-columns:150px 1fr 110px;gap:8px;align-items:center;margin:3px 0}.bar i{display:block;height:9px;border-radius:5px;background:#0e9ba3}
.bar .neg{background:#cc4b41}.bar em{font-style:normal;text-align:right;font-weight:700}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px}.card{border:1px solid #e3e7eb;border-radius:10px;padding:10px 12px;break-inside:avoid}
.card b{display:block;font-size:14px}.card ul{margin:4px 0 0;padding-left:16px}.card dl{margin:6px 0 0;font-size:12px;color:#47525d}
table{border-collapse:collapse;width:100%;font-size:12px}th,td{border-bottom:1px solid #e3e7eb;padding:4px 6px;text-align:left}th{background:#f6f7f9}
.notice{background:#e8eefb;color:#3c5fae;border-radius:8px;padding:7px 10px;margin:6px 0}.notice.warn{background:#fdf0e0;color:#a85c0c}
.note{color:#8b95a0;font-size:11.5px;margin-top:3px}.print{position:fixed;right:20px;top:20px;border:0;background:#20252b;color:#fff;border-radius:99px;padding:9px 18px;font-weight:700;cursor:pointer}
@media print{body{background:#fff}.sheet{margin:0;padding:0;max-width:none}.print{display:none}h2{break-after:avoid}}
"""


def _table(columns, rows, title="", note="") -> str:
    head = "".join(f"<th>{e(str(c))}</th>" for c in columns)
    body = "".join("<tr>" + "".join(f"<td>{e('' if v is None else str(v))}</td>" for v in r) + "</tr>" for r in rows)
    return (f"<h3>{e(title)}</h3>" if title else "") + f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>" + (f'<div class="note">{e(note)}</div>' if note else "")


def block(b: dict | None) -> str:
    """블록 하나 → HTML. 그래프(레이더 · 선 · 비교)는 인쇄에서 읽기 쉽게 표로 바꾼다."""
    if not b:
        return ""
    kind, title = b.get("kind"), b.get("title", "")
    if kind == "report":
        return "".join(block(x) for x in b.get("blocks", []))
    if kind == "notice":
        return f'<div class="notice {e(b.get("tone", ""))}">{e(b.get("text", ""))}</div>'
    if kind == "stats":
        return '<div class="stats">' + "".join(
            f'<div class="stat"><span>{e(str(s.get("label", "")))}</span><b>{e(str(s.get("value", "")))}{e(str(s.get("unit", "")))}</b><span>{e(str(s.get("sub", "")))}</span></div>'
            for s in b.get("items", [])) + "</div>"
    if kind == "bars":
        items = [i for i in b.get("items", []) if isinstance(i.get("value"), (int, float))]
        top = max((abs(i["value"]) for i in items), default=1) or 1
        rows = "".join(f'<div class="bar"><span>{e(str(i.get("label", "")))}</span><i class="{"neg" if i["value"] < 0 else ""}" style="width:{abs(i["value"]) / top * 100:.0f}%"></i>'
                       f'<em>{e(str(i.get("display", i["value"])))}</em></div>' for i in items)
        return f"<h3>{e(title)}</h3>{rows}"
    if kind == "compare":
        return _table(["항목", b.get("a_label", "A"), b.get("b_label", "B")],
                      [[i.get("label"), i.get("a_display", i.get("a")), i.get("b_display", i.get("b"))] for i in b.get("items", [])], title, b.get("note", ""))
    if kind == "radar":
        return _table(["지표", b.get("a_label") or "값", b.get("b_label") or "기준"],
                      [[a.get("label"), f'{a.get("value", 0):.0f}', "" if a.get("ref") is None else f'{a["ref"]:.0f}'] for a in b.get("axes", [])], title, b.get("note", ""))
    if kind == "lines":
        fmt = lambda v: "-" if v is None else f"{v:,.2f}" if isinstance(v, float) else str(v)  # noqa: E731
        return _table(["", *b.get("x", [])], [[s.get("label"), *map(fmt, s.get("points", []))] for s in b.get("series", [])], title, b.get("note", ""))
    if kind == "cards":
        cards = "".join(
            '<div class="card">' + (f'<span class="tag">{e(str(c["tag"]))}</span>' if c.get("tag") else "") + f'<b>{e(str(c.get("title", "")))}</b>'
            + ("<ul>" + "".join(f"<li>{e(str(x))}</li>" for x in c.get("lines", [])) + "</ul>" if c.get("lines") else "")
            + ("<dl>" + " · ".join(f"{e(str(k))} {e(str(v))}" for k, v in c.get("meta", [])) + "</dl>" if c.get("meta") else "") + "</div>"
            for c in b.get("items", []))
        return f"<h3>{e(title)}</h3><div class=\"cards\">{cards}</div>"
    if kind == "table":
        return _table(b.get("columns", []), b.get("rows", []), title, b.get("note", ""))
    return ""


def page(title: str, subtitle: str, sections: list[tuple[str, str, str]], evidence: list[list], footer: str) -> str:
    """sections: [(번호 · 제목, 한 줄 요약, 블록 HTML)]"""
    body = "".join(f"<h2>{e(name)}</h2><div class=\"sub\">{e(summary)}</div>{html}" for name, summary, html in sections)
    ev = _table(["분석", "데이터", "기간", "조건"], evidence, "근거 데이터")
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>{e(title)}</title><style>{CSS}</style></head><body>'
            f'<button class="print" onclick="window.print()">인쇄 · PDF 저장</button><div class="sheet"><h1>{e(title)}</h1><div class="sub">{e(subtitle)}</div>'
            f'{body}<h2>근거 · 한계</h2>{ev}<div class="note">{e(footer)}</div></div></body></html>')
