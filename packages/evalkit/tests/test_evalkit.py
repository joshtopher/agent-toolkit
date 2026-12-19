import json

import pytest
from evalkit import CheckResult, load_tasks, run_suite

TOML = """
[[task]]
id = "add"
prompt = "2+2"
check = "equals"
trials = 3
[task.params]
expected = 4

[[task]]
id = "flaky"
prompt = "coin"
check = "equals"
trials = 4
[task.params]
expected = 1
"""


def equals(task, output, workdir):
    return CheckResult(output == task.params["expected"], f"got {output}")


@pytest.fixture
def tasks(tmp_path):
    (tmp_path / "a.toml").write_text(TOML)
    return load_tasks(tmp_path)


def test_load_tasks(tasks):
    assert [t.id for t in tasks] == ["add", "flaky"]
    assert tasks[0].trials == 3 and tasks[0].params == {"expected": 4}


def test_pass_rates_and_report(tasks, tmp_path):
    calls = {"n": 0}

    def runner(task, workdir):
        if task.id == "add":
            return 4
        calls["n"] += 1
        return calls["n"] % 2  # 1, 0, 1, 0

    report = run_suite(tasks, runner, {"equals": equals})
    by_id = {r.task_id: r for r in report.tasks}
    assert by_id["add"].pass_rate == 1.0 and by_id["add"].all_passed
    assert by_id["flaky"].pass_rate == 0.5 and not by_id["flaky"].all_passed
    assert report.reliable == 1
    assert report.pass_rate == pytest.approx(5 / 7)
    assert "| flaky | 2/4 | 50% |" in report.to_markdown()
    out = tmp_path / "runs" / "evals.jsonl"
    report.write_jsonl(out)
    assert len(out.read_text().splitlines()) == 7
    assert json.loads(out.read_text().splitlines()[0])["task_id"] == "add"


def test_runner_crash_is_a_failed_trial(tasks):
    def runner(task, workdir):
        raise RuntimeError("agent fell over")

    report = run_suite(tasks[:1], runner, {"equals": equals}, trials=2)
    trial = report.tasks[0].trials[0]
    assert not trial.passed and trial.error and "agent fell over" in trial.detail


def test_each_trial_gets_a_clean_copy(tmp_path):
    template = tmp_path / "repo"
    template.mkdir()
    (template / "file.txt").write_text("clean")
    (tmp_path / "t.toml").write_text(
        '[[task]]\nid = "dirty"\nprompt = "p"\ncheck = "clean"\ntrials = 3\n'
    )

    def runner(task, workdir):
        before = (workdir / "file.txt").read_text()
        (workdir / "file.txt").write_text("dirty")
        return before

    def clean(task, output, workdir):
        return CheckResult(output == "clean")

    report = run_suite(
        load_tasks(tmp_path / "t.toml"), runner, {"clean": clean}, template_dir=template
    )
    assert report.tasks[0].all_passed


def test_unknown_check_and_bad_files(tmp_path):
    (tmp_path / "t.toml").write_text('[[task]]\nid = "x"\nprompt = "p"\ncheck = "nope"\n')
    with pytest.raises(ValueError, match="no check"):
        run_suite(load_tasks(tmp_path), lambda t, w: None, {})
    (tmp_path / "t.toml").write_text('[[task]]\nid = "x"\n')
    with pytest.raises(ValueError, match="missing"):
        load_tasks(tmp_path)
