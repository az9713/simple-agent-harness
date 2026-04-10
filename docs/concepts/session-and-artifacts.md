# Session and Artifacts

The session is the single source of truth for a harness run. The harness itself is stateless — every decision it makes is derived from session state. This document explains what the session stores, how the artifacts work, and how to work with sessions directly.

---

## Session directory structure

Each session lives at `~/.harness/sessions/<session-id>/`:

```
~/.harness/sessions/
  a1b2c3d4/
    events.db     # SQLite append-only event log
    spec.md       # Planner's structured feature list
    eval.md       # Most recent Evaluator evaluation
    memory.md     # Bounded cross-sprint memory (max 60 lines)
```

The session ID is an 8-character UUID prefix (e.g., `a1b2c3d4`). It is stable across resumptions.

---

## events.db — the append-only event log

Every harness action is logged to a SQLite table with three columns: `ts` (ISO timestamp), `event_type`, and `data` (JSON).

The log is append-only — no events are ever modified or deleted. This makes it safe to resume after an unexpected interruption and useful for post-hoc debugging.

See [Session Events Reference](../reference/session-events.md) for the complete event type list and JSON schemas.

Key events:
- `session_start` — created when `Session.create()` is called; contains the original task string
- `sprint_start` — beginning of any role sprint
- `llm_response` — one entry per Claude API call with token counts and stop reason
- `tool_call` — one entry per tool invocation with tool name and input preview
- `tool_result` — tool output preview (capped at 200 chars for the log)
- `sprint_complete` — Generator sprint finished; contains feature ID and tool call count
- `eval_result` — full structured eval data (verdict, score, checks, memory entries)
- `feature_done` — feature marked `[x]` in spec

---

## spec.md — the Planner's handoff

`spec.md` is written by the Planner and updated by the harness after each successful Evaluator sprint (to mark features `[x]`).

Example:

```markdown
# Spec: write a fizzbuzz function and test it

## Summary
Implement a fizzbuzz function that prints 1 to n with standard substitutions,
then write a pytest test suite.

## Features
- [ ] **fizzbuzz-fn**: Implement fizzbuzz function
  - prints numbers 1 to n
  - replaces multiples of 3 with Fizz
  - replaces multiples of 5 with Buzz
  - replaces multiples of 15 with FizzBuzz
- [x] **test-suite**: Write pytest tests
  - all acceptance criteria covered
  - tests pass with pytest -q

## Test Command
```
python -m pytest -q
```
```

The harness reads `spec.md` by calling `session.get_spec()`, which returns a `SpecArtifact`. The Pydantic model provides `pending_features()`, `done_features()`, and `mark_done(feature_id)` methods.

The Generator reads `spec.md` as raw Markdown in its seeded context. It does not parse the Pydantic model.

---

## eval.md — the Evaluator's handoff

`eval.md` is written after each Evaluator sprint by `session.save_eval()`, which writes both the Markdown file and logs an `eval_result` event.

`session.get_eval()` reads from the `eval_result` event log (not from the file). This ensures the full structured data is always available even if the Markdown rendering is lossy.

Example:

```markdown
# Eval: Sprint 2

**Verdict:** pass  **Score:** 90%

## Passed
- fizzbuzz prints correct values 1-20
- FizzBuzz at n=15 is correct

## Failed
- edge case at n=0 not handled

## Observations
The implementation is correct for the happy path. The n=0 edge case
should raise ValueError or return empty string per typical convention.

## Next Actions
- Add handling for n <= 0: either raise ValueError or return early
```

The Generator reads this as Markdown in its seeded context at the start of the next sprint.

---

## memory.md — bounded cross-sprint memory

`memory.md` is a plain-text file of bullet points, max 60 lines, with LRU eviction.

The Evaluator produces `memory_entries` in its JSON output — 1–3 factual observations about what happened in the sprint. The harness appends these after parsing the eval:

```python
if eval_artifact.memory_entries:
    session.append_memory(eval_artifact.memory_entries)
```

`append_memory()` calls `trim_memory()` after writing, which drops the oldest lines if the file exceeds 60 lines.

Example `memory.md` after 3 sprints:

```markdown
- fizzbuzz function must return str, not print directly, for tests to assert
- pytest requires conftest.py with tmp_path if using temp file fixtures
- the n=0 edge case was not originally specified but Evaluator expects it
```

Every role reads `memory.md` at the start of its sprint (it is included in the seeded context built by `build_sprint_context()`).

**Why the Evaluator writes memory, not the Generator:** The Generator's self-assessments are unreliable — it tends to write "I should try X" rather than "test_Y failed with error Z." The Evaluator has objective evidence (test output, file inspection) and writes factual observations. Grounding memory in eval observations makes it more useful for future sprints.

---

## Session lifecycle

```
Session.create(task)
    -> creates session directory
    -> opens events.db, creates events table
    -> appends session_start event

run_planner(session, work_dir)
    -> run_turn(session, PLANNER)
    -> parse JSON response -> SpecArtifact
    -> session.save_spec(spec)

run_generator_evaluator_loop(session, work_dir)
    -> for each sprint:
        -> run_turn(session, GENERATOR)
        -> session.append(sprint_complete)
        -> run_turn(session, EVALUATOR, extra=gen_summary)
        -> parse JSON -> EvalArtifact
        -> session.save_eval(eval_artifact)
        -> session.append_memory(eval_artifact.memory_entries)
        -> if score >= threshold: spec.mark_done(feature_id), session.save_spec(spec)

session.close()
```

---

## Resuming a session

Sessions are designed to be resumable after any interruption. `Session.resume(session_id)` opens the existing `events.db` and reads all three artifact files from disk.

`run_generator_evaluator_loop` always begins by calling `session.get_spec()` to determine which features are still pending. If the session was interrupted mid-sprint, the sprint is not re-logged — the next sprint simply starts from the last known state of the artifacts.

```bash
python -m harness resume a1b2c3d4
```

---

## Inspecting session state directly

The session directory is plain files. You can read them at any time:

```bash
cat ~/.harness/sessions/a1b2c3d4/spec.md
cat ~/.harness/sessions/a1b2c3d4/eval.md
cat ~/.harness/sessions/a1b2c3d4/memory.md
```

Or use the CLI:

```bash
python -m harness inspect a1b2c3d4
```

This prints the session summary, spec, memory, and the full event log with timestamps.

The SQLite event log can be queried directly:

```bash
sqlite3 ~/.harness/sessions/a1b2c3d4/events.db \
  "SELECT ts, event_type, data FROM events ORDER BY id"
```
