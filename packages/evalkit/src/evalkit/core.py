from __future__ import annotations

import json
import shutil
import tempfile
import time
import tomllib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Task:
    id: str
    prompt: str
    check: str
    trials: int = 3
    params: dict[str, Any] = field(default_factory=dict)
    tags: tuple[str, ...] = ()


@dataclass
class CheckResult:
    passed: bool
    detail: str = ""


@dataclass
class TrialResult:
    task_id: str
    trial: int
    passed: bool
    detail: str
    duration_s: float
    error: bool = False


@dataclass
class TaskReport:
    task_id: str
    trials: list[TrialResult]

    @property
    def passes(self) -> int:
        return sum(t.passed for t in self.trials)

    @property
    def pass_rate(self) -> float:
        return self.passes / len(self.trials) if self.trials else 0.0

    @property
    def all_passed(self) -> bool:
        return bool(self.trials) and all(t.passed for t in self.trials)


@dataclass
class SuiteReport:
    tasks: list[TaskReport]
    started: str
    duration_s: float

    @property
    def pass_rate(self) -> float:
        """Share of all trials that passed."""
        trials = [t for r in self.tasks for t in r.trials]
        return sum(t.passed for t in trials) / len(trials) if trials else 0.0

    @property
    def reliable(self) -> int:
        """Tasks that passed on every trial."""
        return sum(r.all_passed for r in self.tasks)

    def to_markdown(self) -> str:
        lines = [
            f"{len(self.tasks)} tasks, {self.pass_rate:.0%} of trials passed, "
            f"{self.reliable} of {len(self.tasks)} tasks passed every trial.",
            "",
            "| Task | Passed | Pass rate |",
            "| --- | --- | --- |",
        ]
        for r in self.tasks:
            lines.append(f"| {r.task_id} | {r.passes}/{len(r.trials)} | {r.pass_rate:.0%} |")
        return "\n".join(lines)

    def write_jsonl(self, path: str | Path) -> None:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("a", encoding="utf-8") as f:
            for r in self.tasks:
                for t in r.trials:
                    f.write(json.dumps({"run_started": self.started, **asdict(t)}) + "\n")


def _task_from(raw: Mapping[str, Any], source: Path) -> Task:
    missing = {"id", "prompt", "check"} - set(raw)
    if missing:
        raise ValueError(f"{source}: task is missing {sorted(missing)}")
    trials = int(raw.get("trials", 3))
    if trials < 1:
        raise ValueError(f"{source}: task {raw['id']} needs at least 1 trial")
    return Task(
        id=str(raw["id"]),
        prompt=str(raw["prompt"]),
        check=str(raw["check"]),
        trials=trials,
        params=dict(raw.get("params", {})),
        tags=tuple(raw.get("tags", ())),
    )


def load_tasks(path: str | Path) -> list[Task]:
    """Load tasks from one TOML file or every *.toml file in a folder (sorted by name).

    Each file holds one or more [[task]] tables.
    """
    root = Path(path)
    files = sorted(root.glob("*.toml")) if root.is_dir() else [root]
    tasks: list[Task] = []
    for file in files:
        data = tomllib.loads(file.read_text(encoding="utf-8"))
        tasks += [_task_from(raw, file) for raw in data.get("task", [])]
    ids = [t.id for t in tasks]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"duplicate task ids: {sorted(dupes)}")
    return tasks


Runner = Callable[[Task, Path], Any]
Check = Callable[[Task, Any, Path], CheckResult]


def run_suite(
    tasks: Iterable[Task],
    runner: Runner,
    checks: Mapping[str, Check],
    *,
    trials: int | None = None,
    template_dir: str | Path | None = None,
    on_trial: Callable[[TrialResult], None] | None = None,
) -> SuiteReport:
    """Run every task `trials` times (or each task's own count) and grade each result.

    Every trial gets a fresh temp folder, a copy of `template_dir` when one is given.
    """
    tasks = list(tasks)
    unknown = {t.check for t in tasks} - set(checks)
    if unknown:
        raise ValueError(f"no check registered for: {sorted(unknown)}")
    started = datetime.now(UTC).isoformat(timespec="seconds")
    suite_start = time.monotonic()
    reports = []
    for task in tasks:
        results = []
        for n in range(1, (trials or task.trials) + 1):
            with tempfile.TemporaryDirectory(prefix=f"evalkit-{task.id}-") as tmp:
                workdir = Path(tmp) / "work"
                if template_dir:
                    shutil.copytree(template_dir, workdir)
                else:
                    workdir.mkdir()
                start = time.monotonic()
                try:
                    output = runner(task, workdir)
                    verdict = checks[task.check](task, output, workdir)
                    result = TrialResult(
                        task.id,
                        n,
                        bool(verdict.passed),
                        verdict.detail,
                        round(time.monotonic() - start, 2),
                    )
                except Exception as exc:  # a crash is a failed trial, not a crashed suite
                    result = TrialResult(
                        task.id,
                        n,
                        False,
                        f"{type(exc).__name__}: {exc}",
                        round(time.monotonic() - start, 2),
                        error=True,
                    )
            results.append(result)
            if on_trial:
                on_trial(result)
        reports.append(TaskReport(task.id, results))
    return SuiteReport(reports, started, round(time.monotonic() - suite_start, 2))
