# ADR 0002: The reviewer is independent

**Status:** accepted, 2026-11-28

## Context
When the same context that wrote a change also grades it, it tends to approve its own reasoning. Self-review catches far fewer defects than independent review.

## Decision
The Reviewer agent is a separate call with a separate system prompt. It receives only the task, the diff and the test output. It never receives the Architect's plan or the Developer's notes. A test (`test_reviewer_never_sees_the_plan`) enforces this.

## Consequences
- The review judges the change on its merits, like a human reviewer reading a PR.
- Costs one extra LLM call per task.
- Future: run the reviewer on a different model to decorrelate errors further.
