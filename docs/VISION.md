# Project Hephaestus

> *Build the tools that build everything else.*

Hephaestus is a personal engineering initiative: a small ecosystem of open-source tools for building, evaluating and debugging autonomous software agents. FORGE is the first of them and the one the others are built with.

## The ecosystem

| Project | One line | Status |
|---|---|---|
| **FORGE** | Autonomous software engineering infrastructure — multi-agent pipeline with persistent state, independent review and human approval | **Active (this repo)** |
| **SoulFlame** | An LLM architecture built from first principles in PyTorch — attention variants, tokenization, KV cache, training and inference benchmarks | Active ([SouL-Flame-CLM](https://github.com/githubsouf/SouL-Flame-CLM)) |
| **Cupellum** | Fire-assay for language models: versioned benchmarks, deterministic checks, opt-in LLM judge, SQLite history and a CI regression gate | Active ([cupellum](https://github.com/githubsouf/cupellum)) |
| **Argus** | An evaluation framework for *agents*, built on Cupellum's engine: intercept executions, measure decisions, detect hallucinated tool results, replay failures | Planned (month 3) |
| **Chronos** | Time-travel debugging for agents: reconstruct state at any step, change a decision, explore the alternative branch | Planned (month 4) |
| **Aegis** | Behavioural verification: explore application states, infer invariants, find counterexamples that tests miss | Planned (month 5) |

They are designed to feed each other:

```mermaid
flowchart LR
    FORGE -- develops --> SoulFlame
    Cupellum -- assays --> SoulFlame
    Cupellum -- engine --> Argus
    FORGE -- develops --> Argus
    Argus -- evaluates --> FORGE
    FORGE -- event log --> Chronos
    Chronos -- debugs --> FORGE
    Aegis -- verifies --> FORGE
```

The key enabler is a decision already made in FORGE: **every agent action is an event in an append-only log** ([ADR 0001](adr/0001-event-sourced-state.md)). That log is exactly what Argus needs to score runs and what Chronos needs to rewind them.

## Principles

1. **Engineering output over activity.** Optimise for merged PRs, real users, reproducible benchmarks and software others depend on. A busy contribution graph should be a *consequence* of that work, never the goal.
2. **The human stays accountable.** Agents do the repetitive work; a person makes the technical decisions, understands the code and signs off on every change that leaves the machine.
3. **Verify independently.** The thing that checks the work must not share the context of the thing that did the work.
4. **Everything is replayable.** If you cannot reconstruct why the system did something, you cannot trust it or improve it.
5. **Budgets are features.** Autonomous loops must have hard cost ceilings.
6. **Clean separation.** This ecosystem contains no employer code, business knowledge, credentials or infrastructure. Only public or synthetic material.

## Six-month targets (goals, not predictions)

| Metric | Target |
|---|---|
| Substantial repositories | 6 (FORGE, SoulFlame, Cupellum, Argus, Chronos, Aegis) |
| Meaningful upstream merged PRs | 3+ |
| Published packages | 3 |
| Technical articles | 6 |

## Open-source watchlist

Repositories aligned with the goals, used by the Scout for contribution discovery (always human-reviewed — see the [AI contribution policy](AI_CONTRIBUTION_POLICY.md)):

| Repository | Area | Difficulty |
|---|---|---|
| microsoft/playwright | Browser automation | Intermediate–Advanced |
| confident-ai/deepeval | LLM evaluation | Intermediate |
| openai/openai-agents-python | Agentic systems | Advanced |
| modelcontextprotocol/python-sdk | Agent infrastructure | Intermediate–Advanced |
| huggingface/transformers | LLM architecture | Advanced |
| ggml-org/llama.cpp | Local inference | Very advanced |
| vllm-project/vllm | Inference performance | Very advanced |
| pytorch/pytorch | DL infrastructure | Very advanced |
