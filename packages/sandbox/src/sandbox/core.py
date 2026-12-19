from __future__ import annotations

import ast
import os
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

BANNED_NAMES = frozenset(
    {
        "eval",
        "exec",
        "compile",
        "open",
        "input",
        "__import__",
        "breakpoint",
        "globals",
        "locals",
        "vars",
        "getattr",
        "setattr",
        "delattr",
        "help",
        "exit",
        "quit",
        "memoryview",
    }
)

# File and process access through allowed libraries (pandas, numpy and friends).
BANNED_ATTRIBUTES = frozenset(
    {
        "to_csv",
        "to_pickle",
        "to_parquet",
        "to_excel",
        "to_sql",
        "to_hdf",
        "to_feather",
        "to_json",
        "to_html",
        "to_latex",
        "to_xml",
        "to_stata",
        "to_clipboard",
        "to_markdown",
        "to_orc",
        "tofile",
        "fromfile",
        "load",
        "loads",
        "save",
        "savez",
        "savez_compressed",
        "savetxt",
        "loadtxt",
        "genfromtxt",
        "memmap",
        "system",
        "popen",
    }
)


@dataclass
class SandboxResult:
    ok: bool
    output: str | None = None
    error: str | None = None
    violations: list[str] = field(default_factory=list)
    timed_out: bool = False
    returncode: int | None = None
    stderr: str = ""


def _root(name: str) -> str:
    return name.split(".")[0]


def check_source(source: str, allowed_imports: Iterable[str]) -> list[str]:
    """Return a list of rule violations in `source`; empty means it passes."""
    allowed = set(allowed_imports)
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"syntax error on line {exc.lineno}: {exc.msg}"]
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _root(alias.name) not in allowed:
                    problems.append(f"line {node.lineno}: import {alias.name} is not allowed")
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                problems.append(f"line {node.lineno}: relative imports are not allowed")
            elif _root(node.module or "") not in allowed:
                problems.append(f"line {node.lineno}: import from {node.module} is not allowed")
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            problems.append(f"line {node.lineno}: {node.id} is not allowed")
        elif isinstance(node, ast.Name) and node.id.startswith("__") and node.id != "__name__":
            problems.append(f"line {node.lineno}: {node.id} is not allowed")
        elif isinstance(node, ast.Attribute):
            attr = node.attr
            if attr.startswith("__"):
                problems.append(f"line {node.lineno}: dunder attribute {attr} is not allowed")
            elif attr in BANNED_ATTRIBUTES or attr.startswith("read_"):
                problems.append(f"line {node.lineno}: .{attr} is not allowed (file access)")
    return problems


_HARNESS = r"""
import importlib.util, socket, sys

def _blocked(*args, **kwargs):
    raise PermissionError("network access is blocked in the sandbox")

socket.socket = _blocked
socket.create_connection = _blocked
socket.getaddrinfo = _blocked
socket.socketpair = _blocked

def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

driver = _load("sandbox_driver", sys.argv[1])
candidate = _load("candidate", sys.argv[2])
text = sys.stdin.read()
out = driver.main(candidate, text)
if not isinstance(out, str):
    raise TypeError("driver.main must return a str")
with open(sys.argv[3], "w", encoding="utf-8") as f:
    f.write(out)
"""


def _limits(memory_mb: int, cpu_s: int):
    if os.name != "posix":
        return None

    def apply():  # runs in the child before exec
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s))
        try:
            limit = memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        except (ValueError, OSError):
            pass  # macOS can refuse RLIMIT_AS

    return apply


def run_untrusted(
    source: str,
    driver_source: str,
    input_text: str = "",
    *,
    allowed_imports: Iterable[str] = (),
    timeout_s: float = 30,
    memory_mb: int = 2048,
    python: str | None = None,
) -> SandboxResult:
    """Check `source`, then run it in a subprocess through trusted `driver_source`.

    The driver must define `main(module, input_text) -> str`.
    """
    violations = check_source(source, allowed_imports)
    if violations:
        return SandboxResult(ok=False, error="static check failed", violations=violations)

    with tempfile.TemporaryDirectory(prefix="sandbox-") as tmp:
        work = Path(tmp)
        (work / "harness.py").write_text(_HARNESS, encoding="utf-8")
        (work / "driver.py").write_text(driver_source, encoding="utf-8")
        (work / "candidate.py").write_text(source, encoding="utf-8")
        result_file = work / "result.txt"
        env = {k: v for k, v in os.environ.items() if k in {"PATH", "SYSTEMROOT", "TEMP", "TMP"}}
        cmd = [
            python or sys.executable,
            "-I",
            str(work / "harness.py"),
            str(work / "driver.py"),
            str(work / "candidate.py"),
            str(result_file),
        ]
        try:
            proc = subprocess.run(
                cmd,
                input=input_text,
                capture_output=True,
                text=True,
                cwd=work,
                env=env,
                timeout=timeout_s,
                preexec_fn=_limits(memory_mb, int(timeout_s) + 1),
                check=False,
            )
        except subprocess.TimeoutExpired:
            return SandboxResult(ok=False, error=f"timed out after {timeout_s}s", timed_out=True)
        if proc.returncode != 0 or not result_file.exists():
            tail = proc.stderr.strip().splitlines()[-1:] or ["no output"]
            return SandboxResult(
                ok=False, error=tail[0], returncode=proc.returncode, stderr=proc.stderr[-2000:]
            )
        return SandboxResult(
            ok=True,
            output=result_file.read_text(encoding="utf-8"),
            returncode=0,
            stderr=proc.stderr[-2000:],
        )
