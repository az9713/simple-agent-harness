# Tools Reference

Four tools are available to Claude agents. The available subset depends on the role. See [Minimal Tool Set](../concepts/minimal-tool-set.md) for the design rationale.

**Role availability:**

| Tool | Planner | Generator | Evaluator |
|------|---------|-----------|-----------|
| `bash` | Yes | Yes | Yes |
| `read_file` | Yes | Yes | Yes |
| `write_file` | No | Yes | No |
| `search` | Yes | Yes | Yes |

---

## `bash`

Run a shell command and return combined stdout + stderr.

**Parameters:**

| Name | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `cmd` | string | Yes | — | Shell command to execute |
| `timeout` | integer | No | 30 | Timeout in seconds |

**Returns:** Combined stdout + stderr as a string. Output is capped at 8,000 chars. If the command times out, returns `[bash] Command timed out after Ns: <cmd>`.

**Working directory:** The `bash` tool runs in the session's working directory (passed as `--dir` to the CLI, or `cwd` if not specified).

**Examples:**

```json
{"cmd": "python -m pytest -q"}
{"cmd": "pip install requests", "timeout": 60}
{"cmd": "git status --short"}
{"cmd": "rg 'def upload' src/"}
```

**Notes:**
- `bash` has no path restriction — it can run any command the user's OS permits.
- For large output, pipe through `head`: `{"cmd": "cat big_file.py | head -50"}`
- Exit code is not separately available; use `echo "exit: $?"` at the end of the command if needed.

---

## `read_file`

Read a range of lines from a file with 1-based line numbers.

**Parameters:**

| Name | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `path` | string | Yes | — | File path relative to working directory |
| `start` | integer | No | 1 | First line to read (1-indexed, inclusive) |
| `end` | integer | No | EOF | Last line to read (1-indexed, inclusive) |

**Returns:** Lines in `N\tcontent` format (tab-separated line number and content). Output is capped at 8,000 chars.

**Path restriction:** Path must resolve within the working directory. Paths that escape (e.g., `../../etc/passwd`) return an error string.

**Examples:**

```json
{"path": "fizzbuzz.py"}
{"path": "src/auth.ts", "start": 10, "end": 50}
{"path": "tests/test_api.py", "start": 1, "end": 30}
```

**Error cases:**
- File not found: `[read_file] File not found: <path>`
- Not a file: `[read_file] Not a file: <path>`
- Path escape: `[read_file] Path '...' resolves outside working directory`

**Why use this instead of `bash cat`?** `read_file` returns line-numbered output without spawning a subprocess. Use it for cheap inspections. Use `bash cat` when you need raw output without numbers, or when piping.

---

## `write_file`

Write content to a file atomically. Creates parent directories as needed. Overwrites existing files.

**Parameters:**

| Name | Type | Required | Description |
|------|------|----------|-------------|
| `path` | string | Yes | File path relative to working directory |
| `content` | string | Yes | Full file content to write |

**Returns:** Confirmation string on success: `[write_file] Written N chars to <path>`. Error string on failure.

**Atomic write:** The tool writes to a `.tmp` sibling file, then renames it to the target path. This prevents partial writes if the process is interrupted.

**Path restriction:** Path must resolve within the working directory.

**Examples:**

```json
{"path": "fizzbuzz.py", "content": "def fizzbuzz(n):\n    ..."}
{"path": "src/utils/helpers.py", "content": "..."}
{"path": "tests/test_fizzbuzz.py", "content": "import pytest\n..."}
```

**Notes:**
- Always writes the complete file content — there is no append or patch mode. To modify an existing file, use `read_file` to get the current content, modify it, then call `write_file` with the updated content.
- Parent directories are created automatically.

---

## `search`

Search for a regex pattern in files. Uses ripgrep (`rg`) when available, falls back to Python stdlib.

**Parameters:**

| Name | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `pattern` | string | Yes | — | Regex pattern to search for |
| `path` | string | No | `.` | Directory or file to search in |

**Returns:** Matching lines in `file:lineno: content` format. Output is capped at 4,000 chars. Returns `[search] No matches found` if no matches.

**Path restriction:** The search root must resolve within the working directory.

**Examples:**

```json
{"pattern": "def fizzbuzz"}
{"pattern": "import pytest", "path": "tests/"}
{"pattern": "TODO|FIXME"}
{"pattern": "class.*Error", "path": "src/"}
```

**Notes:**
- When ripgrep is available, hidden directories (`.git`, etc.) are excluded by default.
- The stdlib fallback skips directories starting with `.`.
- For case-insensitive search, use `(?i)pattern` in the regex.

---

## `dispatch()` — programmatic tool invocation

The `dispatch()` function in `tools.py` is what the harness calls to route Claude's `tool_use` blocks to the correct Python function:

```python
from harness.tools import dispatch

result = dispatch("bash", {"cmd": "echo hello"}, cwd="/path/to/workdir")
# -> "hello\n"

result = dispatch("read_file", {"path": "fizzbuzz.py", "start": 1, "end": 5}, cwd="/path/to/workdir")
# -> "1\tdef fizzbuzz(n):\n2\t    ..."
```

The `cwd` parameter sets the working directory for the tool call. It is passed by `run_turn()` in `harness.py` for every tool invocation.
