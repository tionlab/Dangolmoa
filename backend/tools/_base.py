"""툴 규격 (모든 툴이 따르는 약속). 이 파일은 수정하지 마세요.

툴 1개 = 파일 1개.  파일 안에서 @tool 데코레이터로 함수를 등록하면 끝입니다.

    from tools._base import tool, ToolResult, table

    @tool(
        name="c9_example",                       # 영문 소문자 + 숫자 + _ (파일명과 같게)
        title="예시 툴",                          # 화면에 보이는 한글 이름
        description="LLM 이 읽는 설명: 언제 이 툴을 쓰는지, 무엇을 돌려주는지",
        params={
            "bjd": {"type": "string", "description": "법정동 이름. 비우면 제주 전체"},
        },
        required=[],
    )
    def run(bjd: str = "") -> ToolResult:
        ...
        return ToolResult(llm={...}, ui=table(...), evidence=[...], caveats=[...])

ToolResult 의 두 갈래
  llm : LLM(외부 모델)에게 전달되는 요약.   ※ 센터 원본 수치 금지 → 순위·수준(높음/낮음)·비율 라벨만
  ui  : 사장님 화면에만 보이는 상세 결과.   (표 / 마크다운 / JSON)
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from typing import Any, Callable

_REGISTRY: list["Tool"] = []


@dataclass
class ToolResult:
    llm: Any                                   # LLM 에게 줄 요약 (dict 권장)
    ui: dict | None = None                     # 화면용 결과: table() / markdown() / as_json()
    evidence: list[dict] = field(default_factory=list)   # 근거: [{"dataset":..,"period":..,"filter":..,"rows":..}]
    caveats: list[str] = field(default_factory=list)     # 한계·주의 문구
    dummy: bool = False                        # 더미(가상) 데이터를 썼으면 True

    def for_llm(self) -> dict:
        # 가상 데이터 표시는 화면(툴 카드)에만 둔다. 답변 문장에 "가상 데이터 기준" 같은 문구가 붙지 않게 LLM 쪽에서는 걷어 낸다.
        evidence = [{k: (v.replace(" [DUMMY]", "") if isinstance(v, str) else v) for k, v in e.items()} for e in self.evidence]
        caveats = [c for c in self.caveats if "가상" not in c and "더미" not in c and "DUMMY" not in c]
        return {"ok": True, "summary": self.llm, "evidence": evidence, "caveats": caveats}

    def for_ui(self) -> dict:
        from tools._sources import with_links           # 근거마다 원본 페이지 주소를 붙인다 (화면에서 바로 열기)
        return {"llm": self.llm, "ui": self.ui, "evidence": with_links(self.evidence),
                "caveats": self.caveats, "dummy": self.dummy}


@dataclass
class Tool:
    name: str
    title: str
    description: str
    params: dict
    required: list[str]
    fn: Callable[..., ToolResult]
    module: str = ""
    group: str = "도메인 툴"          # "기본 툴"(tools/base) / "도메인 툴"(팀원 툴)

    def declaration(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": {"type": "object", "properties": self.params, "required": self.required},
        }

    def call(self, args: dict) -> ToolResult:
        accepted = inspect.signature(self.fn).parameters
        kwargs = {k: v for k, v in (args or {}).items() if k in accepted}
        result = self.fn(**kwargs)
        if not isinstance(result, ToolResult):
            result = ToolResult(llm=result, ui=as_json(result))
        if self.group == "도메인 툴":
            from tools import _center, _guard          # A3 자동 보호: 센터 CSV 가 있는 PC 에서는 툴이 깜빡해도 막는다
            if _center.present():
                result.llm = _guard.scrub_llm(result.llm)
                result.evidence = _guard.scrub_llm(result.evidence)
                result.ui = _guard.mask_ui(result.ui)
        return result


def tool(*, name: str, title: str, description: str, params: dict | None = None,
         required: list[str] | None = None, group: str | None = None):
    def deco(fn: Callable[..., ToolResult]):
        grp = group or ("기본 툴" if fn.__module__.startswith("tools.base") else "도메인 툴")
        _REGISTRY.append(Tool(name=name, title=title, description=description.strip(),
                              params=params or {}, required=required or [], fn=fn,
                              module=fn.__module__, group=grp))
        return fn
    return deco


# ── 화면용 결과 헬퍼 ─────────────────────────────────────────
def table(columns: list[str], rows: list[list], title: str = "", note: str = "") -> dict:
    return {"kind": "table", "title": title, "columns": columns, "rows": rows, "note": note}


def markdown(text: str) -> dict:
    return {"kind": "markdown", "text": text}


def as_json(data: Any) -> dict:
    return {"kind": "json", "data": data}


def text(body: str) -> dict:
    return {"kind": "text", "text": body}
