import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from pr_agent.server import create_app

SECRET = "s3cret"
BOT = "pr-agent-demo[bot]"


@pytest.fixture
def setup():
    handled = []
    app = create_app(secret=SECRET, bot_login=BOT, submit=lambda e: handled.append(e) or True)
    return TestClient(app), handled


def post(client, event, kind="pull_request", secret=SECRET):
    body = json.dumps(event).encode()
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post("/webhook", content=body,
                       headers={"X-GitHub-Event": kind, "X-Hub-Signature-256": sig})


def pr_event(action="opened", sender="alice"):
    return {"action": action, "sender": {"login": sender}, "pull_request": {"number": 1}}


def test_bad_signature_rejected(setup):
    client, handled = setup
    assert post(client, pr_event(), secret="wrong").status_code == 401
    assert handled == []


def test_pr_opened_is_queued(setup):
    client, handled = setup
    r = post(client, pr_event())
    assert r.status_code == 202 and r.json()["status"] == "queued"
    assert handled == [pr_event()]


@pytest.mark.parametrize("kind, event", [
    ("push", pr_event()),
    ("pull_request", pr_event(action="closed")),
    ("pull_request", pr_event(action="synchronize", sender=BOT)),  # döngü koruması
])
def test_ignored_events(setup, kind, event):
    client, handled = setup
    r = post(client, event, kind=kind)
    assert r.json()["status"] == "ignored" and handled == []
