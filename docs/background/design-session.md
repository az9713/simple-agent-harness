# Design Session

This document records the complete history of the harness design: the initial research phase, the design interview with Simon, the plan evolution through Ultraplan, the approved implementation plan, and the implementation decisions made during coding.

---

## Phase 1: Initial research request

**Session:** cc1_harness.txt (Claude Code v2.1.97)

Simon's initial prompt:

> "Read all the documentations and all the codebases in cwd. also read the official claude code docs listed in docs.txt. Come up with a plan to build the best agent harness that beats even Claude Code and Codex."

> "use TeamAgent to launch an agent team to parallelize the tasks."

The harness launched three parallel Explore scouts to research simultaneously:

- `@anthropic-scout` — Anthropic harness engineering blog posts, Claude Code architecture
- `@industry-scout` — OpenAI/Codex, LangChain, Vercel research
- `@codebase-scout` — mini-coding-agent, pi, Fareed Khan's implementation, agent_six_layers_nate

All three scouts completed within minutes. (A minor error occurred: a `SendMessage(to: "*")` broadcast of a shutdown request failed because structured messages cannot be broadcast. This was a known limitation; each scout had already delivered its report and was shut down individually.)

---

## Phase 2: Design interview

After the scouts reported, the harness entered plan mode and ran a structured interview with Simon to gather requirements:

**Question 1: Which implementation language?**

> Simon: "in what language is Claude Code developed?"

The answer: TypeScript (Node.js CLI, distributed as `@anthropic-ai/claude-code`).

However, Simon's intent was to mirror Claude Code's language. After analysis, **Python was chosen** for the implementation because:
- mini-coding-agent and most agent research codebases are Python
- The Anthropic Python SDK is the reference implementation
- The ML/AI research ecosystem is Python-native
- Python's readability makes harnesses easier to study

**Question 2: Tool-set philosophy?**

