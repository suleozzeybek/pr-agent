"""Ajan komutlarını izole bir Docker container'ında çalıştırır.

Repo container'a /work olarak bağlanır. Dosya okuma/yazma host'ta kalır
(Workspace yol kontrolü yapar); kod çalıştırma sadece container'da olur.
"""

import os
import subprocess
from pathlib import Path

IMAGE = "pr-agent-sandbox"


class DockerSandbox:
    def __init__(self, repo: Path, image: str = IMAGE):
        self.repo = repo.resolve()
        self.image = image
        self.container_id: str | None = None

    def __enter__(self):
        cmd = [
            "docker", "run", "-d", "--rm",
            "--network", "none",            # dışarı erişim yok (token sızdırma, indirme)
            "--memory", "1g", "--cpus", "1", "--pids-limit", "256",
            "--read-only", "--tmpfs", "/tmp",  # sadece /work ve /tmp yazılabilir
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--user", f"{os.getuid()}:{os.getgid()}",
            "-v", f"{self.repo}:/work",
            self.image, "sleep", "infinity",
        ]
        self.container_id = subprocess.run(cmd, capture_output=True, text=True,
                                           check=True).stdout.strip()
        # Docker VM'i (ör. Colima) host klasörünü paylaşmıyorsa /work boş görünür.
        if any(self.repo.iterdir()) and not self.run(["ls", "-A", "/work"], 10).stdout.strip():
            self.__exit__()
            raise RuntimeError(f"{self.repo} is not visible inside Docker. "
                               "Put the repo under a folder shared with the Docker VM (e.g. $HOME).")
        return self

    def __exit__(self, *exc):
        if self.container_id:
            subprocess.run(["docker", "rm", "-f", self.container_id], capture_output=True)
            self.container_id = None

    def run(self, args: list[str], timeout: int) -> subprocess.CompletedProcess:
        # Süre sınırı container içinde uygulanır; böylece süreç gerçekten ölür.
        # timeout aşılırsa çıkış kodu 124 olur.
        return subprocess.run(
            ["docker", "exec", self.container_id, "timeout", str(timeout), *args],
            capture_output=True, text=True,
        )
