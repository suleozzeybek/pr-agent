"""Uçtan uca: yerel bir "origin" repo + sahte GitHub + sahte Claude + gerçek Docker sandbox."""

import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
from fakes import FakeClient, demo_fix_responses

from pr_agent import gitops
from pr_agent.pipeline import handle_pull_request, handle_safely
from pr_agent.sandbox import IMAGE

DEMO = Path(__file__).parent.parent / "examples" / "demo_repo"

has_image = shutil.which("docker") and subprocess.run(
    ["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0


class FakeGitHub:
    def __init__(self, origin: Path):
        self.origin = origin
        self.comments = []

    def installation_token(self, installation_id):
        return "ghs_fake"

    def clone_url(self, repo_full_name, token=None):
        # Token'lı URL yerel origin'e gider; token'sız olan "public" URL'dir.
        return str(self.origin) if token else f"https://github.com/{repo_full_name}.git"

    def comment(self, token, repo_full_name, pr_number, body):
        self.comments.append((repo_full_name, pr_number, body))


@pytest.fixture
def home_tmp():
    # Colima sadece $HOME'u paylaşır.
    with tempfile.TemporaryDirectory(dir=Path.home() / ".cache") as d:
        yield Path(d)


@pytest.fixture
def origin(home_tmp):
    """Demo repo'yu 'feature' dalında içeren bare origin."""
    src = home_tmp / "src"
    shutil.copytree(DEMO, src)
    g = lambda *a: gitops.git(src, *a)  # noqa: E731
    g("init", "-q", "-b", "feature")
    g("add", "-A")
    g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "buggy PR")
    bare = home_tmp / "origin.git"
    gitops.git(None, "clone", "-q", "--bare", str(src), str(bare))
    return bare


def event(head_repo="o/r"):
    return {
        "action": "opened", "sender": {"login": "alice"}, "installation": {"id": 1},
        "repository": {"full_name": "o/r"},
        "pull_request": {"number": 5, "head": {"ref": "feature", "repo": {"full_name": head_repo}}},
    }


def test_clone_does_not_store_token(home_tmp, origin):
    dest = home_tmp / "c"
    gitops.clone(str(origin), "https://github.com/o/r.git", "feature", dest)
    config = (dest / ".git" / "config").read_text()
    assert str(origin) not in config and "https://github.com/o/r.git" in config


def test_redacts_token_in_errors():
    with pytest.raises(RuntimeError) as e:
        gitops.git(None, "clone", "https://x-access-token:ghs_SECRET@127.0.0.1:1/x.git", "/nonexistent/x")
    assert "ghs_SECRET" not in str(e.value)


@pytest.mark.skipif(not has_image, reason=f"docker image {IMAGE} not available")
def test_same_repo_pr_gets_fix_pushed(home_tmp, origin):
    gh = FakeGitHub(origin)
    out = handle_pull_request(event(), gh=gh, work_dir=home_tmp / "work",
                              client=FakeClient(demo_fix_responses()), log=lambda *_: None)

    assert out == "o/r#5: fixed"
    # Origin'de yeni commit var ve testler orada geçiyor.
    check = home_tmp / "check"
    gitops.git(None, "clone", "-q", "-b", "feature", str(origin), str(check))
    assert gitops.git(check, "log", "-1", "--format=%an").strip() == gitops.BOT_NAME
    assert gitops.git(check, "show", "--stat", "--format=", "HEAD").strip().startswith("cart.py")
    r = subprocess.run(["uv", "run", "--project", str(Path(__file__).parent.parent),
                        "pytest", "-q", "-p", "no:cacheprovider"], cwd=check, capture_output=True)
    assert r.returncode == 0
    # Yorum yazıldı ve commit'e atıf yapıyor.
    [(repo, number, body)] = gh.comments
    assert (repo, number) == ("o/r", 5) and "`fixed`" in body and "Pushed fix in" in body


@pytest.mark.skipif(not has_image, reason=f"docker image {IMAGE} not available")
def test_fork_pr_gets_diff_comment_without_push(home_tmp, origin):
    before = gitops.git(origin, "rev-parse", "feature")
    gh = FakeGitHub(origin)
    handle_pull_request(event(head_repo="someone/r"), gh=gh, work_dir=home_tmp / "work",
                        client=FakeClient(demo_fix_responses()), log=lambda *_: None)

    assert gitops.git(origin, "rev-parse", "feature") == before  # push yok
    [(_, _, body)] = gh.comments
    assert "from a fork" in body and "```diff" in body and "discount_percent) / 100" in body


def test_failure_posts_error_comment_without_token(home_tmp):
    gh = FakeGitHub(home_tmp / "missing.git")  # klon başarısız olur
    gh.clone_url = lambda name, token=None: (
        f"https://x-access-token:{token}@127.0.0.1:1/{name}.git" if token else "https://github.com/o/r.git")
    out = handle_safely(event(), gh=gh, work_dir=home_tmp / "work", log=lambda *_: None)

    assert out == "o/r#5: error"
    [(_, _, body)] = gh.comments
    assert "`error`" in body and "git clone" in body and "ghs_fake" not in body
