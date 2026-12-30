"""bash · run_python — 명령·코드 실행 (작업 폴더 안 · 시간 제한 · 위험 명령 차단).

bash 는 실행 OS 를 자동으로 판단한다: Windows → PowerShell, Linux·macOS → bash.
환경변수에서 키·토큰·비밀번호는 빼고 실행한다.
"""
from __future__ import annotations

import os
import platform
import re
import signal
import subprocess
import sys
import time

from tools._base import ToolResult, text, tool
from agent.settings import DATA_DIR
from tools.base._common import SECRET_RE, WORKSPACE_DIR, clip, safe_env

OUT_LIMIT = 10000
BLOCKED = [
    r"\bsudo\b", r"(^|[;&|]\s*)su\s", r"\brm\s+-[a-zA-Z]*[rR][a-zA-Z]*\s+(/|~|\$HOME|\.\.)", r"\bmkfs", r"\bdd\s+if=",
    r"\b(shutdown|reboot|halt|poweroff)\b", r":\(\)\s*\{", r"\b(pkill|killall)\b", r"\bkill\s+-9\s+-?1\b",
    r"\bcrontab\b", r"\bsystemctl\b", r"\b(iptables|ufw|firewall-cmd)\b", r"\b(passwd|chpasswd|useradd|usermod|userdel)\b",
    r"\bchown\b", r"\bchmod\s+-R\b", r"\b(ssh|scp|sftp|ncat|telnet)\b", r"\bnc\s", r"(curl|wget)[^\n|]*\|\s*(ba|z)?sh",
    r"\b(nohup|disown|setsid)\b", r"Remove-Item[^\n]*-Recurse[^\n]*([A-Za-z]:\\|\$env:|~)",
    r"\b(Format-Volume|Stop-Computer|Restart-Computer|Set-ExecutionPolicy)\b",
    r"\.\.[/\\]", r"\bcd\s+(/|~|\.\.|[A-Za-z]:)", r"jeju-agent",     # 작업 폴더 밖으로 나가기 · 프로젝트 건드리기
]
# 파이썬 코드에서 막는 것 (분석용 실행만 허용)
PY_BLOCKED = [
    r"\bsubprocess\b", r"os\.(system|popen|exec\w*|spawn\w*|remove|unlink|rmdir|kill|chmod|chown)", r"shutil\.(rmtree|move)",
    r"\.unlink\(", r"\.rmdir\(", r"\bsocket\b", r"\bctypes\b", r"__import__", r"\beval\(", r"\bexec\(",
]


def _center_guard() -> None:
    """센터 PC(센터 자료가 있거나 센터 PC 로 정해짐)에서는 명령 · 파이썬 실행을 끈다.
    이 두 도구는 아무 파일이나 읽을 수 있고 출력이 그대로 AI 로 가서, 센터 비공개 원본이 외부 LLM 으로 나갈 수 있다
    (공고 · 운영진 안내: 「제주빅데이터센터의 비공개 원본 데이터가 외부 LLM API로 전송되지 않도록 구성」).
    파일 읽기 도구는 따로 막혀 있다 (센터 CSV 는 값 없이 컬럼 · 행 수만, tools/base/files.py)."""
    from tools import _center
    if _center.mode() == "on" or _center.present():
        raise PermissionError("센터 PC 에서는 센터 자료 보호를 위해 명령 · 파이썬 실행을 쓸 수 없습니다. 분석은 앱의 분석 도구로 해 주세요.")


def _check(command: str, patterns: list[str] = BLOCKED) -> None:
    from agent.settings import load_settings
    if not load_settings().exec_enabled:
        raise PermissionError("명령 실행이 꺼져 있습니다 (config.yaml base_tools.exec_enabled).")
    _center_guard()
    for pat in patterns:
        if re.search(pat, command, re.I):
            raise PermissionError(f"안전 규칙으로 막힌 명령입니다: /{pat}/")
    if SECRET_RE.search(command):
        raise PermissionError("비밀값 파일·키에 접근하는 명령은 실행할 수 없습니다.")


