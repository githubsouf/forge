# Roadmap

Each milestone ends with something demonstrable. Checked items are done.

## Month 1 — Foundation (v0.1 → v0.2)

- [x] Event-sourced store with replayable task state
- [x] Task state machine with a human-only approval edge
- [x] Scout: README / LICENSE / CI / tests / TODO / long-function heuristics
- [x] Architect → Developer → QA → Reviewer pipeline
- [x] Isolated git worktree per task, path guard
- [x] Daily budget cap and per-task cost accounting
- [x] Draft-PR publishing behind `forge approve`
- [x] CI on Linux + Windows, Python 3.11–3.13
- [ ] First real end-to-end run on a personal repo (SoulFlame), written up — Scout + QA gate verified on SoulFlame 2026-11-28; LLM step waiting on an API plan
- [x] Mistral provider (`--provider mistral`)
- [x] Human-only task kinds (`missing-ci`) refused before any LLM call
- [ ] Publish `forge-agents` 0.1 to PyPI
- [ ] First upstream contribution (found by the Scout, written and reviewed by a human)

## Month 2 — Automation (v0.3)

- [ ] `forge daemon` / GitHub Actions schedule: scout → run top-N tasks → notify
- [x] Developer ↔ QA repair loop: feed failing test output back for up to N attempts
- [x] Reviewer comments → Developer revision loop (still ending at the human gate)
- [x] Run each task's tests in a Docker sandbox instead of the host (no network, fails closed)
- [x] AGENTS.md as project guidelines for every agent, read from the base branch
- [x] Lessons learned: verified fixes become guidance for later tasks
- [ ] Prioritisation across repos (value × confidence ÷ cost)
- [ ] GitHub issue intake: turn labelled issues into tasks
- [ ] MCP server exposing FORGE tasks to other agents

## Month 3 — Reliability (Argus begins)

- [ ] Export runs as OpenTelemetry traces
- [ ] Benchmark suite: fixed tasks on fixed repos, pass rate + cost per completed task
- [ ] Reviewer calibration: seed known bugs, measure how many it catches
- [ ] Build **Argus** on [Cupellum](https://github.com/githubsouf/cupellum)'s engine: score FORGE runs from the event log

## Month 4 — Systems (Chronos begins)

- [ ] Snapshot worktree state per event
- [ ] `forge replay <task> --from <seq>`: rewind, change a decision, branch the run
- [ ] Spin replay out into **Chronos** (Rust core)

## Month 5 — Research (Aegis)

- [ ] Research agent: read a paper, propose an experiment for SoulFlame
- [ ] **Aegis** prototype: state exploration + invariant inference with Z3 / Playwright

## Month 6 — Consolidation

- [ ] Stable 1.0 of FORGE
- [ ] Public demos and measured benchmarks in the README
- [ ] Articles: event-sourced agents, independent review, cost per merged PR
