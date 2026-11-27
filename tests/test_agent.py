"""API çağrısı yapmadan araçları ve döngüyü test eder (sahte istemci ile)."""

import shutil
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from fakes import FakeClient, demo_fix_responses

from pr_agent.agent import run_agent
from pr_agent.tools import ToolError, Workspace

DEMO = Path(__file__).parent.parent / "examples" / "demo_repo"


@pytest.fixture
def repo(tmp_path):
    dst = tmp_path / "repo"
    shutil.copytree(DEMO, dst)
    return dst


def test_path_escape_blocked(repo):
    with pytest.raises(ToolError):
        Workspace(repo).read_file("../../etc/passwd")


def test_command_allowlist(repo):
    with pytest.raises(ToolError):
        Workspace(repo).run_command("rm -rf .")
    assert "exit_code: 1" in Workspace(repo).run_command("pytest -q")


def test_edit_requires_unique_match(repo):
    ws = Workspace(repo)
    with pytest.raises(ToolError):
        ws.edit_file("cart.py", "prices", "x")  # birden çok eşleşme


def test_test_files_protected(repo):
    with pytest.raises(ToolError):
        Workspace(repo).edit_file("test_cart.py", "== 180", "== 190")


def test_loop_fixes_demo_repo(repo):
    client = FakeClient(demo_fix_responses())

    result = run_agent(repo, sandbox=None, client=client, log=lambda *_: None)

    assert result.status == "fixed" and result.iterations == 4
    assert "exit_code: 0" in Workspace(repo).run_command("pytest -q")
    # İki paralel sonucun tek user mesajında gittiğini doğrula.
    third_call_msgs = client.calls[2]["messages"]
    assert [r["tool_use_id"] for r in third_call_msgs[-1]["content"]] == ["t2", "t3"]


def test_loop_stops_on_refusal(repo):
    client = FakeClient([NS(stop_reason="refusal", content=[])])
    assert run_agent(repo, sandbox=None, client=client, log=lambda *_: None).status == "refusal"


def test_loop_stops_on_token_budget(repo, monkeypatch):
    monkeypatch.setattr("pr_agent.agent.MAX_TOTAL_TOKENS", 200)
    client = FakeClient(demo_fix_responses())  # her tur 150 token sayar
    result = run_agent(repo, sandbox=None, client=client, log=lambda *_: None)
    assert result.status == "budget_exceeded" and result.iterations == 2
