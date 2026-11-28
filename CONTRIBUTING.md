# Contributing

## Setup

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[llm,dev]"
```

## Checks (same as CI)

```bash
ruff check src tests
pytest
```

Tests never call a real model: they use `FakeLLM` with scripted replies and run the pipeline against throwaway git repos in `tmp_path`.

## Conventions

- Every behaviour change ships with a test.
- New state goes into the event log as a new event type; never mutate or delete events.
- Agents stay narrow: one call, JSON in, JSON out. Control flow belongs in the orchestrator.
- Architectural decisions get an ADR in `docs/adr/`.
- Commits: imperative mood, one logical change each.
