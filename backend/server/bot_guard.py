"""봇 차단 — robots.txt 를 지키지 않는 봇도 서버에서 강제로 막는다.

- 검색 · 수집 봇, 스크립트 HTTP 클라이언트(curl · wget · python-requests 등), 헤드리스 브라우저, 빈 User-Agent → 403
- LLM 에이전트(Claude · Codex · ChatGPT · Perplexity 등)는 통과
- 이 서버 안(127.0.0.1 · ::1)에서 오는 요청과 /robots.txt 는 통과 (내부 점검 · 예의 바른 봇이 규칙을 읽을 수 있게)
- 모든 응답에 X-Robots-Tag: noindex, nofollow
"""
from __future__ import annotations

import logging
import re

from starlette.requests import Request
from starlette.responses import PlainTextResponse

log = logging.getLogger("bot_guard")

LLM_AGENTS = re.compile(
    r"claude|anthropic|chatgpt|openai|gptbot|oai-searchbot|codex|perplexity|gemini|google-extended|bard|copilot|"
    r"mistral|cohere|deepseek|grok|xai-", re.I)
BOTS = re.compile(
    r"bot\b|bot/|bot;|crawl|spider|slurp|scrap|archiver|curl|wget|python-requests|python-urllib|aiohttp|httpx|"
    r"go-http-client|java/|okhttp|libwww|axios|node-fetch|undici|headless|phantomjs|selenium|puppeteer|playwright|"
    r"postman|insomnia|httpie|facebookexternalhit|embedly|whatsapp|telegram|discord|slack|skype|linkpreview|"
    r"uptime|pingdom|monitor|nmap|masscan|zgrab|nikto|sqlmap|nuclei|censys|shodan", re.I)
LOCAL = {"127.0.0.1", "::1", "localhost"}
NOINDEX = "noindex, nofollow, noarchive"


def blocked(user_agent: str, ip: str, path: str) -> bool:
    if ip in LOCAL or path in ("/robots.txt", "/mcp"):          # MCP 는 프로그램이 부르는 주소라 막지 않는다
        return False
    ua = (user_agent or "").strip()
    if LLM_AGENTS.search(ua):
        return False
    return not ua or bool(BOTS.search(ua))


async def middleware(request: Request, call_next):
    ua = request.headers.get("user-agent", "")
    ip = request.client.host if request.client else ""
    if blocked(ua, ip, request.url.path):
        log.info("봇 차단 %s %s %s", ip, request.url.path, ua[:120])
        return PlainTextResponse("자동화된 요청은 받지 않습니다.", status_code=403, headers={"X-Robots-Tag": NOINDEX})
    response = await call_next(request)
    response.headers["X-Robots-Tag"] = NOINDEX
    return response
