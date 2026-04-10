# Key Concepts

Every term used in these docs, defined in one place.

---

**Harness** — the Python scaffolding (`harness.py`) that orchestrates LLM calls, dispatches tool invocations, manages the sprint loop, and logs events. The harness itself is stateless; all state lives in the Session. Contrast with the *agent* (the LLM playing a role) or the *role* (which configures what the agent sees and can do).

**Session** — a persistent directory under `~/.harness/sessions/<id>/` containing an SQLite event log (`events.db`) and the three handoff artifacts (`spec.md`, `eval.md`, `memory.md`). A session corresponds to one user task and may span many sprints. Sessions can be resumed after interruption. See [Session and Artifacts](../concepts/session-and-artifacts.md).

**Role** — a configuration that defines how Claude should behave for one phase of work: system prompt, allowed tool set, and pass threshold. The three roles are `PLANNER`, `GENERATOR`, and `EVALUATOR`, defined in `roles.py`.

**Sprint** — one complete Generator run: the Generator is given a fresh context seeded from the current artifacts, calls tools until satisfied, returns plain text (the sprint summary), and exits. The Evaluator then runs in its own sprint.

**Context reset** — between sprints, the message history is discarded entirely. The new sprint starts with a single seeded user message built from the current artifacts. Contrast with *compaction* (summarizing old turns and keeping them in the message list). See [Context Resets vs Compaction](../concepts/context-resets-vs-compaction.md).

**Compaction** — the alternative to context resets used by pi, mini-coding-agent, and Claude Code. When history grows too long, older turns are summarized by an LLM and replaced with the summary. Compaction is lossy — the summary may omit facts the agent needs later. Resets are lossless at the artifact level because the artifacts (spec, eval, memory) carry exactly what matters forward.

**Handoff artifact** — a structured file written by one role and read by the next. The three handoff artifacts are `spec.md` (Planner -> Generator/Evaluator), `eval.md` (Evaluator -> Generator), and `memory.md` (Evaluator writes, all roles read). Each artifact is plain Markdown stored in the session directory.

**SpecArtifact** — a Pydantic model (`artifacts.py`) representing the Planner's output: the task, a summary, a list of features with acceptance criteria, a test command, and optional notes. Serialized to `spec.md`. Features carry `[ ]` (pending) or `[x]` (done) status.

**EvalArtifact** — a Pydantic model (`artifacts.py`) representing the Evaluator's output for one sprint: verdict (pass/fail), numeric score (0.0–1.0), lists of passed and failed checks, prose observations, next actions for the Generator, and memory entries to append to `memory.md`. Serialized to `eval.md`.

**memory.md** — a bounded plain-text file (max 60 lines, LRU eviction) that the Evaluator writes to after each sprint. Contains 1–3 distilled factual bullets per sprint ("pytest fails on test_upload due to race condition"). Read by every role at sprint start. Gives the Generator cross-sprint institutional memory without the precision loss of compaction. Never written by the Generator — only by the Evaluator.

**Feature** — one discrete, independently testable piece of work in the spec. Has a short slug ID (e.g., `fizzbuzz-fn`), a description, a status (`pending` or `done`), and a list of acceptance criteria. The Generator implements one feature per sprint.

**Pass threshold** — the minimum Evaluator score (default `0.7`) required to mark a feature done. If `score < threshold`, the feature stays `[ ]` and the Generator runs again in the next sprint with updated eval feedback.

**Completion contract** — the convention by which the Generator signals it is done: a response with zero `tool_use` blocks is treated as a sprint completion. The final plain-text response becomes the sprint summary passed to the Evaluator. No explicit `done` tool exists.

**Rolling window** — within a single sprint, the harness keeps at most 12 turns in the message list. When the window is exceeded, the first message (the seeded context) is always preserved; the oldest middle turns are dropped.

**Event log** — the append-only SQLite table in `events.db` that records every harness action: sprint start/end, LLM call metadata (token counts, stop reason), tool calls and results (previewed), eval results, and feature completions. Used for inspection (`harness inspect`) and resumption logic.

**Tool dispatch** — the `dispatch()` function in `tools.py` that maps Claude's `tool_use` block (name + input dict) to the correct Python function. Returns a string result that is fed back as a `tool_result` message.

**Path-escape validation** — a security check in `read_file` and `write_file` that resolves the requested path and verifies it falls within the working directory. Prevents directory traversal attacks.

**Working directory** — the directory in which the Generator and Evaluator run tools. Passed as `--dir` to `harness run`; defaults to `cwd`. All relative paths in tool calls are resolved against it. Path-escape validation enforces that no tool can escape it.

**Session directory** — the per-session folder at `~/.harness/sessions/<id>/`. Contains `events.db`, `spec.md`, `eval.md`, and `memory.md`. Distinct from the *working directory* (the project being coded).
