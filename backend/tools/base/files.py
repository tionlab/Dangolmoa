"""read_file · write_file · edit_file · list_files · grep — 파일 읽기·쓰기·찾기.

읽기: backend/workspace/ · backend/data/   쓰기: backend/workspace/ 만
센터 CSV(data/center/)는 값이 LLM 에 가지 않도록 구조(컬럼·행 수)만 전달하고 미리보기는 화면에만 보인다.
"""
from __future__ import annotations

import re

import pandas as pd

from tools._base import ToolResult, table, text, tool
from tools.base._common import ROOTS, SECRET_RE, clip, is_center, rel, resolve_path

TEXT_LIMIT = 20000


@tool(
    name="read_file",
    title="파일 읽기",
    description=(
        "파일을 읽는다. CSV·엑셀은 컬럼과 미리보기, PDF·텍스트는 본문을 돌려준다. "
        "경로는 workspace/ 기준 상대 경로 또는 data/... (예: data/dummy/card_usage_emd_v02_dummy.csv). "
        "센터 CSV(data/center/)는 컬럼·행 수만 알려 주고 값은 화면에만 보인다."
    ),
    params={
        "path": {"type": "string", "description": "파일 경로"},
        "offset": {"type": "integer", "description": "텍스트 파일: 시작 줄 (기본 0)"},
        "limit": {"type": "integer", "description": "텍스트 파일: 읽을 줄 수 (기본 300)"},
    },
    required=["path"],
)
def read_file(path: str, offset: int = 0, limit: int = 300) -> ToolResult:
    p = resolve_path(path)
    if not p.is_file():
        raise FileNotFoundError(f"파일이 없습니다: {path}")
    suffix = p.suffix.lower()
    center = is_center(p)

    if suffix in (".csv", ".tsv", ".xlsx", ".xls"):
        if suffix in (".xlsx", ".xls"):
            sheets = pd.ExcelFile(p).sheet_names
            df = pd.read_excel(p, sheet_name=sheets[0], nrows=2000, dtype=str)
            extra = {"sheets": sheets}
            n_rows = len(df)
        else:
            df = pd.read_csv(p, sep="\t" if suffix == ".tsv" else ",", nrows=2000, dtype=str, na_values=["NA"])
            with open(p, "rb") as f:
                n_rows = max(sum(1 for _ in f) - 1, 0)
            extra = {}
        head = df.head(20).fillna("")
        ui = table(list(df.columns), head.values.tolist(), title=f"{rel(p)} 미리보기 (전체 {n_rows:,}행)",
                   note="센터 데이터 — 값은 화면에만 표시" if center else "")
        llm = {"file": rel(p), "rows": n_rows, "columns": list(df.columns), **extra}
        if center:
            llm["notice"] = "센터 데이터: 값은 LLM 에 전달하지 않음 (분석은 도메인 툴로)"
        else:
            llm["preview"] = head.head(10).values.tolist()
        return ToolResult(llm=llm, ui=ui, evidence=[{"file": rel(p)}])

    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(p))
        body = "\n\n".join(f"[{i + 1}쪽]\n{(pg.extract_text() or '').strip()}" for i, pg in enumerate(reader.pages[:30]))
        body = clip(body, TEXT_LIMIT)
        return ToolResult(llm={"file": rel(p), "pages": len(reader.pages), "text": body},
                          ui=text(body[:4000]), evidence=[{"file": rel(p)}])

    if suffix in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"):
        info = {"file": rel(p), "bytes": p.stat().st_size, "note": "이미지는 내용 대신 파일 정보만 제공"}
        return ToolResult(llm=info, ui=text(str(info)))

    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    sel = lines[int(offset or 0): int(offset or 0) + int(limit or 300)]
    numbered = "\n".join(f"{i + 1 + int(offset or 0):>5}  {ln}" for i, ln in enumerate(sel))
    numbered = clip(numbered, TEXT_LIMIT)
    return ToolResult(llm={"file": rel(p), "total_lines": len(lines), "text": numbered},
                      ui=text(numbered[:6000]), evidence=[{"file": rel(p)}])


