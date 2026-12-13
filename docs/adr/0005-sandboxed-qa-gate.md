# ADR 0005: The QA gate runs agent code in a sandbox

**Status:** accepted, 2026-12-13

## Context
The QA gate executes code an LLM just wrote, on the developer's machine, with their network and their environment, which usually holds API keys. Prompt injection through repository content is the main threat to coding agents, and approval prompts or allowlists inside the agent have repeatedly proved bypassable. Security guidance converges on enforcing limits at the sandbox and network layer.

## Decision
- A repository can name a Docker image (`forge repo sandbox <repo> --image IMG`, recorded as a `repo.updated` event). The tests then run with `docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges`, CPU, memory and process limits, only the worktree bind-mounted at `/work`, `HOME` on a tmpfs, and no host environment variables.
- The image must already contain the dependencies: network exists at image build time, never at test time.
- If an image is configured and Docker is missing or cannot start (`docker run` exit 125), the gate **fails closed**. It does not fall back to the host, and the task fails without a revision, because the Developer cannot fix it.
- Without an image, tests run on the host as before, but variables whose names look like credentials are removed, and `forge run` warns on every run.

## Consequences
- A malicious or broken change cannot reach the network or files outside its worktree during tests.
- Users must build a test image per project; the docs show a three-line Dockerfile.
- Containers on Linux run as the invoking user so worktree cleanup keeps working. A test that itself exits 125 is indistinguishable from a Docker failure, which is acceptable for now.
