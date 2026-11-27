"""Ajanın çalışma alanı içinde kullandığı araçlar.

Her araç bir string döner. Hata durumunda ToolError fırlatır; döngü bunu
`is_error: True` olan bir tool_result'a çevirir.
"""

import shlex
import subprocess
from pathlib import Path

# Ajanın çalıştırabileceği komutların ilk kelimesi. Komutlar DockerSandbox
# içinde çalışır; bu liste ek bir savunma katmanıdır.
ALLOWED_COMMANDS = {"pytest", "python", "python3", "ruff", "ls", "cat", "grep"}
COMMAND_TIMEOUT = 120
MAX_OUTPUT = 20_000


class ToolError(Exception):
    pass


def run_local(args: list[str], timeout: int, cwd: Path) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "")


class Workspace:
    def __init__(self, root: Path, sandbox=None):
        self.root = root.resolve()
        self.sandbox = sandbox  # None → komutlar yerelde çalışır (sadece testler için)

    def _path(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if not p.is_relative_to(self.root):
            raise ToolError(f"Path is outside the workspace: {rel}")
        return p

    def list_files(self, path: str = ".") -> str:
        base = self._path(path)
        if not base.is_dir():
            raise ToolError(f"Not a directory: {path}")
        files = [
            str(f.relative_to(self.root))
            for f in sorted(base.rglob("*"))
            if f.is_file() and not any(part.startswith(".") or part == "__pycache__"
                                       for part in f.relative_to(self.root).parts)
        ]
        return "\n".join(files) or "(empty)"

    def read_file(self, path: str) -> str:
        p = self._path(path)
        if not p.is_file():
            raise ToolError(f"File not found: {path}")
        return p.read_text()

    def edit_file(self, path: str, old: str, new: str) -> str:
        p = self._path(path)
        # Korkuluk: ajan testi değiştirerek "geçirmesin".
        if p.name.startswith("test_") or "tests" in p.relative_to(self.root).parts:
            raise ToolError("Editing test files is not allowed. Fix the source code instead.")
        if not old:  # boş old = yeni dosya oluştur
            if p.exists():
                raise ToolError(f"File already exists: {path}")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(new)
            return f"Created {path}"
        text = self.read_file(path)
        count = text.count(old)
        if count != 1:
            raise ToolError(f"`old` must match exactly once in {path}; found {count} matches")
        p.write_text(text.replace(old, new, 1))
        return f"Edited {path}"

    def run_command(self, command: str) -> str:
        args = shlex.split(command)
        if not args or args[0] not in ALLOWED_COMMANDS:
            raise ToolError(f"Command not allowed. Allowed: {sorted(ALLOWED_COMMANDS)}")
        if self.sandbox:
            proc = self.sandbox.run(args, COMMAND_TIMEOUT)
        else:
            proc = run_local(args, COMMAND_TIMEOUT, self.root)
        if proc.returncode == 124:
            raise ToolError(f"Command timed out after {COMMAND_TIMEOUT}s")
        out = f"exit_code: {proc.returncode}\n{proc.stdout}{proc.stderr}"
        return out[-MAX_OUTPUT:]


TOOL_SCHEMAS = [
    {
        "name": "list_files",
        "description": "List files in the repository, recursively, relative to the repo root.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Directory, e.g. '.'"}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "read_file",
        "description": "Read a text file from the repository.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "edit_file",
        "description": (
            "Replace the exact text `old` with `new` in a file. `old` must occur exactly once. "
            "Pass an empty `old` to create a new file."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old": {"type": "string"},
                "new": {"type": "string"},
            },
            "required": ["path", "old", "new"],
            "additionalProperties": False,
        },
    },
    {
        "name": "run_command",
        "description": (
            "Run a shell command in the repo root and return exit code and output. "
            f"Only these programs are allowed: {', '.join(sorted(ALLOWED_COMMANDS))}."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"command": {"type": "string", "description": "e.g. 'pytest -q'"}},
            "required": ["command"],
            "additionalProperties": False,
        },
    },
    {
        "name": "finish",
        "description": "Call once when you are done. Report what you found and what you changed.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["fixed", "no_issues", "could_not_fix"]},
                "summary": {"type": "string", "description": "Markdown summary for the PR comment."},
            },
            "required": ["status", "summary"],
            "additionalProperties": False,
        },
    },
]