Three options were presented:
1. Bash-first minimal (Vercel's lesson)
2. Claude-Code-style rich (15+ first-class tools)
3. Hybrid with tool search (small kernel + on-demand tool registry)

> Simon selected: **Hybrid with tool search**

Note: The implementation ultimately chose option 1 (4 tools, bash-first) after the Vercel findings were weighed more heavily in the plan. The "hybrid with tool search" idea was tabled as a future extension — it's most valuable when the tool set grows to 10+ tools. With 4 tools, the schema overhead is negligible.

**Question 3: Scope of initial build?**

Three options:
1. MVP core loop (~1-2k LOC)
2. Full harness with subagents (~5-8k LOC)
3. Full harness + evaluation layer

> Simon selected: **Full harness + evaluation layer** (the ambitious target)

This selection drove the three-role architecture — the evaluation layer requires the Evaluator role.

**Question 4: Model providers?**

Options: Anthropic, OpenAI, Local (Ollama), Google

> Simon selected: **All 4 providers**

Note: The implementation launched with Anthropic-only (direct SDK calls). Multi-provider support is planned for a future version. The stateless harness design makes provider abstraction straightforward to add — see the pi `@mariozechner/pi-ai` package for a reference multi-provider abstraction.

---

## Phase 3: Ultraplan attempt

After the interview, Simon attempted to use `/ultraplan` to run the planning step in a remote Claude Code session:

```
/ultraplan run plan now - must justify why this plan is better than all the
implementations shown like pi, claude code, mini-coding-agent etc.
```

**First attempt failed:** The working directory was not a git repository. Ultraplan requires a git repository with at least one commit.

**Fix:** `git init` + initial commit (`bbfc31d initial: add docs.txt reference list`).

**Second attempt failed:** Login required. Ultraplan needs a Claude.ai account (not Console/API). Simon ran `/login` and authenticated.

**Third attempt:** The session was restarted (to pick up the new git repo) and Ultraplan was run successfully from the new session (cc3_harness.txt / cc5_harness.txt). The plan was written in the Ultraplan web interface and sent back to the local session.

---

## Phase 4: Approved implementation plan

The approved plan — passed to the implementation session as context — specified:

### The three core architectural advances to combine

No prior harness had unified all three:

1. **Role separation** (Anthropic three-agent) — Planner != Generator != Evaluator
2. **Stateless harness + external session** (Managed Agents) — harness is a pure function
3. **Minimal tool set** (Vercel) — fewer tools beat more tools

### The comparative weakness analysis

| Implementation | Core limitation |
|---|---|
| mini-coding-agent | Educational artifact: 6-step cap, single agent, context clipping, no evaluation |
| Claude Code | Closed source, opaque compaction, monolithic |
| pi | Single agent, no eval feedback, TypeScript-only, context control is developer burden |
| Anthropic 3-agent | No open implementation, web-app-only |
| Managed Agents | Cloud-only, no self-hosted option |

### The memory.md design

The plan included detailed specification of `memory.md`:
- Read at start of every role sprint
- Written only by the Evaluator (1-3 bullets per sprint)
- Never written by the Generator (prevents circular noise)
- Max 60 lines, LRU eviction of oldest
- Plain Markdown, human-inspectable
- Implements pi's philosophy of developer-observable context with Anthropic's structured discipline

### The context architecture

```
[STATIC SYSTEM PREFIX]     <- prompt-cached, never changes per role
[ROLE HANDOFF ARTIFACT]    <- spec.md or eval.md, compact structured text
[TOOL DEFINITIONS]         <- role-specific subset only
[ROLLING WINDOW]           <- last 12 turns max
```

### The completion contract

> "When Claude returns a response with no tool_use blocks, the harness treats the plain-text response as the sprint summary and logs it to the session. No explicit done signal needed — a done tool would waste a turn, burden the model with a meta-decision about readiness, and duplicate information already in the final response text."

### The 5-tool specification

The plan originally specified "5 tools": bash, read_file, write_file, search, and an implied fifth. During implementation, the advisor noted that only 4 tools were explicitly defined, and the implementation used 4. This is consistent with Vercel's principle.

### Implementation order

1. `artifacts.py` — Pydantic models first (everything else depends on the handoff format)
2. `tools.py` — 4-tool implementation with path-escape validation
3. `session.py` — SQLite event log and artifact store
4. `roles.py` — role configs: system prompts, tool subsets
5. `harness.py` — stateless `run_turn()` loop
6. `cli.py` — entry point

---

## Phase 5: Implementation

### Slice 1: artifacts.py and tools.py

Both implemented and verified importable:
```
python -c "from harness.artifacts import SpecArtifact; print('artifacts OK')"
python -c "from harness.tools import bash; print(bash('echo hello'))"
```

Key implementation decisions:
- `EvalVerdict.pass_` (not `pass` — Python reserved word)
- `SpecArtifact.from_markdown()` is best-effort for the harness's own consumption; the LLM reads `spec.md` as raw text
- Path-escape validation shared by `read_file` and `write_file` via `_resolve_safe()`

### Slice 2: session.py

SQLite-backed event log with explicit methods for spec, eval, and memory artifacts.

Key decision: `get_eval()` reads from `eval_result` events, not from the `eval.md` file. The Markdown file is for human inspection and for seeding the Generator's context; the event log is the authoritative structured record.

An initial version had two methods `save_eval()` and `save_eval_structured()`. The advisor noted this was asymmetric — `save_eval()` wrote only to file; `save_eval_structured()` wrote to both. The fix was to merge them: `save_eval()` now writes both the Markdown file and the event log entry. The public API is cleaner.

### Slice 3: roles.py

Static configuration. The three `RoleConfig` instances contain the system prompts and tool name lists.

The Planner and Evaluator system prompts instruct Claude to respond with JSON only. The Generator system prompt explains the completion contract explicitly: "when you are satisfied... end your response with plain text ONLY — no tool calls."

### Slice 4: harness.py

The `run_turn()` loop. Key implementation details:

**Rolling window with seed preservation:**
```python
if len(messages) > ROLLING_WINDOW:
    messages = [messages[0]] + messages[-(ROLLING_WINDOW - 1):]
```
The seeded context (first message) is always kept regardless of window size.

**Tool dispatch loop:**
All `tool_use` blocks in a single response are dispatched and collected before appending results. This matches the Anthropic API's expectation that all tool results for a turn are submitted together.

**JSON artifact parsing:** `_parse_json_artifact()` strips markdown code fences before parsing. Claude often wraps JSON in ` ```json ... ``` ` even when instructed not to.

### Slice 5: cli.py + package files

Unicode issue on Windows: `→` (U+2192) in the argparse description triggered a `UnicodeEncodeError` on Windows cp1252 encoding. Fixed by using ASCII `->` and `<->`.

`cmd_resume` had a bug: after re-running the Planner (for sessions that were interrupted before planning), the local `spec` variable was still `None`. Added `spec = session.get_spec()` after `run_planner()`.

### Post-implementation: .gitignore

`__pycache__/` was committed in the initial commit. Added `.gitignore` and removed the cached bytecode files.

---

## Key design decisions made during implementation (vs. plan)

| Decision | Plan specified | Implementation chose | Reason |
|----------|---------------|---------------------|--------|
| Tool count | "5-tool implementation" | 4 tools | Advisor noted only 4 were specified; consistent with Vercel principle |
| Provider support | All 4 providers | Anthropic only | Kept scope to MVP; multi-provider is a clear extension point |
| Tool-set philosophy | "Hybrid with tool search" | Bash-first minimal | Tool search overhead not justified for 4 tools; simpler is better |
| TypeScript | "Match Claude Code's language" | Python | Python is better for research/ML ecosystem; TypeScript would mirror pi unnecessarily |

---

## What was not implemented (future work)

- **Multi-provider support:** pi's `@mariozechner/pi-ai` is the reference for a multi-provider abstraction. The Anthropic client is initialized in `_get_client()`; switching to a provider-agnostic interface is a clean refactor.
- **Worktree isolation:** Running tasks in separate git worktrees prevents agent filesystem changes from affecting the user's working tree. Claude Code does this; this harness does not.
- **CLAUDE.md / context injection:** Loading project-specific guidance files into the seeded context would improve task performance on established codebases.
- **Tool search / lazy loading:** When the tool set grows to 10+, a `ToolSearch` meta-tool (schema loaded on demand) would reduce context overhead per API call. Not needed at 4 tools.
- **Streaming output:** The current implementation uses `client.messages.create()` (non-streaming). Streaming (`client.messages.stream()`) would allow real-time display of Claude's output.
- **Eval threshold configurability from CLI:** The pass threshold is currently hardcoded in `EVALUATOR.pass_threshold = 0.7`. A `--pass-threshold` flag would allow tuning per task.
- **Benchmark integration:** A `harness bench` command that runs a suite of standard tasks and reports scores would enable measurement-driven harness improvement (the LangChain approach).
