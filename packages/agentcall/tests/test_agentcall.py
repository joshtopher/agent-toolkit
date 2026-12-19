import json
import subprocess

import pytest
from agentcall import AgentCallError, DailyCapExceeded, build_command, call_agent

SCHEMA = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}


def fake(outputs):
    calls = []

    def runner(cmd, prompt, cwd, timeout_s):
        calls.append(cmd)
        runner.prompts.append(prompt)
        out = outputs[min(len(calls), len(outputs)) - 1]
        if isinstance(out, Exception):
            raise out
        code, body = out
        return subprocess.CompletedProcess(cmd, code, stdout=body, stderr="boom")

    runner.calls = calls
    runner.prompts = []
    return runner


def ok(n=7, cost=0.01):
    return 0, json.dumps({"is_error": False, "structured_output": {"n": n}, "total_cost_usd": cost})


def test_command_has_schema_and_no_tools():
    cmd = build_command(schema=SCHEMA, tools=[], claude_bin="no-such-claude")
    assert cmd[:2] == ["no-such-claude", "-p"]
    assert cmd[cmd.index("--json-schema") + 1] == json.dumps(SCHEMA)
    assert cmd[cmd.index("--tools") + 1] == ""


def test_returns_structured_output_and_logs(tmp_path):
    log = tmp_path / "costs.jsonl"
    runner = fake([ok()])
    result = call_agent("hi", schema=SCHEMA, runner=runner, cost_log=log, label="t")
    assert result.data == {"n": 7}
    assert runner.prompts == ["hi"]
    assert "hi" not in runner.calls[0]
    assert result.cost_usd == 0.01
    entry = json.loads(log.read_text().strip())
    assert entry["label"] == "t" and entry["ok"] is True


def test_retries_then_succeeds():
    runner = fake([(1, ""), (0, json.dumps({"is_error": True, "result": "rate"})), ok()])
    result = call_agent("hi", schema=SCHEMA, runner=runner, retries=2)
    assert result.attempts == 3
    assert len(runner.calls) == 3


def test_missing_structured_output_fails():
    runner = fake([(0, json.dumps({"is_error": False, "result": "no"}))])
    with pytest.raises(AgentCallError):
        call_agent("hi", schema=SCHEMA, runner=runner, retries=0)


def test_timeout_counts_as_failure():
    runner = fake([subprocess.TimeoutExpired("claude", 1)])
    with pytest.raises(AgentCallError, match="timed out"):
        call_agent("hi", schema=SCHEMA, runner=runner, retries=0, timeout_s=1)


def test_daily_cap(tmp_path):
    log = tmp_path / "costs.jsonl"
    call_agent("hi", schema=SCHEMA, runner=fake([ok()]), cost_log=log, daily_cap=1)
    with pytest.raises(DailyCapExceeded):
        call_agent("hi", schema=SCHEMA, runner=fake([ok()]), cost_log=log, daily_cap=1)
