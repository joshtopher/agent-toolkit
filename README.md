# agent-toolkit

Shared libraries for building AI agents you can trust. Each package installs on its own and
knows nothing about the projects that use it.

| Package | Install name | What it does |
| --- | --- | --- |
| [`agentcall`](packages/agentcall) | `jf-agentcall` | Calls headless Claude Code (`claude -p`) and returns schema-checked JSON, with retries, a cost log and a daily cap |
| [`sandbox`](packages/sandbox) | `jf-sandbox` | Runs AI-written Python behind an import allowlist, banned calls, a timeout, no network and memory limits |
| [`reviewbot`](packages/reviewbot) | `jf-reviewbot` | Reviewer agent: code plus report in, approve or reject with your own reason codes out |

`evalkit`, the agent test harness, joins next.

## Using a package from another repo

While both repos sit side by side on your machine:

```toml
[project]
dependencies = ["jf-sandbox"]

[tool.uv.sources]
jf-sandbox = { path = "../agent-toolkit/packages/sandbox", editable = true }
```

Once a package is tagged (for example `sandbox-v0.1.0`), pin the tag instead:

```toml
jf-sandbox = { git = "https://github.com/joshtopher/agent-toolkit", tag = "sandbox-v0.1.0", subdirectory = "packages/sandbox" }
```

## Rules every package follows

- Its own `pyproject.toml`, version, README and tests.
- Other code imports only what its `__init__.py` exports.
- No imports from any app. `reviewbot` builds on `agentcall`; `agentcall` and `sandbox` stand
  alone. `import-linter` checks this in CI.
- Settings come in as arguments, never hard-coded for one project.

## Development

```bash
uv sync
uv run pytest packages
uv run ruff check .
uv run lint-imports
```
