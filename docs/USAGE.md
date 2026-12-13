# Usage

## Install

```bash
pip install -e ".[llm]"        # runtime + Anthropic SDK
pip install -e ".[llm,dev]"    # + pytest, ruff
```

`git` must be on `PATH`. `gh` (GitHub CLI, authenticated) is needed only for `forge publish`.

## Commands

| Command | What it does | Costs money? |
|---|---|---|
| `forge repo add <path> [--name N] [--test-cmd CMD] [--base BRANCH] [--sandbox-image IMG]` | Register a local git repo. `--test-cmd` is what the QA gate runs. Base defaults to the current branch. | No |
| `forge repo sandbox <name> --image IMG` / `--off` | Run the repo's tests in a Docker sandbox with no network, or back on the host | No |
| `forge repo list` | List registered repos and where their tests run | No |
| `forge scout [--repo N]` | Discover tasks (static analysis). Idempotent. | No |
| `forge tasks [--status S] [--repo N]` | List tasks, highest priority first | No |
| `forge show <id> [--diff]` | Plan, test result, review and (optionally) the diff | No |
| `forge run <id> [--until planned\|implemented\|verified\|reviewed] [--max-attempts N]` | Drive a task through the pipeline. Resumes from wherever it is. Failing tests or review comments go back to the Developer until N implementations (default 3). | **Yes** |
| `forge approve <id>` | Human approval. Only valid from `reviewed`. | No |
| `forge reject <id> [--reason R] [--lesson]` | Reject permanently; `--lesson` also saves the reason as guidance for future runs | No |
| `forge lessons [--repo N]` | Lessons learned per repository | No |
| `forge lessons add <repo> <text>` / `forge lessons forget <n>` | Teach FORGE a rule by hand, or retire a lesson | No |
| `forge retry <id>` | `failed` → `proposed` | No |
| `forge publish <id>` | Push branch, open a **draft** PR. Only valid from `approved`. | No |
| `forge log [<id>]` | Raw event log | No |
| `forge budget` | Today's LLM spend vs. the cap | No |
| `forge report` | Markdown report of open findings per repository | No |

Task ids can be abbreviated to any unique prefix, like git hashes.

## Global options and environment

| Option | Env var | Default | Meaning |
|---|---|---|---|
| — | `FORGE_HOME` | `~/.forge` | Where the database and worktrees live |
| `--budget` | `FORGE_DAILY_BUDGET` | `5.0` | Daily LLM spend cap in USD |
| `--provider` | `FORGE_PROVIDER` | auto | `anthropic` or `mistral`; auto picks whichever key is set (Anthropic first) |
| `--model` | `FORGE_MODEL` | per provider | `claude-opus-5-5` (Anthropic) or `mistral-medium-latest` (Mistral) |
| `--effort` | `FORGE_EFFORT` | `high` | `low` · `medium` · `high` · `xhigh` · `max` (Anthropic only) |
| `run --max-attempts` | `FORGE_MAX_ATTEMPTS` | `3` | Implementations allowed per task before it fails (1 = no repair loop) |
| — | `ANTHROPIC_API_KEY` | — | Anthropic credentials (or an `ant auth login` profile) |
| — | `MISTRAL_API_KEY` | — | Mistral credentials. The account needs an API plan; the free "Experiment" plan works, otherwise every call returns 402 |

## Human-only tasks

Some findings are reported by the Scout but never run by the agents. `forge run` refuses them before any LLM call:

| Kind | Why |
|---|---|
| `missing-ci` | GitHub workflows run with the repository's secrets on push, so a human writes them. Add the workflow yourself, then `forge reject <id> --reason "done by hand"`. |

## AGENTS.md

If the repository has an `AGENTS.md` at its root, the Architect, Developer and Reviewer get it as project guidelines. FORGE reads it from the **base branch** with `git show`, never from the task's worktree or your working copy, so a change cannot rewrite the rules it is reviewed against. Agents may not write `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `.claude/` or `.cursor/`; edit those yourself.

## Sandboxed tests

By default the QA gate runs your test command on the host, with credential-looking variables (`*_API_KEY`, `*_TOKEN`, `*SECRET*`, `*PASSWORD*`, …) removed, and `forge run` prints a warning. To run it in a sandbox, give the repo a Docker image that already contains the project's dependencies, because the container has no network:

```dockerfile
# my-project-tests.Dockerfile
FROM python:3.12-slim
COPY pyproject.toml ./
RUN pip install --no-cache-dir ".[dev]"     # network is available at build time only
```

```bash
docker build -t my-project-tests:1 -f my-project-tests.Dockerfile .
forge repo sandbox my-project --image my-project-tests:1
```

Each test run then uses `docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges`, 2 CPUs, 2 GB of memory and 512 processes, with only the task's worktree mounted at `/work` and `HOME=/tmp`. Nothing from your environment is passed in. If the image is set but Docker is missing or cannot start, the task fails with `sandbox unavailable` instead of quietly running on the host. `forge repo sandbox my-project --off` goes back to host mode.

## Lessons learned

When a revision fixes a failure, the Developer may state a lesson ("next time, do X"). FORGE keeps it only once the fix passes the gate that rejected the earlier attempt: the tests for a test failure, the Reviewer's approval for review comments. A lesson from a revision that still fails is dropped. Stored lessons (the last 12 per repository) are given to the Architect and Developer on later tasks, not to the Reviewer, which stays independent.

Lessons are events like everything else: `forge lessons` lists them with their source (`tests`, `review` or `human`), `forge lessons add` teaches one by hand, `forge reject <id> --reason "..." --lesson` turns a rejection into one, and `forge lessons forget <n>` retires one.

## A typical session

```bash
forge repo add ~/code/SouL-Flame-CLM --test-cmd "pytest -q"
forge scout
forge tasks --status proposed

forge run 8c1e  --until planned     # cheap: look at the plan first
forge show 8c1e
forge run 8c1e                      # implement, test, review (revises up to 3 times)
forge show 8c1e --diff
forge lessons --repo SouL-Flame-CLM

forge approve 8c1e
forge publish 8c1e
```

## Automation (GitHub Actions)

| Workflow | When | What it does |
|---|---|---|
| `ci.yml` | every push and PR | ruff + pytest on Linux and Windows, Python 3.11 to 3.13 |
| `patrol.yml` | Mondays 07:00 UTC, or on demand | FORGE scouts every Project Hephaestus repo (no LLM, no cost) and updates the `FORGE patrol report` issue |
| `release.yml` | a pushed `v*` tag | checks the tag matches `pyproject.toml`, runs the tests, builds wheel + sdist, publishes a GitHub Release |
| Dependabot | weekly | grouped update PRs for GitHub Actions and Python dependencies |

To ship a version: bump `version` in `pyproject.toml`, commit, then `git tag v0.2.0 && git push --tags`.

## Where things live

```
~/.forge/
├── forge.db                    # the event log (SQLite)
└── worktrees/<repo>-<id>/      # one isolated checkout per task, branch forge/<id>
```

Worktrees are ordinary git worktrees: `cd` into one to inspect or tweak a change before approving it.
