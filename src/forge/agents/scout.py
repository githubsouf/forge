"""Scout agent: discovers improvement opportunities in a repository.

The MVP Scout is deliberately *deterministic* — static heuristics, no LLM. It
is free to run on a schedule, its output is reproducible, and it gives the
LLM agents a well-defined starting point.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
from pathlib import Path

from ..models import Finding

SKIP_DIRS = {
    ".git", ".hg", ".venv", "venv", "env", "node_modules", "__pycache__", "dist",
    "build", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", "site-packages",
}
SOURCE_EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb", ".c", ".cpp", ".h"}
MARKER = r"\b(TODO|FIXME|XXX|HACK)\b[:\s]*(.*)"
TODO_RE = re.compile(MARKER)
# Non-Python files: the marker must follow a comment token, so strings and regexes don't count.
COMMENT_TODO_RE = re.compile(r"(?://|/\*|^\s*\*|#)\s*" + MARKER)
LONG_FUNCTION_LINES = 80
MAX_TODO_FINDINGS = 10


def iter_files(root: Path):
    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.is_file():
            yield path


def comment_markers(text: str, python: bool):
    """Yield (line number, match) for TODO-style markers that live in *comments* only."""
    if python:
        try:
            for tok in tokenize.generate_tokens(io.StringIO(text).readline):
                if tok.type == tokenize.COMMENT and (m := TODO_RE.search(tok.string)):
                    yield tok.start[0], m
            return
        except (tokenize.TokenError, SyntaxError):
            pass  # unparsable file: fall back to the line heuristic below
    for lineno, line in enumerate(text.splitlines(), 1):
        if m := COMMENT_TODO_RE.search(line):
            yield lineno, m


class Scout:
    name = "scout"

    def scan(self, repo_name: str, root: str | Path) -> list[Finding]:
        root = Path(root)
        files = list(iter_files(root))
        rel = [f.relative_to(root).as_posix() for f in files]
        findings: list[Finding] = []
        findings += self._hygiene(repo_name, root, rel)
        findings += self._todos(repo_name, root, files)
        findings += self._long_functions(repo_name, root, files)
        return sorted(findings, key=lambda f: (f.priority, f.title))

    # -- checks ----------------------------------------------------------
    def _hygiene(self, repo: str, root: Path, rel: list[str]) -> list[Finding]:
        out = []
        top = {r.lower() for r in rel if "/" not in r}
        if not any(n.startswith("readme") for n in top):
            out.append(Finding(repo, "missing-readme", "Add a README",
                               "The repository has no README at its root. Add one explaining what the "
                               "project is, how to install it, and how to run it.", priority=1))
        if not any(n.startswith(("license", "licence", "copying")) for n in top):
            out.append(Finding(repo, "missing-license", "Add a LICENSE",
                               "No LICENSE file found. Without one, nobody can legally reuse the code.",
                               priority=2))
        if not any(r.startswith(".github/workflows/") for r in rel):
            out.append(Finding(repo, "missing-ci", "Add a CI workflow",
                               "No GitHub Actions workflow found. Add one that runs the tests on every push "
                               "and pull request.", priority=2))
        has_source = any(Path(r).suffix in SOURCE_EXT for r in rel)
        has_tests = any(re.search(r"(^|/)(tests?|__tests__|spec)(/|$)|(^|/)test_[^/]*$|_test\.\w+$|\.test\.\w+$", r)
                        for r in rel)
        if has_source and not has_tests:
            out.append(Finding(repo, "missing-tests", "Add an automated test suite",
                               "Source files exist but no tests were found. Add a test suite covering the "
                               "core behaviour.", priority=1))
        return out

    def _todos(self, repo: str, root: Path, files: list[Path]) -> list[Finding]:
        out = []
        for f in files:
            if f.suffix not in SOURCE_EXT:
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
            for lineno, m in comment_markers(text, python=f.suffix == ".py"):
                note = m.group(2).strip() or "(no description)"
                path = f.relative_to(root).as_posix()
                out.append(Finding(repo, "todo", f"Resolve {m.group(1)} in {path}:{lineno}",
                                   f"{path}:{lineno} contains `{m.group(1)}: {note}`. Implement it or "
                                   f"turn it into a tracked issue.", priority=4, files=[path]))
                if len(out) >= MAX_TODO_FINDINGS:
                    return out
        return out

    def _long_functions(self, repo: str, root: Path, files: list[Path]) -> list[Finding]:
        out = []
        for f in files:
            if f.suffix != ".py":
                continue
            try:
                tree = ast.parse(f.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    length = (node.end_lineno or node.lineno) - node.lineno + 1
                    if length > LONG_FUNCTION_LINES:
                        path = f.relative_to(root).as_posix()
                        out.append(Finding(repo, "long-function", f"Refactor {node.name}() in {path}",
                                           f"`{node.name}` in {path} is {length} lines long (limit "
                                           f"{LONG_FUNCTION_LINES}). Split it into smaller, testable "
                                           f"functions without changing behaviour.", priority=3, files=[path]))
        return out
