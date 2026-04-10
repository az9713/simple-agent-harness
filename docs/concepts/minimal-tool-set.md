# Minimal Tool Set

The harness gives each Claude agent exactly four tools. This is a deliberate design choice, not a shortcut.

---

## The four tools

| Tool | Available to | Purpose |
|------|-------------|---------|
| `bash` | Planner, Generator, Evaluator | Run any shell command |
| `read_file` | Planner, Generator, Evaluator | Read lines from a file with line numbers |
| `write_file` | Generator only | Write a file atomically |
| `search` | Planner, Generator, Evaluator | Regex search in files |

The Evaluator and Planner do not have `write_file`. They are read-only roles.

---

## Why four tools and not more?

Vercel's d0 agent case study provided the clearest empirical evidence for minimal tool sets. Their initial design had 16 specialized tools. After stripping to a single `bash` tool:

- Success rate: 80% -> 100%
- Token usage: dropped 40%
- Steps per task: dropped 40%
- Response time: 3.5x faster

The mechanism is not that simpler is always better. It's that **more tools create more decision overhead**. With 16 tools, the model spends tokens deciding which specialized tool to use for each sub-problem. With one tool, it just writes the bash command.

LangChain's analysis of their deep-agent benchmark confirmed the same pattern: focused tool sets outperform comprehensive tool sets on most coding tasks.

This harness has four tools instead of one because `read_file` and `search` provide concrete advantages over their bash equivalents:

- `read_file` returns line-numbered output without spawning a subprocess — useful for cheap file inspection in long sprints
- `search` uses ripgrep when available and falls back gracefully — faster than `grep` for large codebases and more reliable across operating systems

But `bash` is the power tool. It covers everything else: running tests, installing packages, git operations, compiling, running linters, checking environment state. Any task that requires a specialized tool can be accomplished with `bash`.

---

## What bash covers

By design, `bash` handles everything that would otherwise require specialized tools:

| Task | bash equivalent |
|------|----------------|
| List directory | `ls -la` |
| Check if file exists | `test -f path && echo yes` |
| Run tests | `python -m pytest -q` |
| Install dependency | `pip install requests` |
| Git status | `git status --short` |
| Check Python version | `python --version` |
| Run a linter | `ruff check .` |
| Create a directory | `mkdir -p path/to/dir` |
| Move/rename a file | `mv old new` |
| Diff two files | `diff file1 file2` |

There is no `list_dir`, `patch_file`, `move_file`, `install_package`, or `run_tests` tool. Each of those would save a handful of characters but add cognitive overhead for the model about when to use which tool.

---

## Security: path-escape validation

`read_file` and `write_file` include path-escape validation that prevents the agent from escaping the working directory:

```python
def _resolve_safe(path: str, cwd: Path) -> Path:
    resolved = (cwd / path).resolve()
    try:
        resolved.relative_to(cwd.resolve())
    except ValueError:
        raise ValueError(f"Path '{path}' resolves outside working directory")
    return resolved
```

`bash` does not have this restriction — it is a shell and can do anything the user's OS permits. This is intentional: the harness trusts the model to use `bash` responsibly, the same way you trust any shell script you run.

---

## Output caps

All tools cap their output to prevent context flooding:

| Tool | Output cap |
|------|-----------|
| `bash` | 8,000 chars |
| `read_file` | 8,000 chars |
| `search` | 4,000 chars |

When output is truncated, a trailing note indicates how many chars were cut: `...[truncated 1234 chars]`. The model knows the output was capped and can request a smaller range with `read_file(start=N, end=M)` or a narrower search pattern.

---

## Tool schemas

Each tool has an Anthropic-compatible JSON schema in `TOOL_SCHEMAS` (in `tools.py`). The `RoleConfig.tool_schemas` property filters this dict to only the tools in `tool_names`:

```python
@property
def tool_schemas(self) -> List[dict]:
    return [TOOL_SCHEMAS[name] for name in self.tool_names if name in TOOL_SCHEMAS]
```

This means Claude never sees a `write_file` schema when acting as the Evaluator. The Evaluator cannot call `write_file` not because the harness intercepts the call, but because the schema is never provided — Claude doesn't know the tool exists.

---

## Adding tools

To add a new tool:

1. Implement the function in `tools.py` with a `cwd: Optional[str] = None` parameter
2. Add its schema to `TOOL_SCHEMAS`
3. Add a case to the `dispatch()` function
4. Add the tool name to whichever `RoleConfig.tool_names` should have access

The harness imposes no architectural requirement on tool count — the four-tool set is a deliberate choice, not a limitation. Before adding a tool, ask: can `bash` accomplish the same thing? If yes, prefer `bash`.
