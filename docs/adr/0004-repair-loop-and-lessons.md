# ADR 0004: Repair loop, AGENTS.md and verified lessons

**Status:** accepted, 2026-12-13

## Context
In v0.1 one red test or one "request changes" ended the task. Agents in wide use today iterate against their verifier instead: the failure output is the most useful input the Developer can get. Two risks come with that: an unbounded loop burns budget, and feedback channels can carry injected instructions into later runs.

## Decision
- A failed gate with attempts left records `task.revision_requested` and moves the task back to `planned` with the feedback (test output tail, or the reviewer's summary and issues). The Developer revises in the same worktree, after it is reset to the last commit. `max_attempts` (default 3) bounds the number of implementations; the human approval edge is unchanged.
- The Reviewer is still independent (ADR 0002): it gets neither the plan, nor the feedback, nor the lessons. Each review judges the current diff on its own.
- AGENTS.md is read from the base branch with `git show`, never from the worktree, and agent instruction files are protected paths. A change cannot rewrite the rules it is reviewed against.
- A revision may carry a lesson. It is stored on the repository's `lesson:<repo>` stream only once the revision passes the gate that rejected the earlier attempt. Lessons go to the Architect and Developer, are capped (300 characters each, last 12 per prompt), deduplicated, and can be retired with `lesson.forgotten`.

## Consequences
- More tasks reach `reviewed`; a stubborn task costs at most `max_attempts` Developer calls plus reviews.
- An unverified opinion never becomes guidance, and every lesson links back to the task whose events prove it.
- Lessons are model-written text that later prompts trust. They are framed as data, visible with `forge lessons`, and removable; a human should glance at them.
