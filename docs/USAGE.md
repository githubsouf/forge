# Usage

## Install

```bash
pip install -e ".[llm]"        # runtime + Anthropic SDK
pip install -e ".[llm,dev]"    # + pytest, ruff
```

`git` must be on `PATH`. `gh` (GitHub CLI, authenticated) is needed only for `forge publish`.

## Commands

| Command | What it does | Costs money? |
|---|---|---|
| `forge repo add <path> [--name N] [--test-cmd CMD] [--base BRANCH]` | Register a local git repo. `--test-cmd` is what the QA gate runs. Base defaults to the current branch. | No |
| `forge repo list` | List registered repos | No |
| `forge scout [--repo N]` | Discover tasks (static analysis). Idempotent. | No |
| `forge tasks [--status S] [--repo N]` | List tasks, highest priority first | No |
| `forge show <id> [--diff]` | Plan, test result, review and (optionally) the diff | No |
| `forge run <id> [--until planned\|implemented\|verified\|reviewed]` | Drive a task through the pipeline. Resumes from wherever it is. | **Yes** |
| `forge approve <id>` | Human approval. Only valid from `reviewed`. | No |
| `forge reject <id> [--reason R]` | Reject permanently | No |
| `forge retry <id>` | `failed` → `proposed` | No |
| `forge publish <id>` | Push branch, open a **draft** PR. Only valid from `approved`. | No |
| `forge log [<id>]` | Raw event log | No |
| `forge budget` | Today's LLM spend vs. the cap | No |

Task ids can be abbreviated to any unique prefix, like git hashes.

## Global options and environment

| Option | Env var | Default | Meaning |
|---|---|---|---|
| — | `FORGE_HOME` | `~/.forge` | Where the database and worktrees live |
| `--budget` | `FORGE_DAILY_BUDGET` | `5.0` | Daily LLM spend cap in USD |
| `--model` | `FORGE_MODEL` | `claude-opus-5-5` | Claude model id |
| `--effort` | `FORGE_EFFORT` | `high` | `low` · `medium` · `high` · `xhigh` · `max` |
| — | `ANTHROPIC_API_KEY` | — | Credentials (or an `ant auth login` profile) |

## A typical session

```bash
forge repo add ~/code/SouL-Flame-CLM --test-cmd "pytest -q"
forge scout
forge tasks --status proposed

forge run 8c1e  --until planned     # cheap: look at the plan first
forge show 8c1e
forge run 8c1e                      # implement, test, review
forge show 8c1e --diff

forge approve 8c1e
forge publish 8c1e
```

## Where things live

```
~/.forge/
├── forge.db                    # the event log (SQLite)
└── worktrees/<repo>-<id>/      # one isolated checkout per task, branch forge/<id>
```

Worktrees are ordinary git worktrees: `cd` into one to inspect or tweak a change before approving it.
