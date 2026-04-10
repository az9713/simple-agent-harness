# ADR-003: Minimal Tool Set (4 Tools)

**Status:** Accepted  
**Date:** April 2026

---

## Context

Coding agent harnesses vary widely in tool count:

| Harness | Tool count | Notes |
|---------|-----------|-------|
| mini-coding-agent | 7 | list_files, read_file, search, run_shell, write_file, patch_file, delegate |
| pi | 9 | bash, read, edit, write, grep, find, ls, + 2 mode-specific |
| Claude Code | 15+ | Read, Edit, Write, Bash, Grep, Glob, WebFetch, Task, TodoWrite, Skill, Agent, ... |
| Vercel d0 (before) | 16 | Specialized data analysis tools |
| Vercel d0 (after) | 3 | bash + 2 minor tools |

Vercel's empirical study showed that stripping from 16 to 3 tools improved every metric: 80% -> 100% success rate, 40% fewer tokens, 40% fewer steps, 3.5x faster.

The question was how to apply this finding to a general-purpose coding harness.

---

## Decision

Four tools, role-gated:

| Tool | Planner | Generator | Evaluator |
|------|---------|-----------|-----------|
| `bash` | Yes | Yes | Yes |
| `read_file` | Yes | Yes | Yes |
| `write_file` | No | Yes | No |
| `search` | Yes | Yes | Yes |

No `list_dir`, `patch_file`, `move_file`, `install_package`, `delegate`, or specialized tools.

---

## Why these four

**`bash`** is the foundational tool. It covers everything: running tests, installing packages, git operations, directory listing, file moves, environment inspection. In a single-tool harness (Vercel's approach), this would be the only tool. We keep it as the power tool.

**`read_file`** exists because reading a file with line numbers is a very common operation in coding tasks, and doing it via `bash cat -n` spawns a subprocess for what is logically a read operation. `read_file` returns line-numbered output directly, is slightly faster, and produces output the model can reference by line number in subsequent calls. Marginal benefit but zero maintenance cost.

**`write_file`** exists because atomically writing a file (write to temp, rename) is safer than `bash` redirection (`echo ... > file`) which can corrupt files on interrupt. It also provides path-escape validation that `bash` cannot.

**`search`** exists because regex search over a codebase is a very common operation and ripgrep provides dramatically better performance than `bash grep` on large repositories. The fallback to Python stdlib makes it reliable across environments.

---

## Alternatives considered

**Single tool (bash only, Vercel approach):** The purest minimal approach. Chosen not to implement because the three additional tools provide genuine value at zero decision overhead cost — they are either faster (`read_file`, `search`) or safer (`write_file`) than their bash equivalents, not more capable.

**`patch_file` (mini-coding-agent approach):** Exact-string replacement. Rejected because it breaks whenever the file has been modified since the last read (the string no longer matches). `write_file` with the full content is more reliable; the model reads the file, modifies the content, writes it back.

**`list_dir`:** Rejected. `bash ls -la` covers this case without requiring a separate schema.

**`delegate` / subagent tool:** Rejected. The Generator/Evaluator loop already provides structured delegation. Adding a `delegate` tool would create a parallel, unstructured delegation path that complicates the session event log and makes the system harder to reason about.

**`move_file`, `delete_file`:** Rejected. `bash mv` and `bash rm` cover these cases. Adding file operation tools creates a proliferating set of single-purpose tools that each add decision overhead.

**Claude Code-style lazy tool loading (ToolSearch meta-tool):** An interesting approach for very large tool sets. Not needed for 4 tools — the schema overhead for 4 tools is negligible. Would be worth considering if the tool set ever grows to 10+.

---

## Role-gating

Tool schemas are filtered per role by `RoleConfig.tool_schemas`. Claude never receives a schema for a tool it is not authorized to use, making it structurally impossible for Claude to call unauthorized tools.

Specifically:
- Planner and Evaluator have no `write_file` schema — they cannot create or modify files
- This enforces the role contract: analysis roles observe and report; only the Generator writes

This is stronger than an approval gate (which the model can argue with) — the tool simply does not exist from the model's perspective.

---

## Consequences

**Positive:**
- Lower token usage per API call (fewer tool schemas in the context)
- Lower decision overhead for the model (4 choices vs. 15+)
- Simpler `dispatch()` function (4 cases)
- `write_file` is safer than bash redirection for file creation

**Negative:**
- Users cannot extend the harness with task-specific tools from the CLI (requires code changes)
- Advanced operations require chaining bash commands rather than dedicated tools

**Mitigations:**
- Adding a tool requires editing `tools.py` (add function + schema + dispatch case) and `roles.py` (add tool name to relevant `RoleConfig.tool_names`) — simple and explicit
- Documentation covers the extension pattern
