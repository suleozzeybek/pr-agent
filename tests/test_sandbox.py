"""DockerSandbox izolasyon testleri. Docker veya imaj yoksa atlanır."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from pr_agent.sandbox import IMAGE, DockerSandbox
from pr_agent.tools import ToolError, Workspace

DEMO = Path(__file__).parent.parent / "examples" / "demo_repo"

has_image = shutil.which("docker") and subprocess.run(
    ["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0
pytestmark = pytest.mark.skipif(not has_image, reason=f"docker image {IMAGE} not available")


@pytest.fixture
def sandbox():
    # Colima sadece $HOME'u paylaşır; bu yüzden pytest'in tmp_path'i kullanılamaz.
    with tempfile.TemporaryDirectory(dir=Path.home() / ".cache") as d:
        repo = Path(d) / "repo"
        shutil.copytree(DEMO, repo)
        with DockerSandbox(repo) as sb:
            yield sb


@pytest.mark.skipif(sys.platform == "linux", reason="Linux Docker has no VM; all folders are shared")
def test_unshared_folder_detected(tmp_path):
    shutil.copytree(DEMO, tmp_path / "repo")
    with pytest.raises(RuntimeError, match="not visible inside Docker"):
        DockerSandbox(tmp_path / "repo").__enter__()


def test_tests_run_inside_container(sandbox):
    out = Workspace(sandbox.repo, sandbox).run_command("pytest -q")
    assert "exit_code: 1" in out and "2 failed, 1 passed" in out


def test_no_network(sandbox):
    out = Workspace(sandbox.repo, sandbox).run_command(
        "python -c \"import socket; socket.create_connection(('1.1.1.1', 80), timeout=3)\"")
    assert "exit_code: 1" in out and "OSError" in out


def test_host_filesystem_not_visible(sandbox):
    home = str(Path.home())
    out = Workspace(sandbox.repo, sandbox).run_command(f"ls {home}")
    assert "exit_code: 0" not in out


def test_root_filesystem_read_only(sandbox):
    out = Workspace(sandbox.repo, sandbox).run_command("python -c \"open('/etc/x','w')\"")
    assert "Read-only file system" in out


def test_timeout_kills_command(sandbox, monkeypatch):
    monkeypatch.setattr("pr_agent.tools.COMMAND_TIMEOUT", 1)
    with pytest.raises(ToolError, match="timed out"):
        Workspace(sandbox.repo, sandbox).run_command("python -c \"import time; time.sleep(5)\"")
