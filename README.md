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
    Q -.tests fail.-> F[failed → retry]
    R -.changes requested.-> F
```

| Stage | Agent | Uses LLM? | Output |
|---|---|---|---|
| Discover | **Scout** | No — deterministic heuristics | Deduplicated task proposals |
| Plan | **Architect** | Yes | JSON plan: steps, files, risks, test strategy |
| Implement | **Developer** | Yes | Full files written to a `forge/<task>` branch in a separate git worktree |
| Verify | **QA gate** | No | Your repo's own test command, exit code + output |
| Review | **Reviewer** | Yes | `approve` / `request_changes` with issues by severity |
| Approve | **You** | — | `forge approve <id>` |
| Publish | **Orchestrator** | No | `git push` + **draft** PR via `gh` |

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
forge run 3f9a1c --budget 2.00
forge show 3f9a1c --diff

# 4. You decide
forge approve 3f9a1c     # or: forge reject 3f9a1c --reason "..."
forge publish 3f9a1c     # pushes the branch and opens a DRAFT pull request
```

Full command reference: [docs/USAGE.md](docs/USAGE.md).

## Safety rails

- **Isolation** — agents write only inside a dedicated git worktree; your working copy is never touched.
- **Path guard** — writes outside the repo, into `.git/`, into `.github/workflows/`, or to secret files (`.env`, `.pypirc`, SSH keys…) are refused.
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

**v0.1 — MVP.** Scout, the full plan → implement → test → review pipeline, the human gate, the event store and budget control work and are covered by 49 tests (including end-to-end pipeline runs against a real git repo with a scripted model). Scheduling, multi-repo prioritisation and the Research agent are on the [roadmap](docs/ROADMAP.md).

## License

[MIT](LICENSE)

Part of Project Hephaestus, with [FORGE](https://github.com/githubsouf/forge), [Cupellum](https://github.com/githubsouf/cupellum), [SouL Flame](https://github.com/githubsouf/SouL-Flame-CLM) and [pyrite](https://github.com/githubsouf/pyrite).
