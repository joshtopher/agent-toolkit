# sandbox

Runs Python that an AI wrote, with guardrails. Two layers:

1. **Static check** (`check_source`): parses the code and rejects imports outside an allowlist,
   calls like `eval`, `exec`, `open` and `__import__`, dunder attribute access, and file
   readers/writers such as `pandas.read_csv` or `DataFrame.to_csv`.
2. **Separate process** (`run_untrusted`): runs the code in a fresh `python -I` subprocess in an
   empty temp folder, with network calls blocked, a timeout, and CPU and memory limits on Linux
   and macOS.

You pass trusted *driver* code that loads input, calls into the untrusted module and returns a
string. The sandbox knows nothing about what the code is for.

```python
from sandbox import run_untrusted

candidate = "def double(x):\n    return x * 2\n"
driver = "def main(module, text):\n    return str(module.double(int(text)))\n"
result = run_untrusted(candidate, driver, "21", allowed_imports={"math"}, timeout_s=10)
assert result.ok and result.output == "42"
```

This is a guardrail, not a security boundary. A Docker option comes in a later version.
