# Three-Role Architecture

The harness separates coding work into three roles that each run in an isolated context with a minimal, purpose-specific tool set. No role plans, implements, and evaluates its own work. This is the central design insight.

---

## Why three roles?

Single-agent coding systems fail at long tasks for two related reasons:

1. **Context drift** — as the conversation grows, the model loses track of the original plan, gets confused by superseded attempts, and starts contradicting itself.
2. **No external judge** — the same agent that wrote the code evaluates whether it worked. This is systematically biased toward optimism; the agent rationalizes failures rather than objectively scoring them.

Three roles fix both problems. The Generator gets a clean context every sprint. The Evaluator is a fresh agent that has never seen the Generator's reasoning — it only sees the spec, the Generator's summary, and the test output.

The pattern comes from Anthropic's internal three-agent harness for full-stack app generation, which used an initializer/generator/evaluator split. This implementation generalizes it for any coding task.

---

## The Planner

**Runs:** Once per task, at session start.

**Input:** The user's task string (from the session's `session_start` event).

**Output:** A `SpecArtifact` JSON object, parsed and saved to `spec.md`.

**Tools:** `bash`, `read_file`, `search` (read-only tools — no writing).

**Responsibility:** Decompose the task into 2–6 discrete, independently testable features. Each feature gets a short slug ID, a description, and concrete acceptance criteria. The Planner should probe the working directory first — read existing files, check what's already there — before deciding what needs to be built.

**What it does NOT do:** Write any code. Mark any features done. Touch `eval.md` or `memory.md`.

**System prompt constraint:** The Planner is instructed to respond with a JSON object only — no prose. The harness parses this directly into a `SpecArtifact`.

**Why no `write_file`?** The Planner's job is analysis and decomposition. Giving it `write_file` would create a temptation to start implementing features instead of speccing them out, which defeats the role separation.

---

## The Generator

**Runs:** Once per sprint (potentially multiple sprints for the same feature if eval fails).

**Input (seeded from session artifacts):**
- `spec.md` — the current feature list with `[ ]`/`[x]` status
- `eval.md` — the last Evaluator's feedback (empty on sprint 1)
- `memory.md` — distilled lessons from all prior sprints

**Output:** Plain text sprint summary (the "completion signal").

**Tools:** `bash`, `read_file`, `write_file`, `search` (all four tools).

**Responsibility:** Read the spec, identify the *first* pending `[ ]` feature, implement it, run tests, iterate until passing, then return a plain-text summary of what was done.

**Completion contract:** When the Generator returns a response with zero `tool_use` blocks, the harness treats the response as the sprint summary and terminates the sprint. There is no explicit `done` tool — a tool-free response *is* the completion signal. This saves a turn and avoids burdening the model with a meta-decision.

**Context isolation:** The Generator's message history is not carried forward to the next sprint. Sprint 3 starts with a fresh message list seeded from the current `spec.md`, `eval.md`, and `memory.md`. The Generator in sprint 3 does not "remember" sprint 1's conversation — it only knows what the artifacts say.

**Why only one feature per sprint?** Attempting multiple features at once increases the chance of partial failure, complicates the Evaluator's job (which feature failed?), and makes `memory.md` entries less precise. One feature per sprint keeps each sprint atomic and independently scorable.

---

## The Evaluator

**Runs:** Once per Generator sprint.

**Input (seeded from session artifacts + Generator summary):**
- `spec.md` — to know which feature was targeted and its acceptance criteria
- The Generator's sprint summary — to understand what was attempted
- The sprint number
- `memory.md` — prior observations

**Output:** An `EvalArtifact` JSON object, parsed and saved to `eval.md`. Also produces `memory_entries` (1–3 bullets) appended to `memory.md`.

**Tools:** `bash`, `read_file`, `search` (read-only — no writing).

**Responsibility:**
1. Run the test command from the spec (if any)
2. Inspect the files the Generator created or modified
3. Check each acceptance criterion for the targeted feature
4. Score the sprint 0.0–1.0 and issue a pass/fail verdict
5. Write concrete next actions for the Generator if verdict is fail
6. Distill 1–3 factual memory bullets about what was observed

**Pass threshold:** Default `0.7`. If `score < 0.7`, the feature stays `[ ]` and the Generator runs again in the next sprint, seeded with the new `eval.md`.

**Memory entries are facts, not instructions:** The Evaluator writes things like "pytest fails on test_concurrent due to missing await on upload handler." Not "the Generator should use async." The Generator reads facts; it decides what to do about them.

**Why no `write_file`?** The Evaluator is a judge, not a developer. Giving it write access would create a temptation to fix problems itself, which again defeats role separation and removes the clean evaluation signal.

---

## The sprint loop

```python
# Pseudocode of run_generator_evaluator_loop()

while pending features exist and sprint_num <= max_sprints:
    # Generator sprint
    gen_summary = run_turn(session, GENERATOR)
    log sprint_complete event

    # Evaluator sprint
    eval_text = run_turn(session, EVALUATOR, extra=gen_summary)
    eval = parse EvalArtifact from eval_text
    save eval.md, log eval_result event
    append eval.memory_entries to memory.md

    # Decide
    if eval.score >= EVALUATOR.pass_threshold:
        mark feature [x] in spec.md
        save spec.md
    # else: next sprint will re-read updated eval.md and retry
```

The harness does not need to know anything about the feature domain. It only needs to know whether the score crossed the threshold.

---

## Role configs (`roles.py`)

Each role is a `RoleConfig` dataclass:

```python
@dataclass
class RoleConfig:
    name: str
    system_prompt: str
    tool_names: List[str]
    pass_threshold: float = 0.7
    max_turns: int = 30
```

| Role | `tool_names` | `max_turns` | `pass_threshold` |
|------|-------------|-------------|-----------------|
| PLANNER | bash, read_file, search | 10 | — |
| GENERATOR | bash, read_file, write_file, search | 30 | — |
| EVALUATOR | bash, read_file, search | 10 | 0.7 |

The `tool_schemas` property filters `TOOL_SCHEMAS` from `tools.py` to only the tools in `tool_names`, so Claude never sees a tool it isn't allowed to use.
