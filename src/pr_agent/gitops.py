"""PR dalını klonlama, commit ve push.

Token klonlanan repo'nun .git/config dosyasında kalmaz. Repo sandbox'a
bağlandığı için ajan bu dosyayı okuyabilir; token sadece push anında kullanılır.
"""

import re
import subprocess
from pathlib import Path

BOT_NAME = "pr-agent[bot]"
BOT_EMAIL = "pr-agent[bot]@users.noreply.github.com"
# Sandbox'taki komutların ürettiği dosyalar commit'e girmesin.
IGNORED = ["__pycache__/", ".pytest_cache/", ".ruff_cache/", "*.pyc"]


def _redact(text: str) -> str:
    return re.sub(r"x-access-token:[^@]+@", "x-access-token:***@", text)


def git(repo: Path | None, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    if proc.returncode != 0:
        # Hata mesajı loglara gider; token'ı gizle.
        raise RuntimeError(_redact(f"git {' '.join(args)} failed: {proc.stderr.strip()}"))
    return proc.stdout


def clone(auth_url: str, public_url: str, branch: str, dest: Path) -> None:
    git(None, "clone", "--depth", "50", "--branch", branch, auth_url, str(dest))
    git(dest, "remote", "set-url", "origin", public_url)
    with open(dest / ".git" / "info" / "exclude", "a") as f:
        f.write("\n".join(IGNORED) + "\n")


def diff(repo: Path) -> str:
    git(repo, "add", "-A")
    return git(repo, "diff", "--cached")


def commit_and_push(repo: Path, auth_url: str, branch: str, message: str) -> str | None:
    """Değişiklik varsa commit atıp push eder ve commit SHA'sını döner; yoksa None."""
    git(repo, "add", "-A")
    if not git(repo, "status", "--porcelain").strip():
        return None
    git(repo, "-c", f"user.name={BOT_NAME}", "-c", f"user.email={BOT_EMAIL}",
        "commit", "-m", message)
    git(repo, "push", auth_url, f"HEAD:{branch}")
    return git(repo, "rev-parse", "HEAD").strip()
