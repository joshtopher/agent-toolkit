# agentcall

Calls Claude Code in headless mode (`claude -p`) and returns the schema-checked JSON answer.
It runs on whatever Claude Code is signed in to, so a Claude plan works with no API key.

```python
from agentcall import call_agent

result = call_agent(
    "Name one prime number above 100.",
    schema={"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]},
    tools=[],  # no tools at all: the agent can only answer
    cost_log="runs/agent_costs.jsonl",
    daily_cap=50,  # refuse new calls once 50 attempts are logged today
)
print(result.data["n"], result.cost_usd)
```

- `tools=[]` passes `--tools ""` so the agent has no built-in tools. Pass names to allow some.
- Each attempt, retries included, appends one line to `cost_log` with the time, label, duration and estimated cost.
- `daily_cap` counts today's lines in `cost_log` and raises `DailyCapExceeded` at the limit. It is checked only before a call's first attempt, so retries can go past it.
- A failed call (non-zero exit, `is_error`, or no `structured_output`) is retried, then raises `AgentCallError`.
- `runner` lets tests swap the subprocess for a fake.
- The prompt is sent on stdin, so long prompts work and nothing needs shell quoting on Windows.
