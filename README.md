# pr-agent: autonomous PR review and fix agent

![tests](https://github.com/suleozzeybek/pr-agent/actions/workflows/test.yml/badge.svg)

A GitHub App that runs when a pull request is opened or updated. It clones the PR branch into an isolated Docker container, lets a Claude agent run the tests, find the root cause and fix the source code, then pushes the fix to the PR and posts a summary comment.

The point of the project: **managing an agent's tool use (file edits, terminal commands, git) safely and autonomously.**

## How it works

```
GitHub ──webhook──▶ server.py ──▶ jobqueue.py ──▶ pipeline.py
  ▲                 signature      one worker,      │
  │                 check,         coalesce per PR  ├─ clone PR branch (gitops.py)
  │                 filters                         ├─ start container (sandbox.py)
  │                                                 ├─ agent loop (agent.py + tools.py)
  └──────── push fix + PR comment ◀─────────────────┘
```

1. `server.py` checks the `X-Hub-Signature-256` signature. It ignores events that are not new or updated PRs, and it ignores pushes by the bot itself. It answers `202` right away.
2. `jobqueue.py` runs one job at a time. If a PR is still waiting in the queue when a new push arrives, only the latest push is processed.
3. `pipeline.py` clones the branch, starts a sandbox and runs the agent. If the agent fixed the code, it pushes a commit. Then it comments on the PR.
4. `agent.py` is a hand-written Claude `tool_use` loop. The agent has five tools: `list_files`, `read_file`, `edit_file`, `run_command` and `finish`.

## Design decisions

| Decision | Why |
|---|---|
| Hand-written agent loop instead of a framework | Full control over each tool call, its result and when to stop. Parallel tool results go back in one message. |
| Commands run in Docker with no network, a read-only root file system, CPU/memory/process/time limits and all capabilities dropped | PR code is untrusted. The agent runs it. |
| File reads and edits happen on the host, with path checks | Only code execution needs isolation. This keeps the tools simple. |
| The agent cannot edit test files | Otherwise it could "pass" by weakening the tests. |
| The token is not stored in `.git/config` and is redacted from errors | The repo is mounted into the sandbox, so the agent can read `.git/config`. The token is used only at push time. |
| No push to fork PRs; the comment shows the suggested diff instead | The installation token cannot write to forks, and the fork branch is not ours to change. |
| The bot ignores its own pushes | Otherwise every fix would trigger a new run (infinite loop). |
| Limits: 25 iterations, 1.5M tokens, 120 s per command; prompt caching on | Cost and runtime stay bounded even when the agent gets stuck. |
| Errors are posted as a PR comment | The PR author sees why a run failed, not only the server log. |

## Project layout

```
src/pr_agent/
  agent.py     Claude tool_use loop, limits, refusal handling
  tools.py     agent tools, path checks, command allowlist
  sandbox.py   Docker container per run
  gitops.py    clone / diff / commit / push, token redaction
  github.py    webhook signature, GitHub App token, PR comments
  pipeline.py  end-to-end handling of one PR event
  jobqueue.py  single-worker queue with per-PR coalescing
  server.py    FastAPI webhook endpoint
sandbox/Dockerfile       sandbox image (Python, pytest, ruff)
examples/demo_repo/      small repo with two seeded bugs
tests/                   27 tests, no API key needed
```

## Running the tests

The tests need no API key and no GitHub account. They use a fake Claude client, a mocked GitHub API and a local bare git repo as "origin". The sandbox and end-to-end tests use real Docker.

```bash
uv sync
docker build -t pr-agent-sandbox sandbox
uv run pytest
```

On macOS with Colima, Docker only sees folders under `$HOME`. The tests take this into account.

## Running against GitHub

1. Create a GitHub App: Settings → Developer settings → GitHub Apps → New.
   - Permissions: Contents (read & write), Pull requests (read & write).
   - Events: Pull request.
   - Download a private key (`*.pem`; ignored by git).
2. Set the environment variables:
   ```bash
   export GITHUB_APP_ID=...
   export GITHUB_PRIVATE_KEY_PATH=~/keys/pr-agent.pem
   export GITHUB_WEBHOOK_SECRET=...
   export GITHUB_BOT_LOGIN='your-app-name[bot]'
   export ANTHROPIC_API_KEY=...
   ```
3. Start the server and forward webhooks to it:
   ```bash
   uv run uvicorn pr_agent.server:app_from_env --factory --port 8000
   npx smee-client --url https://smee.io/<channel> --target http://localhost:8000/webhook
   ```

To run only the agent on a local folder:

```bash
cp -r examples/demo_repo ~/.cache/pr-agent-demo
uv run python -m pr_agent ~/.cache/pr-agent-demo
```

## Limitations and next steps

- Not yet run against a live GitHub App and the real Claude API; all tests use fakes.
- The queue lives in memory. Jobs waiting in the queue are lost if the server restarts (next step: Redis/RQ).
- The sandbox image supports Python projects only.
- The agent fixes failing tests. It does not yet post line-by-line review comments.
