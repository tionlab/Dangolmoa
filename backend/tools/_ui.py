"""화면용 결과 블록 (작업 화면 · 채팅 툴 카드 공용).

report(...) 안에 블록을 순서대로 담으면 화면이 카드 · 막대 · 레이더 등으로 그려 준다.
  stats   숫자 타일          bars    가로 막대          compare 두 값 비교 막대
  radar   레이더             lines   월별 선 그래프      cards   제안 카드
  notice  안내 줄            table   표 (tools._base.table)
여기 담는 값은 화면 전용이다. LLM 에게는 가지 않는다.
"""
from __future__ import annotations


def report(title: str, blocks: list, summary: str = "") -> dict:
    return {"kind": "report", "title": title, "summary": summary, "blocks": [b for b in blocks if b]}


def stat(label: str, value, unit: str = "", sub: str = "", tone: str = "") -> dict:
    return {"label": label, "value": value, "unit": unit, "sub": sub, "tone": tone}


def stats(items: list[dict]) -> dict:
    return {"kind": "stats", "items": items}


def bars(title: str, items: list[dict], note: str = "") -> dict:
    """items: [{"label", "value"(막대 길이), "display"(오른쪽 글자), "tone"}]  — value 는 음수 가능"""
    return {"kind": "bars", "title": title, "items": items, "note": note}


def compare(title: str, a_label: str, b_label: str, items: list[dict], note: str = "", shared: bool = False) -> dict:
    """items: [{"label", "a", "b", "a_display", "b_display"}]  — shared=True 면 모든 줄이 같은 눈금을 쓴다(비중 비교용)"""
    return {"kind": "compare", "title": title, "a_label": a_label, "b_label": b_label, "items": items, "note": note,
            "shared": shared}


def radar(title: str, axes: list[dict], a_label: str = "", b_label: str = "", note: str = "") -> dict:
    """axes: [{"label", "value"(0~100), "ref"(0~100, 선택)}]"""
    return {"kind": "radar", "title": title, "axes": axes, "a_label": a_label, "b_label": b_label, "note": note}


def lines(title: str, x: list[str], series: list[dict], note: str = "") -> dict:
    """series: [{"label", "points": [..]}]"""
    return {"kind": "lines", "title": title, "x": x, "series": series, "note": note}


def cards(title: str, items: list[dict], note: str = "") -> dict:
    """items: [{"tag", "title", "lines": [..], "meta": [[이름, 값], ..], "tone"}]"""
    return {"kind": "cards", "title": title, "items": items, "note": note}


def notice(text: str, tone: str = "info") -> dict | None:
    return {"kind": "notice", "text": text, "tone": tone} if text else None


# ── 글자 모양 ──
def man(won: float) -> str:
    """원 → '1,234만원'"""
    return f"{won / 1e4:,.0f}만원"


def pct(x: float | None, signed: bool = True) -> str:
    if x is None or x != x:
        return "-"
    return f"{x:+.1f}%" if signed else f"{x:.0f}%"


EXPORT_NOTE = "가공 결과만 반출 가능 · 10 미만 값 가림"
