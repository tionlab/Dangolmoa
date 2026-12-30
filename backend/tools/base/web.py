"""web_search · web_fetch — 웹 검색과 웹 페이지 읽기."""
from __future__ import annotations

import html
import ipaddress
import re
import socket
import urllib.parse
import urllib.request

from tools._base import ToolResult, markdown, text, tool
from tools.base._common import clip

UA = "Mozilla/5.0 (compatible; JejuStoreAgent/0.1; +https://github.com/tionlab/Dangolmoa)"


@tool(
    name="web_search",
    title="웹 검색",
    description=(
        "웹을 검색해 최신 기사 · 웹문서 · 블로그의 제목 · 요약 · 날짜 · 링크를 돌려준다. 최신 트렌드·뉴스·축제·정책·가격처럼 "
        "데이터 툴에 없는 바깥 정보가 필요할 때 사용. 결과를 읽고 핵심만 정리해 답하고 출처 링크를 함께 준다. "
        "센터 데이터 수치는 검색어에 넣지 말 것."
    ),
    params={"query": {"type": "string", "description": "검색어 (예: '2026 제주 카페 트렌드')"}},
    required=["query"],
)
def web_search(query: str) -> ToolResult:
    """네이버 검색(뉴스 · 웹문서 · 블로그). 무료 키에서도 되고 PC 에서 바로 부른다 (Gemini 의 구글 검색 연동은 유료 등급 전용)"""
    from tools import _naver

    found, failed = [], []
    for kind, n in (("news", 6), ("webkr", 6), ("blog", 4)):
        try:
            for it in _naver.search(kind, query, display=n, sort="sim"):
                found.append({**it, "source": it["source"] if kind != "webkr" else "웹문서"})
        except RuntimeError as e:
            failed.append(str(e)[:80])
    seen, results = set(), []
    for it in found:
        if it["link"] and it["link"] not in seen:
            seen.add(it["link"])
            results.append({"title": it["title"], "source": it["source"], "date": it.get("date") or "",
                            "summary": it["summary"][:200], "url": it["link"]})
    if not results:
        msg = "웹 검색 결과를 가져오지 못했습니다." + (f" ({failed[0]})" if failed else "")
        return ToolResult(llm={"query": query, "error": msg}, ui=text(msg), caveats=["네이버 검색 키가 필요합니다."])
    lines = "\n".join(f"- [{r['title']}]({r['url']}) · {r['source']}{(' · ' + r['date']) if r['date'] else ''}" for r in results[:12])
    return ToolResult(
        llm={"query": query, "results": results[:12]},
        ui=markdown(f"**「{query}」 검색 결과**\n{lines}"),
        evidence=[{"source": "네이버 검색 (뉴스 · 웹문서 · 블로그)", "query": query, "url": r["url"]} for r in results[:5]],
        caveats=["검색 결과의 제목 · 요약만 읽었습니다. 자세한 내용은 링크에서 확인하세요."],
    )


def _check_url(url: str) -> None:
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("http/https 주소만 읽을 수 있습니다.")
    for info in socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80)):
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise PermissionError("내부망·로컬 주소는 읽을 수 없습니다.")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _html_to_text(raw: str) -> tuple[str, str]:
    m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.S | re.I)
    title = html.unescape(m.group(1).strip()) if m else ""
    raw = re.sub(r"<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"<(br|/p|/div|/li|/tr|/h\d|/section|/article)[^>]*>", "\n", raw, flags=re.I)
    body = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    body = re.sub(r"[ \t\r\f\v]+", " ", body)
    body = re.sub(r"\n\s*\n+", "\n", body).strip()
    return title, body


@tool(
    name="web_fetch",
    title="웹 페이지 읽기",
    description="URL 의 본문 텍스트를 읽어 온다. 검색 결과 링크나 공공데이터 안내 페이지의 실제 내용을 확인할 때 사용.",
    params={
        "url": {"type": "string", "description": "읽을 주소 (http/https)"},
        "max_chars": {"type": "integer", "description": "돌려받을 최대 글자 수 (기본 8000)"},
    },
    required=["url"],
)
def web_fetch(url: str, max_chars: int = 0) -> ToolResult:
    from agent.settings import load_settings

    limit = int(max_chars or load_settings().web_fetch_max_chars)
    _check_url(url)
    opener = urllib.request.build_opener(_SafeRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko,en;q=0.8"})
    with opener.open(req, timeout=20) as r:
        ctype = r.headers.get_content_type()
        charset = r.headers.get_content_charset() or "utf-8"
        raw = r.read(3_000_000).decode(charset, errors="replace")
        final_url = r.geturl()
    title, body = _html_to_text(raw) if "html" in ctype else ("", raw)
    body = clip(body, limit)
    return ToolResult(
        llm={"url": final_url, "title": title, "content_type": ctype, "text": body},
        ui=text(f"{title}\n{final_url}\n\n{body[:3000]}"),
        evidence=[{"source": final_url}],
    )
