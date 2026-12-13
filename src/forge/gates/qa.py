"""QA gate: run the repository's own test command against the change.

Two modes:

* **sandbox** (a Docker image is configured for the repo): the tests run in a
  throwaway container with no network, no Linux capabilities, CPU/memory/process
  limits and only the task's worktree mounted. Code written by an agent cannot
  phone home, read your home directory or touch other repositories. If the image
  is configured but Docker cannot run it, the gate fails closed: it never quietly
  falls back to the host.
* **host** (no image): the tests run as before, but environment variables that
  look like credentials (``*_API_KEY``, ``*_TOKEN``, ...) are removed first, and
  the result is marked ``sandbox: "host"`` so the orchestrator can warn.

Network is off in the sandbox, so the image must already contain the project's
dependencies (see docs/USAGE.md, "Sandboxed tests").
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

OUTPUT_TAIL_CHARS = 4000
SECRET_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "AUTH")
DOCKER_LIMITS = ("--memory", "2g", "--cpus", "2", "--pids-limit", "512")


def scrubbed_env() -> dict[str, str]:
    """The current environment minus anything that looks like a credential."""
    return {k: v for k, v in os.environ.items() if not any(m in k.upper() for m in SECRET_MARKERS)}


def docker_command(workdir: str | Path, command: str, image: str, name: str) -> list[str]:
    """``docker run`` arguments for one sandboxed test run (pure, so it can be unit-tested)."""
    src = str(Path(workdir).resolve())
    args = [
        "docker", "run", "--rm", "--name", name,
        "--network", "none",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        *DOCKER_LIMITS,
        "--mount", f"type=bind,source={src},target=/work",
        "--workdir", "/work",
        "--tmpfs", "/tmp", "--env", "HOME=/tmp",
    ]
    if hasattr(os, "getuid") and sys.platform != "win32":
        # files the tests create in the worktree stay owned by you, so cleanup works
        args += ["--user", f"{os.getuid()}:{os.getgid()}"]
    return [*args, image, "sh", "-c", command]


def run_tests(workdir: str | Path, command: str, timeout_s: int = 900, sandbox_image: str = "") -> dict[str, Any]:
    """Run ``command`` in ``workdir``. Never raises for test failures — returns a result dict."""
    sandbox = f"docker:{sandbox_image}" if sandbox_image else "host"
    if not command:
        return {"passed": True, "exit_code": 0, "skipped": True, "sandbox": sandbox,
                "output_tail": "no test command configured", "duration_s": 0.0}
    if sandbox_image and shutil.which("docker") is None:
        return _closed(sandbox, "sandbox image configured but the docker CLI was not found; "
                                "install/start Docker, or remove the image with `forge repo sandbox <name> --off`")
    start = time.monotonic()
    name = f"forge-qa-{uuid.uuid4().hex[:12]}"
    if sandbox_image:
        argv: list[str] | str = docker_command(workdir, command, sandbox_image, name)
        kwargs: dict[str, Any] = {}
    else:
        argv, kwargs = command, {"shell": True, "env": scrubbed_env()}
    try:
        proc = subprocess.run(
            argv, cwd=workdir, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout_s, **kwargs,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        code = proc.returncode
    except subprocess.TimeoutExpired as exc:
        output = f"timed out after {timeout_s}s\n{exc.stdout or ''}"
        code = -1
        if sandbox_image:  # killing the CLI does not stop the container
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    if sandbox_image and code == 125:
        # 125 = docker itself failed (daemon down, image missing), not the tests
        return _closed(sandbox, f"docker could not start the sandbox: {output.strip()[-600:]}",
                       round(time.monotonic() - start, 2))
    return {
        "passed": code == 0,
        "exit_code": code,
        "skipped": False,
        "sandbox": sandbox,
        "output_tail": output[-OUTPUT_TAIL_CHARS:],
        "duration_s": round(time.monotonic() - start, 2),
    }


def _closed(sandbox: str, why: str, duration: float = 0.0) -> dict[str, Any]:
    return {"passed": False, "exit_code": 125, "skipped": False, "sandbox": sandbox,
            "sandbox_error": True, "output_tail": why, "duration_s": duration}
