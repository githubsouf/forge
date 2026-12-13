# FORGE

**Autonomous software engineering infrastructure.** FORGE watches your repositories, finds work worth doing, plans it, implements it on an isolated branch, runs the tests, gets an *independent* AI review — and then stops and waits for a human to approve before anything leaves your machine.

> Part of **Project Hephaestus** — *build the tools that build everything else.* See [docs/VISION.md](docs/VISION.md).

[![CI](https://github.com/githubsouf/forge/actions/workflows/ci.yml/badge.svg)](https://github.com/githubsouf/forge/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-alpha-orange)

---

## Why another coding agent?

Most coding agents are a single chat session: one model plans, writes, tests and grades its own work, and the history disappears when the window closes. FORGE is built around three different ideas:

| Idea | What it means in FORGE |
|---|---|
| **Persistent, replayable state** | Every decision is an event in an append-only SQLite log. Task state is rebuilt by replaying it. Nothing is lost between runs, and every run can be audited step by step. |
| **Independent verification** | The agent that reviews a change never sees the plan or the developer's reasoning — only the task, the diff and the test results, like a real reviewer. |
| **The human is the gate, not a spectator** | The pipeline can reach `reviewed` on its own. It can *never* reach `approved` or `published` without you. This is enforced by the state machine, not by a prompt. |

## How it works

```mermaid
flowchart LR
    S[Scout<br/>static analysis] -->|proposed| A[Architect<br/>plan]
    A -->|planned| D[Developer<br/>isolated worktree]
    D -->|implemented| Q[QA gate<br/>your test suite]
    Q -->|verified| R[Reviewer<br/>sees diff only]
    R -->|reviewed| H{{You}}
    H -->|approved| P[Draft PR]
    Q -.tests fail: output goes back.-> D
    R -.changes requested: issues go back.-> D
```

Failing tests and review comments go back to the Developer, who revises on the same branch (up to 3 attempts by default). The Reviewer still sees only the task, the diff and the test results. When a revision fixes a failure, its lesson is kept for the next tasks on that repository.

| Stage | Agent | Uses LLM? | Output |
|---|---|---|---|
| Discover | **Scout** | No — deterministic heuristics | Deduplicated task proposals |
| Plan | **Architect** | Yes | JSON plan: steps, files, risks, test strategy |
| Implement | **Developer** | Yes | Full files written to a `forge/<task>` branch in a separate git worktree |
| Verify | **QA gate** | No | Your repo's own test command, exit code + output |
| Review | **Reviewer** | Yes | `approve` / `request_changes` with issues by severity |
| Approve | **You** | — | `forge approve <id>` |
| Publish | **Orchestrator** | No | `git push` + **draft** PR via `gh` |

## New in v0.2

| Feature | What it does | Why now |
|---|---|---|
| **Repair loop** | Failing test output or the reviewer's issues go back to the Developer, who revises in the same worktree. Bounded by `--max-attempts` (default 3); the human gate is unchanged. | Every serious coding agent now iterates against its verifier instead of giving up on the first red test. |
| **AGENTS.md** | The Architect, Developer and Reviewer read the repository's `AGENTS.md`, taken from the base branch with git, so a change can never rewrite the rules it is judged by. Agent instruction files are protected paths. | AGENTS.md is the open standard for briefing coding agents (Linux Foundation, Agentic AI Foundation). |
| **Sandboxed tests** | `forge repo sandbox <repo> --image <img>` runs the QA gate in Docker with **no network**, no Linux capabilities, CPU/memory/process limits and only the worktree mounted. A configured sandbox fails closed. On the host, credentials are stripped from the environment. | Prompt injection is the top threat to coding agents; security teams recommend enforcing limits in the sandbox, not in prompts. |
| **Lessons learned** | A revision that fixes a failure may carry a lesson. It is stored only after the fix passes the gate that rejected the earlier attempt, then fed to the Architect and Developer on later tasks. `forge lessons` lists, adds and retires them. | Turning verification failures into reusable guidance is an active research direction; FORGE's event log makes it auditable. |

## Quick start

```bash
git clone https://github.com/githubsouf/forge && cd forge
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[llm,dev]"

# 1. Register a repo (free)
forge repo add ../my-project --test-cmd "pytest -q"

# 2. Find work (free, no LLM)
forge scout
forge tasks

# 3. Let the agents work on one task (uses Claude; capped by a daily budget)
export ANTHROPIC_API_KEY=...
forge run 3f9a1c --budget 2.00       # failing tests / review comments get up to 3 attempts
forge show 3f9a1c --diff
forge lessons                         # what FORGE learned from its own failures

# 4. You decide
forge approve 3f9a1c     # or: forge reject 3f9a1c --reason "..."
forge publish 3f9a1c     # pushes the branch and opens a DRAFT pull request
```

Full command reference: [docs/USAGE.md](docs/USAGE.md).

## Safety rails

- **Isolation** — agents write only inside a dedicated git worktree; your working copy is never touched.
- **Sandboxed tests** — with a sandbox image, the change's tests run in Docker with no network and only the worktree mounted; without one, they run on the host with credentials (`*_API_KEY`, `*_TOKEN`, …) removed from the environment and a warning.
- **Path guard** — writes outside the repo, into `.git/`, into `.github/workflows/`, to agent instruction files (`AGENTS.md`, `CLAUDE.md`, `.claude/`, `.cursor/`…) or to secret files (`.env`, `.pypirc`, SSH keys…) are refused.
- **Bounded repair** — revisions stop after `--max-attempts`; lessons are kept only once verified, and `forge lessons forget` retires any of them.
- **Budget** — every LLM call is metered; a daily USD cap stops the run cleanly (`--budget`, default $5).
- **No self-approval** — `reviewed → approved` only happens through `forge approve`.
- **Draft PRs only** — published changes always open as drafts.
- **Responsible contribution** — see [docs/AI_CONTRIBUTION_POLICY.md](docs/AI_CONTRIBUTION_POLICY.md) before pointing FORGE at anyone else's project.

## Documentation

| Doc | What's in it |
|---|---|
| [VISION.md](docs/VISION.md) | Project Hephaestus, the five-project ecosystem, principles |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Components, event model, state machine, data flow |
| [ROADMAP.md](docs/ROADMAP.md) | Six-month plan with concrete milestones |
| [USAGE.md](docs/USAGE.md) | Every command, configuration and environment variable |
| [AI_CONTRIBUTION_POLICY.md](docs/AI_CONTRIBUTION_POLICY.md) | Rules for AI-assisted contributions to other people's projects |
| [adr/](docs/adr/) | Architecture decision records |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Dev setup, tests, conventions |

## Status

**v0.2 — alpha.** The full plan → implement → test → review pipeline with the repair loop, AGENTS.md context, sandboxed tests and lessons learned, plus the human gate, the event store and budget control, covered by 80 tests: end-to-end pipeline runs against real git repositories with a scripted model, and a real Docker container whose network is checked to be off. FORGE has not yet been run against a live model end to end. Scheduling, issue intake, an MCP server and multi-repo prioritisation are on the [roadmap](docs/ROADMAP.md).

## License

[MIT](LICENSE)

Part of Project Hephaestus, with [FORGE](https://github.com/githubsouf/forge), [Cupellum](https://github.com/githubsouf/cupellum), [SouL Flame](https://github.com/githubsouf/SouL-Flame-CLM) and [pyrite](https://github.com/githubsouf/pyrite).
