"""QA gate: run the repository's own test command against the change."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any

OUTPUT_TAIL_CHARS = 4000


def run_tests(workdir: str | Path, command: str, timeout_s: int = 900) -> dict[str, Any]:
    """Run ``command`` in ``workdir``. Never raises for test failures — returns a result dict."""
    if not command:
        return {"passed": True, "exit_code": 0, "skipped": True,
                "output_tail": "no test command configured", "duration_s": 0.0}
    start = time.monotonic()
    try:
        proc = subprocess.run(
            command, cwd=workdir, shell=True, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout_s,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        code = proc.returncode
    except subprocess.TimeoutExpired as exc:
        output = f"timed out after {timeout_s}s\n{exc.stdout or ''}"
        code = -1
    return {
        "passed": code == 0,
        "exit_code": code,
        "skipped": False,
        "output_tail": output[-OUTPUT_TAIL_CHARS:],
        "duration_s": round(time.monotonic() - start, 2),
    }
