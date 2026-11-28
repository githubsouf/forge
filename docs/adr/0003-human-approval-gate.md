# ADR 0003: Human approval is a state-machine edge, not a prompt

**Status:** accepted, 2026-11-28

## Context
"Ask the user before pushing" written into a prompt is advice the model can ignore. Anything that leaves the machine (push, PR) must be impossible without a human decision.

## Decision
The transition table has no automated edge into `approved`. Only `forge approve` records `task.approved`. `publish()` refuses any task not in `approved`. PRs are opened as drafts.

## Consequences
- Autonomy ends at `reviewed`; the human is always accountable for what is published.
- Throughput is bounded by human review time. That is intended.
