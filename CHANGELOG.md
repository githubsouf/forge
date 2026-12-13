# Changelog

## 0.2.0 (2026-12-13)

- Repair loop: failing tests and review comments go back to the Developer, who revises in the same worktree (`forge run --max-attempts`, default 3). The Reviewer still never sees the plan or the feedback
- AGENTS.md: project guidelines for the Architect, Developer and Reviewer, read from the base branch with git
- Sandboxed QA gate: `forge repo sandbox <repo> --image IMG` runs tests in Docker with no network, no capabilities and resource limits; fails closed when Docker is unavailable
- Host-mode tests run without credential-looking environment variables
- Lessons learned: stored once the fix they describe is verified, given to the Architect and Developer; `forge lessons [add|forget]`, `forge reject --lesson`
- Path guard protects agent instruction files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `.claude/`, `.cursor/`)
- Fix: a revision commits only what the agent wrote (the worktree is reset after each test run)

## Changes after 0.1.0

- Mistral provider: `--provider mistral` / `FORGE_PROVIDER`, auto-detected from `MISTRAL_API_KEY`
- Human-only task kinds: `missing-ci` is refused before any LLM call (workflows run with repo secrets)
- Scout ignores TODO markers inside strings and regexes (found by dogfooding)
- CI actions moved to Node 24 majors (checkout v7, setup-python v7)

## 0.1.0 (2026-11-28)

First MVP.

- Event-sourced SQLite store with replayable task state
- Task state machine with a human-only approval edge
- Scout (static): missing README / LICENSE / CI / tests, TODO markers, long functions
- Architect, Developer and Reviewer agents on Claude (`claude-opus-5-5`)
- QA gate running the repository's own test command
- Isolated git worktree per task with a path guard
- Daily budget cap and per-task cost accounting
- `forge` CLI: repo, scout, tasks, show, run, approve, reject, retry, publish, log, budget
