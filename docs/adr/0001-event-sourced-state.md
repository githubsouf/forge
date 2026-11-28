# ADR 0001: Event-sourced state

**Status:** accepted, 2026-11-28

## Context
FORGE runs long, multi-step work across many sessions. We need to resume after crashes, audit why something happened, measure agents later (Argus), and rewind runs (Chronos).

## Decision
All state is an append-only log of events in SQLite. Tasks and repos are projections rebuilt by replaying their stream. Events are never updated or deleted. Transitions are re-validated on replay.

## Consequences
- Full audit trail and replay come for free; Argus and Chronos consume the same log.
- Reads replay events. Fine at hundreds of tasks; add snapshot or cached projections if it becomes slow.
- Schema changes to payloads must stay backward compatible (old events are never rewritten).
