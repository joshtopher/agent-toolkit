import os

import pytest
from sandbox import check_source, run_untrusted

DRIVER = "def main(module, text):\n    return str(module.f(int(text)))\n"


def test_static_check_catches_bad_code():
    src = (
        "import os\nfrom subprocess import run\nimport pandas as pd\n"
        "x = eval('1')\ny = (1).__class__\nz = pd.read_csv('a')\n"
    )
    problems = check_source(src, {"pandas"})
    joined = "\n".join(problems)
    for needle in ["import os", "subprocess", "eval", "__class__", "read_csv"]:
        assert needle in joined
    assert not any("pandas is not allowed" in p for p in problems)


def test_syntax_error_reported():
    assert "syntax error" in check_source("def f(:\n", set())[0]


def test_runs_allowed_code():
    res = run_untrusted(
        "import math\ndef f(x):\n    return math.factorial(x)\n",
        DRIVER,
        "5",
        allowed_imports={"math"},
    )
    assert res.ok, res.stderr
    assert res.output == "120"


def test_rejects_before_running():
    res = run_untrusted("import os\ndef f(x):\n    return x\n", DRIVER, "1")
    assert not res.ok and res.violations


def test_timeout():
    res = run_untrusted("def f(x):\n    while True:\n        pass\n", DRIVER, "1", timeout_s=2)
    assert res.timed_out


def test_network_blocked():
    # The driver is trusted, so it can try the network on the candidate's behalf.
    driver = (
        "import socket\n"
        "def main(module, text):\n"
        "    try:\n"
        "        socket.create_connection(('example.com', 80), timeout=1)\n"
        "        return 'open'\n"
        "    except PermissionError:\n"
        "        return 'blocked'\n"
    )
    res = run_untrusted("def f(x):\n    return x\n", driver, "")
    assert res.ok and res.output == "blocked"


def test_crash_reports_error():
    res = run_untrusted("def f(x):\n    return 1 / 0\n", DRIVER, "1")
    assert not res.ok and "ZeroDivisionError" in res.error


@pytest.mark.skipif(os.name != "posix", reason="memory limit is POSIX only")
def test_memory_limit():
    res = run_untrusted(
        "def f(x):\n    return len(bytearray(x))\n", DRIVER, str(4 * 1024**3), memory_mb=512
    )
    assert not res.ok
