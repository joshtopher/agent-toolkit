# agent-toolkit

Building blocks for AI agents you can trust. Each package installs on its own and knows
nothing about the projects that use it. Agents built on these blocks live in their own repos,
such as [reviewbot](https://github.com/joshtopher/reviewbot).

| Package | Install name | What it does |
| --- | --- | --- |
| [`agentcall`](packages/agentcall) | `jf-agentcall` | Calls headless Claude Code (`claude -p`) and returns schema-checked JSON, with retries, a cost log and a daily cap |
| [`evalkit`](packages/evalkit) | `jf-evalkit` | Replayable agent evals: task files, repeated trials in clean workspaces, pass-rate reports |
| [`sandbox`](packages/sandbox) | `jf-sandbox` | Runs AI-written Python behind an import allowlist, banned calls, a timeout, no network and memory limits |
| [`signalkit`](packages/signalkit) | `jf-signalkit` | Outside data as dated signals: Wikipedia views, Polymarket odds, Congress trades, the pizza index |

## Using a package from another repo

While both repos sit side by side on your machine:

```toml
[project]
dependencies = ["jf-sandbox"]

[tool.uv.sources]
jf-sandbox = { path = "../agent-toolkit/packages/sandbox", editable = true }
```

Or install from GitHub, pinned to a commit (per-package release tags such as `sandbox-v0.1.0`
come next):

```toml
jf-sandbox = { git = "https://github.com/joshtopher/agent-toolkit", rev = "4ec8cc2", subdirectory = "packages/sandbox" }
```

## Rules every package follows

- Its own `pyproject.toml`, version, README and tests.
- Other code imports only what its `__init__.py` exports.
- No imports from any app or agent, and the building blocks never import each other.
  `import-linter` checks this in CI.
- Settings come in as arguments, never hard-coded for one project.

## Development

```bash
uv sync
uv run pytest packages
uv run ruff check .
uv run lint-imports
```
