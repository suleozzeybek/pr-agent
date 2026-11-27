"""Bir pull_request olayını uçtan uca işler: klon → ajan → commit/push → yorum."""

import tempfile
from pathlib import Path

from . import gitops
from .agent import AgentResult, run_agent
from .sandbox import DockerSandbox

HANDLED_ACTIONS = {"opened", "synchronize", "reopened"}
MAX_DIFF_IN_COMMENT = 6000


def skip_reason(event: dict, bot_login: str) -> str | None:
    """Olay işlenmeyecekse nedenini döner."""
    if event.get("action") not in HANDLED_ACTIONS:
        return f"action '{event.get('action')}' ignored"
    if event["sender"]["login"] == bot_login:
        return "push by the bot itself ignored (loop guard)"
    return None


def format_comment(result: AgentResult, sha: str | None, fork_diff: str) -> str:
    lines = [f"### 🤖 pr-agent: `{result.status}`", "", result.summary]
    if sha:
        lines += ["", f"Pushed fix in {sha[:7]}."]
    if fork_diff:
        lines += ["", "This PR comes from a fork, so I did not push. Suggested change:",
                  "```diff", fork_diff[:MAX_DIFF_IN_COMMENT], "```"]
    return "\n".join(lines)


def handle_pull_request(event: dict, *, gh, work_dir: Path, client=None, log=print) -> str:
    pr = event["pull_request"]
    base_repo = event["repository"]["full_name"]
    head_repo = pr["head"]["repo"]["full_name"]
    branch = pr["head"]["ref"]
    # Fork PR'larında token'ın yazma yetkisi yok; güvenilmeyen dala push yapmayız.
    is_fork = head_repo != base_repo

    token = gh.installation_token(event["installation"]["id"])
    auth_url = gh.clone_url(head_repo, token)
    work_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=work_dir) as d:
        repo = Path(d) / "repo"
        gitops.clone(auth_url, gh.clone_url(head_repo), branch, repo)
        with DockerSandbox(repo) as sandbox:
            result = run_agent(repo, sandbox=sandbox, client=client, log=log)

        sha, fork_diff = None, ""
        if result.status == "fixed":
            if is_fork:
                fork_diff = gitops.diff(repo)
            else:
                sha = gitops.commit_and_push(repo, auth_url, branch,
                                             "fix: make failing tests pass (pr-agent)")

    gh.comment(token, base_repo, pr["number"], format_comment(result, sha, fork_diff))
    return f"{base_repo}#{pr['number']}: {result.status}"


def handle_safely(event: dict, *, gh, work_dir: Path, client=None, log=print) -> str:
    """handle_pull_request'i çalıştırır; hata olursa PR'a kısa bir hata yorumu yazar."""
    repo, number = event["repository"]["full_name"], event["pull_request"]["number"]
    try:
        return handle_pull_request(event, gh=gh, work_dir=work_dir, client=client, log=log)
    except Exception as e:
        message = gitops.redact(f"{type(e).__name__}: {e}")[:1000]
        log(f"{repo}#{number} failed: {message}")
        try:
            token = gh.installation_token(event["installation"]["id"])
            gh.comment(token, repo, number,
                       f"### 🤖 pr-agent: `error`\n\nI could not finish this run.\n\n```\n{message}\n```")
        except Exception as e2:
            log(f"{repo}#{number} could not post error comment: {gitops.redact(str(e2))}")
        return f"{repo}#{number}: error"