def _run(argv: list[str], timeout: int) -> dict:
    windows = platform.system() == "Windows"
    started = time.perf_counter()
    proc = subprocess.Popen(argv, cwd=WORKSPACE_DIR, env=safe_env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace", start_new_session=not windows)
    try:
        out, err = proc.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        if windows:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
        out, err = proc.communicate()
        timed_out = True
    return {"exit_code": proc.returncode, "timed_out": timed_out, "seconds": round(time.perf_counter() - started, 2),
            "stdout": clip(out, OUT_LIMIT), "stderr": clip(err, OUT_LIMIT // 2)}


def _timeout(value) -> int:
    from agent.settings import load_settings
    cap = load_settings().exec_timeout_sec
    return max(1, min(int(value or cap), cap))


@tool(
    name="bash",
    title="명령 실행",
    description=(
        "셸 명령을 실행한다. 실행 OS 를 자동 판단해 Windows 는 PowerShell, Linux·macOS 는 bash 로 실행한다. "
        "작업 폴더(workspace/)에서 실행되며 시간 제한이 있고 위험 명령은 막힌다. 파일 변환·압축·간단한 확인 작업에 사용."
    ),
    params={
        "command": {"type": "string", "description": "실행할 명령 (실행 OS 의 셸 문법)"},
        "timeout": {"type": "integer", "description": "제한 시간(초, 기본·최대 60)"},
    },
    required=["command"],
)
def bash(command: str, timeout: int = 0) -> ToolResult:
    _check(command)
    system = platform.system()
    if system == "Windows":
        shell, argv = "PowerShell", ["powershell", "-NoProfile", "-NonInteractive", "-Command", command]
    else:
        shell, argv = "bash", ["bash", "-c", command]
    res = _run(argv, _timeout(timeout))
    res.update(os=system, shell=shell)
    body = f"$ {command}\n{res['stdout']}" + (f"\n[stderr]\n{res['stderr']}" if res["stderr"] else "")
    body += f"\n[exit {res['exit_code']}{' · 시간 초과' if res['timed_out'] else ''} · {res['seconds']}s · {shell}]"
    return ToolResult(llm=res, ui=text(body))


@tool(
    name="run_python",
    title="파이썬 실행",
    description=(
        "파이썬 코드를 실행하고 출력(print)을 돌려준다. pandas 사용 가능. 알맞은 도메인 툴이 없는 간단한 계산·가공에 사용. "
        "작업 폴더(workspace/)에서 실행되며 데이터 폴더는 변수 DATA_DIR 로 읽을 수 있다 (예: pd.read_csv(DATA_DIR / 'dummy/...csv')). 센터 데이터 원본 값은 print 하지 말 것."
    ),
    params={
        "code": {"type": "string", "description": "실행할 파이썬 코드"},
        "timeout": {"type": "integer", "description": "제한 시간(초, 기본·최대 60)"},
    },
    required=["code"],
)
def run_python(code: str, timeout: int = 0) -> ToolResult:
    _check(code, PY_BLOCKED)
    runs = WORKSPACE_DIR / ".runs"
    runs.mkdir(parents=True, exist_ok=True)
    script = runs / f"run_{int(time.time() * 1000)}.py"
    prelude = f"from pathlib import Path\nDATA_DIR = Path({str(DATA_DIR)!r})\n"
    script.write_text(prelude + code, encoding="utf-8")
    res = _run([sys.executable, str(script)], _timeout(timeout))
    body = f"{res['stdout']}" + (f"\n[stderr]\n{res['stderr']}" if res["stderr"] else "")
    body += f"\n[exit {res['exit_code']}{' · 시간 초과' if res['timed_out'] else ''} · {res['seconds']}s]"
    return ToolResult(llm=res, ui=text(body))
