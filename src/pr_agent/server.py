"""GitHub webhook sunucusu.

Çalıştırma:
    uv run uvicorn pr_agent.server:app_from_env --factory --port 8000
"""

import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request

from .github import GitHubApp, verify_signature
from .jobqueue import PRQueue
from .pipeline import handle_safely, skip_reason


def create_app(*, secret: str, bot_login: str, submit) -> FastAPI:
    """`submit(event) -> bool`: işi kuyruğa ekler; birleştirildiyse False döner."""
    app = FastAPI(title="pr-agent")

    @app.post("/webhook", status_code=202)
    async def webhook(request: Request):
        body = await request.body()
        if not verify_signature(secret, body, request.headers.get("X-Hub-Signature-256")):
            raise HTTPException(401, "invalid signature")
        if request.headers.get("X-GitHub-Event") != "pull_request":
            return {"status": "ignored", "reason": "not a pull_request event"}
        event = json.loads(body)
        if reason := skip_reason(event, bot_login):
            return {"status": "ignored", "reason": reason}
        # GitHub 10 sn içinde yanıt bekler; asıl iş kuyruktaki worker'da çalışır.
        return {"status": "queued" if submit(event) else "coalesced"}

    return app


def app_from_env() -> FastAPI:
    gh = GitHubApp(os.environ["GITHUB_APP_ID"],
                   Path(os.environ["GITHUB_PRIVATE_KEY_PATH"]).read_text())
    work_dir = Path(os.environ.get("PR_AGENT_WORK_DIR", Path.home() / ".cache/pr-agent/work"))
    jobs = PRQueue(lambda event: handle_safely(event, gh=gh, work_dir=work_dir))
    return create_app(
        secret=os.environ["GITHUB_WEBHOOK_SECRET"],
        bot_login=os.environ["GITHUB_BOT_LOGIN"],  # ör. "my-pr-agent[bot]"
        submit=jobs.submit,
    )
