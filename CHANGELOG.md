# Changelog

## Unreleased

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