@tool(
    name="write_file",
    title="파일 쓰기",
    description="작업 폴더(workspace/) 안에 텍스트 파일을 만들거나 덮어쓴다. 리포트·결과·메모 저장에 사용.",
    params={
        "path": {"type": "string", "description": "workspace/ 기준 경로 (예: reports/노형동_진단.md)"},
        "content": {"type": "string", "description": "파일 내용"},
    },
    required=["path", "content"],
)
def write_file(path: str, content: str) -> ToolResult:
    p = resolve_path(path, write=True)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    info = {"file": rel(p), "chars": len(content)}
    return ToolResult(llm={"ok": True, **info}, ui=text(f"저장: {rel(p)} ({len(content):,}자)"))


@tool(
    name="edit_file",
    title="파일 수정",
    description="작업 폴더(workspace/) 파일에서 old_text 를 new_text 로 바꾼다. old_text 는 파일 안에서 한 번만 나와야 한다(replace_all=true 면 전부).",
    params={
        "path": {"type": "string", "description": "workspace/ 기준 경로"},
        "old_text": {"type": "string", "description": "바꿀 기존 내용 (정확히 일치)"},
        "new_text": {"type": "string", "description": "새 내용"},
        "replace_all": {"type": "boolean", "description": "전부 바꿀지 (기본 false)"},
    },
    required=["path", "old_text", "new_text"],
)
def edit_file(path: str, old_text: str, new_text: str, replace_all: bool = False) -> ToolResult:
    p = resolve_path(path, write=True)
    body = p.read_text(encoding="utf-8")
    n = body.count(old_text)
    if n == 0:
        raise ValueError("old_text 를 파일에서 찾지 못했습니다.")
    if n > 1 and not replace_all:
        raise ValueError(f"old_text 가 {n}번 나옵니다. 더 길게 지정하거나 replace_all=true 로 하세요.")
    p.write_text(body.replace(old_text, new_text), encoding="utf-8")
    return ToolResult(llm={"ok": True, "file": rel(p), "replaced": n if replace_all else 1},
                      ui=text(f"수정: {rel(p)} ({n if replace_all else 1}곳)"))


@tool(
    name="list_files",
    title="파일 찾기",
    description="폴더에서 파일 목록을 찾는다. root 는 workspace(작업 폴더) 또는 data(데이터 폴더). pattern 은 glob (예: **/*.csv).",
    params={
        "pattern": {"type": "string", "description": "glob 패턴 (기본 **/*)"},
        "root": {"type": "string", "enum": ["workspace", "data"], "description": "찾을 폴더 (기본 workspace)"},
    },
    required=[],
)
def list_files(pattern: str = "**/*", root: str = "workspace") -> ToolResult:
    base = ROOTS.get(root, ROOTS["workspace"])
    files = [f for f in sorted(base.glob(pattern or "**/*")) if f.is_file() and not SECRET_RE.search(str(f))][:200]
    rows = [[rel(f), f"{f.stat().st_size:,}"] for f in files]
    return ToolResult(llm={"root": root, "pattern": pattern, "count": len(rows), "files": [r[0] for r in rows]},
                      ui=table(["파일", "크기(byte)"], rows, title=f"{root}/{pattern}"))


@tool(
    name="grep",
    title="파일 내용 검색",
    description="폴더의 텍스트 파일에서 정규식으로 내용을 찾는다 (최대 100건). 센터 CSV 폴더는 검색하지 않는다.",
    params={
        "pattern": {"type": "string", "description": "찾을 정규식"},
        "root": {"type": "string", "enum": ["workspace", "data"], "description": "찾을 폴더 (기본 workspace)"},
        "glob": {"type": "string", "description": "대상 파일 glob (기본 **/*)"},
    },
    required=["pattern"],
)
def grep(pattern: str, root: str = "workspace", glob: str = "**/*") -> ToolResult:
    rx = re.compile(pattern)
    base = ROOTS.get(root, ROOTS["workspace"])
    hits = []
    for f in sorted(base.glob(glob or "**/*")):
        if not f.is_file() or is_center(f) or SECRET_RE.search(str(f)) or f.stat().st_size > 5_000_000:
            continue
        try:
            for i, line in enumerate(f.read_text(encoding="utf-8", errors="strict").splitlines(), 1):
                if rx.search(line):
                    hits.append(f"{rel(f)}:{i}: {line[:200]}")
                    if len(hits) >= 100:
                        break
        except UnicodeDecodeError:
            continue
        if len(hits) >= 100:
            break
    body = "\n".join(hits) or "(찾은 내용 없음)"
    return ToolResult(llm={"pattern": pattern, "count": len(hits), "matches": hits}, ui=text(body))
