# Architecture

FORGE is a deliberately small system: a code-driven pipeline (the **orchestrator**) that calls narrow, single-purpose **agents** and **gates**, and records every outcome in an **event store**. The model never decides what runs next — the orchestrator does.

```mermaid
flowchart TB
    CLI[cli.py<br/>forge commands] --> ORC[orchestrator.py]
    ORC --> SC[agents/scout.py<br/>static heuristics]
    ORC --> LA[agents/llm_agents.py<br/>Architect · Developer · Reviewer]
    ORC --> QA[gates/qa.py<br/>runs repo tests]
    ORC --> WS[workspace.py<br/>git worktrees + path guard]
    ORC --> BU[budget.py<br/>metering + daily cap]
    LA --> LLM[llm.py<br/>LLM protocol · AnthropicLLM · FakeLLM]
    ORC --> ST[(store.py<br/>SQLite append-only events)]
    BU --> ST
```

## Modules

| Module | Responsibility | Depends on |
|---|---|---|
| `models.py` | `Status` enum, the transition table, `Finding`, `Task` and how events fold into a task | — |
| `store.py` | Append-only event log; projections for tasks and repos; dedupe; id-prefix lookup | `models` |
| `budget.py` | Pricing table, `llm.usage` events, daily cap (`BudgetExceeded`) | `store` |
| `llm.py` | `LLM` protocol, `AnthropicLLM` (streaming, refusal fallback), `FakeLLM`, `extract_json` | `anthropic` (optional) |
| `agents/scout.py` | Deterministic discovery: missing README/LICENSE/CI/tests, TODO markers, long functions | — |
| `agents/llm_agents.py` | Architect, Developer, Reviewer — one JSON-in/JSON-out call each | `llm` |
| `gates/qa.py` | Runs the repository's own test command, never raises on failure | — |
| `workspace.py` | Per-task git worktree + branch, safe file writes, commit, diff | `git` |
| `orchestrator.py` | Drives tasks through the pipeline; human gates; publish | everything above |
| `cli.py` | `forge` command | `orchestrator` |

## Event model

One SQLite table, never updated, never deleted:

```sql
events(seq INTEGER PK, ts TEXT, stream TEXT, type TEXT, payload JSON)
```

| Stream | Event types |
|---|---|
| `repo:<name>` | `repo.added`, `repo.removed` |
| `task:<id>` | `task.proposed`, `task.planned`, `task.implemented`, `task.verified`, `task.reviewed`, `task.approved`, `task.published`, `task.rejected`, `task.failed`, `task.retried`, `llm.usage` |
| `system` | `llm.usage` not tied to a task |

`Store.get_task(id)` replays the task's stream through `Task.apply()`. Every replay re-checks transitions, so a corrupted log fails loudly instead of producing an impossible state. Task ids are a SHA-256 fingerprint of the finding (repo, kind, title, files), which makes the Scout idempotent: running it twice never creates duplicates.

## State machine

```mermaid
stateDiagram-v2
    [*] --> proposed
    proposed --> planned: Architect
    planned --> implemented: Developer + commit
    implemented --> verified: tests pass
    verified --> reviewed: Reviewer approves
    reviewed --> approved: HUMAN ONLY
    approved --> published: push + draft PR
    proposed --> failed
    planned --> failed
    implemented --> planned: tests fail, attempts left
    verified --> planned: changes requested, attempts left
    implemented --> failed: tests fail, no attempts left
    verified --> failed: changes requested, no attempts left
    failed --> proposed: retry
    proposed --> rejected
    reviewed --> rejected
    approved --> rejected
    published --> [*]
    rejected --> [*]
```

The transition table in `models.py` is the single source of truth. There is no edge from any automated stage to `approved`, and `Orchestrator.publish()` refuses anything not `approved`.

## Agent contracts

| Agent | Sees | Returns | Must not see |
|---|---|---|---|
| Architect | task, AGENTS.md, lessons, repo tree, files named by the task | `{summary, steps, files_to_change, files_to_read, risks, test_strategy}` | — |
| Developer | task, AGENTS.md, lessons, plan, repo tree, current content of planned files, and on a revision the feedback | `{files: [{path, content}], notes}`, plus `lesson` on a revision — full files, not diffs | — |
| Reviewer | task, AGENTS.md, diff, test results | `{verdict, summary, issues[]}` | the plan, the developer's notes, the repair feedback, the lessons ([ADR 0002](adr/0002-independent-reviewer.md)) |

AGENTS.md is read from the base branch with `git show`, so a change cannot alter the guidelines it is judged by ([ADR 0004](adr/0004-repair-loop-and-lessons.md)).

Full-file output (instead of model-written diffs) is a reliability choice: models produce malformed hunks far more often than whole files, and the real diff is computed by git afterwards.

## Failure handling

| Failure | Result |
|---|---|
| `LLMError` (API error, refusal, truncation, bad JSON) | task → `failed` with reason |
| `WorkspaceError` (unsafe path, empty change, git error) | task → `failed` with reason |
| Tests fail | attempts left: task → `planned` with the output as feedback; otherwise `failed` |
| Reviewer requests changes | attempts left: task → `planned` with the issues as feedback; otherwise `failed` |
| A revision changes nothing | task → `failed` ("... and revision N changed nothing") |
| Sandbox configured but Docker unavailable | task → `failed` ("sandbox unavailable"), no revision ([ADR 0005](adr/0005-sandboxed-qa-gate.md)) |
| `BudgetExceeded` | run stops; task stays where it was (not a task failure) |

`forge retry <id>` moves a failed task back to `proposed` and resets its attempts; the next run recreates its worktree and branch from scratch. A revision reuses the worktree, after resetting it to the last commit so test artifacts never end up in the change.

## Model configuration

Default model `claude-opus-5-5` at effort `high`, streaming, with server-side refusal fallbacks enabled (`fallbacks="default"`). Override with `--model` / `--effort` or `FORGE_MODEL` / `FORGE_EFFORT`. Agents depend only on the `LLM` protocol, so tests use `FakeLLM` and never hit the network.
