"""Replayable agent evals with repeated trials and pass-rate reports."""

from evalkit.core import (
    CheckResult,
    SuiteReport,
    Task,
    TaskReport,
    TrialResult,
    load_tasks,
    run_suite,
)

__all__ = [
    "CheckResult",
    "SuiteReport",
    "Task",
    "TaskReport",
    "TrialResult",
    "load_tasks",
    "run_suite",
]
__version__ = "0.1.0"
