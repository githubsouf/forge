# AI contribution policy

FORGE can prepare changes for repositories you do not own. That power comes with obligations to the maintainers who will have to read them. These rules apply to every contribution FORGE helps produce outside this ecosystem.

## Rules

1. **Read the project's own policy first.** Many projects restrict or forbid AI-generated contributions. If a project forbids it, FORGE is not used there. Full stop.
2. **A human owns every change.** Before submitting, the human contributor must understand every line, be able to defend it in review, and be willing to maintain it.
3. **Reproduce before fixing.** A bug fix is only proposed after the bug has been reproduced locally.
4. **Check for duplicates.** Search existing issues and pull requests before opening anything.
5. **Small and focused.** One logical change per PR. No drive-by reformatting, no unrelated "improvements".
6. **Disclose.** State in the PR that AI tooling assisted, if the project asks for that or if it is relevant to review.
7. **Never optimise for metrics.** No PRs to inflate contribution counts, no trivial typo-farming, no mass changes across many repositories. GitHub's own guidelines discourage AI-generated content used to inflate reputation.
8. **Respect maintainers' time.** If a maintainer declines, accept it. Do not re-submit the same change.

## How FORGE enforces part of this

- Publishing requires an explicit `forge approve` by a human — the pipeline cannot approve itself.
- PRs always open as **drafts**.
- The PR body states that FORGE prepared the change and a human approved it.
- Writes to CI workflows and secret files are refused by the path guard.
