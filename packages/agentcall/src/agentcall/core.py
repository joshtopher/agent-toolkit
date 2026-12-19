from __future__ import annotations

import json
import shutil
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

Runner = Callable[[list[str], str, str | None, float], subprocess.CompletedProcess]


class AgentCallError(RuntimeError):
    """The agent call failed after every retry."""


class DailyCapExceeded(AgentCallError):
    """Today's call count in the cost log has reached the cap."""


@dataclass
class AgentResult:
    data: dict[str, Any]
    cost_usd: float | None
    duration_s: float
    attempts: int
    raw: dict[str, Any] = field(repr=False, default_factory=dict)


def build_command(
    *,
    schema: dict[str, Any],
    tools: Sequence[str] | None = None,
    allowed_tools: Sequence[str] | None = None,
    system_prompt: str | None = None,
    model: str | None = None,
    claude_bin: str = "claude",
) -> list[str]:
    # The prompt goes in on stdin, not the command line: no length limit and no quoting
    # trouble on Windows.
    cmd = [
        shutil.which(claude_bin) or claude_bin,
        "-p",
        "--output-format",
        "json",
        "--json-schema",
        json.dumps(schema),
        "--no-session-persistence",
        "--permission-mode",
        "dontAsk",
    ]
    if tools is not None:
        cmd += ["--tools", ",".join(tools)]
    if allowed_tools:
        cmd += ["--allowedTools", ",".join(allowed_tools)]
    if system_prompt:
        cmd += ["--append-system-prompt", system_prompt]
    if model:
        cmd += ["--model", model]
    return cmd


def _default_runner(cmd: list[str], prompt: str, cwd: str | None, timeout_s: float):
    return subprocess.run(
        cmd,
        input=prompt,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=timeout_s,
        check=False,
    )


def calls_today(cost_log: str | Path | None, now: datetime | None = None) -> int:
    if cost_log is None:
        return 0
    path = Path(cost_log)
    if not path.exists():
        return 0
    today = (now or datetime.now(UTC)).date().isoformat()
    count = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            if json.loads(line).get("ts", "").startswith(today):
                count += 1
        except json.JSONDecodeError:
            continue
    return count


def _log(cost_log: str | Path | None, entry: dict[str, Any]) -> None:
    if cost_log is None:
        return
    path = Path(cost_log)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def _parse(proc: subprocess.CompletedProcess) -> tuple[dict[str, Any] | None, dict, str]:
    if proc.returncode != 0:
        return None, {}, f"exit {proc.returncode}: {(proc.stderr or proc.stdout)[-500:]}"
    try:
        raw = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None, {}, f"output was not JSON: {proc.stdout[-300:]}"
    if raw.get("is_error"):
        return None, raw, f"agent reported an error: {str(raw.get('result'))[-300:]}"
    data = raw.get("structured_output")
    if not isinstance(data, dict):
        return None, raw, "no structured_output in the response"
    return data, raw, ""


def call_agent(
    prompt: str,
    *,
    schema: dict[str, Any],
    tools: Sequence[str] | None = None,
    allowed_tools: Sequence[str] | None = None,
    system_prompt: str | None = None,
    model: str | None = None,
    cwd: str | Path | None = None,
    retries: int = 2,
    timeout_s: float = 600,
    cost_log: str | Path | None = None,
    daily_cap: int | None = None,
    label: str = "agent",
    claude_bin: str = "claude",
    runner: Runner | None = None,
) -> AgentResult:
    """Run one headless Claude Code call and return its structured output.

    Raises DailyCapExceeded before calling if today's logged calls reached daily_cap,
    and AgentCallError if every attempt fails.
    """
    if daily_cap is not None and calls_today(cost_log) >= daily_cap:
        raise DailyCapExceeded(f"daily cap of {daily_cap} calls reached")

    cmd = build_command(
        schema=schema,
        tools=tools,
        allowed_tools=allowed_tools,
        system_prompt=system_prompt,
        model=model,
        claude_bin=claude_bin,
    )
    run = runner or _default_runner
    last_error = ""
    for attempt in range(1, retries + 2):
        start = time.monotonic()
        try:
            proc = run(cmd, prompt, str(cwd) if cwd else None, timeout_s)
            data, raw, error = _parse(proc)
        except subprocess.TimeoutExpired:
            data, raw, error = None, {}, f"timed out after {timeout_s}s"
        except FileNotFoundError:
            raise AgentCallError(
                f"'{claude_bin}' not found. Install Claude Code and sign in first."
            ) from None
        duration = time.monotonic() - start
        cost = raw.get("total_cost_usd") if raw else None
        _log(
            cost_log,
            {
                "ts": datetime.now(UTC).isoformat(timespec="seconds"),
                "label": label,
                "attempt": attempt,
                "ok": data is not None,
                "duration_s": round(duration, 2),
                "cost_usd": cost,
                "error": error or None,
            },
        )
        if data is not None:
            return AgentResult(
                data=data, cost_usd=cost, duration_s=duration, attempts=attempt, raw=raw
            )
        last_error = error
    raise AgentCallError(f"{label} failed after {retries + 1} attempts: {last_error}")
