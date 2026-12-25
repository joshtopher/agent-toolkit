# evalkit

Replayable evals for AI agents. An agent can say it finished a job without checking that it
did, so evalkit grades the **result**, not the agent's account of it, and runs each task several
times because agents don't give the same answer twice.

- **Tasks** live in TOML files: an id, a prompt, which check grades it, how many trials, and any
  parameters the check needs.
- **Each trial** runs in a fresh temp folder, optionally a copy of a template folder such as a
  clean repo, so one trial can't leak into the next.
- **Checks** are plain Python functions you write. They return pass or fail and a reason.
- **The report** gives each task's pass rate and how many tasks passed every trial as Markdown
  for a README, and each trial's result and time taken as JSON lines for the record.

```toml
# evals/tasks/reviewer.toml
[[task]]
id = "reviewer-rejects-planted-lookahead"
prompt = "Review this strategy."
check = "rejected_for"
trials = 3
[task.params]
fixture = "planted_lookahead.py"
reason = "lookahead_bias"
```

```python
from evalkit import CheckResult, load_tasks, run_suite


def run_agent(task, workdir):
    return my_agent(task.prompt, **task.params)  # anything your agent returns


def rejected_for(task, output, workdir):
    ok = not output.approved and output.reason == task.params["reason"]
    return CheckResult(ok, f"got {output.reason}")


report = run_suite(load_tasks("evals/tasks"), run_agent, {"rejected_for": rejected_for})
print(report.to_markdown())
report.write_jsonl("runs/evals.jsonl")
```

A runner that raises counts as a failed trial, with the error as the reason.
