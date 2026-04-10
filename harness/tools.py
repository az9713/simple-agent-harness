"""
Four tools available to Claude-role agents.

Design principle (Vercel): minimal, orthogonal tools reduce token cost and
decision overhead for the model. bash() is the power tool; the other three
exist only to avoid re-reading large files or spawning shell subprocesses for
trivial lookups.

Security: path-escape validation on read_file/write_file ensures the agent
cannot walk outside the working directory.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Shared path validation
# ---------------------------------------------------------------------------

def _resolve_safe(path: str, cwd: Path) -> Path:
    """Resolve *path* relative to *cwd*; raise ValueError if it escapes cwd."""
    resolved = (cwd / path).resolve()
    try:
        resolved.relative_to(cwd.resolve())
    except ValueError:
        raise ValueError(
            f"Path '{path}' resolves to '{resolved}' which is outside the "
            f"working directory '{cwd}'. Access denied."
        )
    return resolved


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def bash(cmd: str, timeout: int = 30, cwd: Optional[str] = None) -> str:
    """
    Run *cmd* in a subprocess shell and return combined stdout+stderr.

    This is the power tool — use it for: running tests, installing packages,
    git operations, compiling, anything not covered by the other three tools.
    Output is capped at 8 000 chars to prevent context flooding.
    """
    working_dir = Path(cwd).resolve() if cwd else Path.cwd()
    try:
        result = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(working_dir),
        )
        output = result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        output = f"[bash] Command timed out after {timeout}s: {cmd}"
    except Exception as exc:
        output = f"[bash] Error executing command: {exc}"

    cap = 8_000
    if len(output) > cap:
        output = output[:cap] + f"\n...[truncated {len(output) - cap} chars]"
    return output


def read_file(path: str, start: int = 1, end: Optional[int] = None, cwd: Optional[str] = None) -> str:
    """
    Read lines *start*–*end* (1-indexed, inclusive) from *path*.

    Prefer this over re-running `cat` in bash to avoid redundant subprocess
    overhead and to get clean line-numbered output for reference.
    Output is capped at 8 000 chars.
    """
    working_dir = Path(cwd).resolve() if cwd else Path.cwd()
    try:
        resolved = _resolve_safe(path, working_dir)
    except ValueError as e:
        return f"[read_file] {e}"

    if not resolved.exists():
        return f"[read_file] File not found: {path}"
    if not resolved.is_file():
        return f"[read_file] Not a file: {path}"

    try:
        lines = resolved.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception as exc:
        return f"[read_file] Could not read '{path}': {exc}"

    start_idx = max(0, start - 1)
    end_idx = end if end is not None else len(lines)
    selected = lines[start_idx:end_idx]

    numbered = "\n".join(f"{start_idx + i + 1}\t{line}" for i, line in enumerate(selected))
    cap = 8_000
    if len(numbered) > cap:
        numbered = numbered[:cap] + f"\n...[truncated {len(numbered) - cap} chars]"
    return numbered


def write_file(path: str, content: str, cwd: Optional[str] = None) -> str:
    """
    Write *content* to *path* atomically (write to temp, rename).

    Creates parent directories as needed. Returns a one-line confirmation or
    an error message.
    """
    working_dir = Path(cwd).resolve() if cwd else Path.cwd()
    try:
        resolved = _resolve_safe(path, working_dir)
    except ValueError as e:
        return f"[write_file] {e}"

    try:
        resolved.parent.mkdir(parents=True, exist_ok=True)
        tmp = resolved.with_suffix(resolved.suffix + ".tmp")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(resolved)
        return f"[write_file] Written {len(content)} chars to {path}"
    except Exception as exc:
        return f"[write_file] Could not write '{path}': {exc}"


def search(pattern: str, path: str = ".", cwd: Optional[str] = None) -> str:
    """
    Search for *pattern* (regex) in files under *path* using ripgrep if
    available, falling back to Python stdlib. Returns matching lines with
    file:line format. Output capped at 4 000 chars.
    """
    working_dir = Path(cwd).resolve() if cwd else Path.cwd()
    try:
        search_root = _resolve_safe(path, working_dir)
    except ValueError as e:
        return f"[search] {e}"

    import shutil

    cap = 4_000

    if shutil.which("rg"):
        result = subprocess.run(
            ["rg", "--line-number", "--with-filename", pattern, str(search_root)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        output = result.stdout or result.stderr or "[search] No matches found"
    else:
        # stdlib fallback
        matches: list[str] = []
        for root, dirs, files in os.walk(search_root):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for fname in files:
                fpath = Path(root) / fname
                try:
                    for lineno, line in enumerate(
                        fpath.read_text(encoding="utf-8", errors="replace").splitlines(),
                        start=1,
                    ):
                        import re
                        if re.search(pattern, line):
                            rel = fpath.relative_to(working_dir)
                            matches.append(f"{rel}:{lineno}: {line}")
                except Exception:
                    continue
        output = "\n".join(matches) if matches else "[search] No matches found"

    if len(output) > cap:
        output = output[:cap] + f"\n...[truncated {len(output) - cap} chars]"
    return output


# ---------------------------------------------------------------------------
# Tool registry: schema definitions for the Anthropic tool_use API
# ---------------------------------------------------------------------------

TOOL_SCHEMAS = {
    "bash": {
        "name": "bash",
        "description": (
            "Run a shell command and return combined stdout+stderr. "
            "Use for: running tests, file operations via shell, git, installs, compiles. "
            "Output capped at 8 000 chars. Timeout default 30s."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "cmd": {"type": "string", "description": "Shell command to execute"},
                "timeout": {
                    "type": "integer",
                    "description": "Timeout in seconds (default 30)",
                    "default": 30,
                },
            },
            "required": ["cmd"],
        },
    },
    "read_file": {
        "name": "read_file",
        "description": (
            "Read lines from a file (1-indexed). "
            "Prefer this over cat in bash to get line-numbered output cheaply."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path relative to working directory"},
                "start": {"type": "integer", "description": "First line to read (default 1)", "default": 1},
                "end": {"type": "integer", "description": "Last line to read (inclusive, default: EOF)"},
            },
            "required": ["path"],
        },
    },
    "write_file": {
        "name": "write_file",
        "description": (
            "Write content to a file atomically. Creates parent directories as needed. "
            "Overwrites existing files."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path relative to working directory"},
                "content": {"type": "string", "description": "Full file content to write"},
            },
            "required": ["path", "content"],
        },
    },
    "search": {
        "name": "search",
        "description": (
            "Search for a regex pattern in files. Uses ripgrep if available, "
            "otherwise Python stdlib. Returns file:line matches."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Regex pattern to search for"},
                "path": {
                    "type": "string",
                    "description": "Directory or file to search in (default: '.')",
                    "default": ".",
                },
            },
            "required": ["pattern"],
        },
    },
}


def dispatch(tool_name: str, tool_input: dict, cwd: Optional[str] = None) -> str:
    """Dispatch a tool call from Claude's response to the correct function."""
    _cwd = cwd  # passed to each tool
    if tool_name == "bash":
        return bash(
            cmd=tool_input["cmd"],
            timeout=tool_input.get("timeout", 30),
            cwd=_cwd,
        )
    elif tool_name == "read_file":
        return read_file(
            path=tool_input["path"],
            start=tool_input.get("start", 1),
            end=tool_input.get("end"),
            cwd=_cwd,
        )
    elif tool_name == "write_file":
        return write_file(
            path=tool_input["path"],
            content=tool_input["content"],
            cwd=_cwd,
        )
    elif tool_name == "search":
        return search(
            pattern=tool_input["pattern"],
            path=tool_input.get("path", "."),
            cwd=_cwd,
        )
    else:
        return f"[dispatch] Unknown tool: '{tool_name}'"
