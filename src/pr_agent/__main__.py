"""Kullanım: uv run python -m pr_agent <repo_yolu>"""

import sys
from pathlib import Path

from .agent import run_agent
from .sandbox import DockerSandbox


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python -m pr_agent <repo_path>")
    repo = Path(sys.argv[1])
    with DockerSandbox(repo) as sandbox:
        result = run_agent(repo, sandbox=sandbox)
    print(f"\nstatus: {result.status} ({result.iterations} iterations)\n\n{result.summary}")


if __name__ == "__main__":
    main()
