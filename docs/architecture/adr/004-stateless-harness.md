# ADR-004: Stateless Harness with External Session State

**Status:** Accepted  
**Date:** April 2026

---

## Context

Agent harnesses vary in how they manage state. The common approach (mini-coding-agent, pi) embeds state in the running process: the conversation history is a list in memory, session data is written to disk on checkpoints, and resumption requires reloading the saved state into process memory.

Anthropic's Managed Agents formalized a different pattern: the harness is a stateless function, and all session state lives in external storage that the harness reads from and writes to on each call. The harness can be restarted at any point without losing work.

---

## Decision

The harness (`harness.py`, specifically `run_turn()`) is a pure function of its inputs:

```python
def run_turn(session, role, work_dir, extra=None, verbose=False):
    # Reads from session: get_spec(), get_eval(), get_memory(), get_events()
    # Calls Claude API
    # Writes to session: append(), save_spec(), save_eval(), append_memory()
    # Returns: (final_text, tool_call_count)
```

`run_turn()` has no internal state. It does not hold a reference to prior calls. Every decision it makes is derived from the `session` argument.

Session state lives in `~/.harness/sessions/<id>/`:
- `events.db` (SQLite) — append-only event log
- `spec.md`, `eval.md`, `memory.md` — handoff artifacts

---

## Why stateless

**Resumption is trivial.** If the process is killed mid-sprint, the next `run_turn()` call reads the current artifact state and continues. No in-memory state is lost because there is no in-memory state. `Session.resume()` reads from disk; `run_generator_evaluator_loop()` starts from the last known artifact state.

**Debugging is straightforward.** At any point, the complete harness state is three Markdown files and an SQLite database. You can read them with any text editor or `sqlite3`. There is no hidden in-memory state that differs from what's on disk.

**The harness is inspectable between runs.** `python -m harness inspect <id>` shows exactly what the artifacts contain, what events were logged, and what the current spec status is. This is only possible because the session is the complete record — not a snapshot of in-memory state.

**Horizontal scaling would be trivial (if needed).** Because the harness has no in-memory state, multiple harness processes could run on the same session without coordination, as long as the session storage provides appropriate locking. Not a current use case, but the architecture supports it.

---

## Alternatives considered

**In-memory state with periodic checkpoints (mini-coding-agent style):** The session is held in memory; JSON snapshots are written to disk at each turn. Simple for short sessions but has two problems: state reconstruction from checkpoints requires loading the JSON and rebuilding the in-memory representation, and the checkpoint may be stale if the process dies between checkpoint writes. Not chosen.

**Database-backed session (session in the harness process, DB as mirror):** The harness holds the session in memory and writes to the DB as a mirror. More responsive but adds state synchronization complexity. Not chosen — the SQLite write latency is negligible for the timescales involved (seconds per turn).

**Cloud session storage (Managed Agents pattern):** Externalizing to a cloud API introduces a network dependency. Not appropriate for a self-hostable, offline-capable harness.

---

## SQLite choice

SQLite was chosen for `events.db` over flat JSON files because:
- **Append-only without rewriting:** Each `session.append()` call is a single INSERT, not a read-modify-write of the entire file
- **Query support:** `get_events(event_type)` uses indexed WHERE clauses; token usage queries use `json_extract()`
- **Transactional writes:** SQLite's WAL mode ensures that a partial write (process killed during INSERT) does not corrupt the database
- **Zero infrastructure:** No separate process, no network, no configuration

The three artifact files (spec.md, eval.md, memory.md) are plain text because:
- The roles read them as raw Markdown in their seeded context — no parsing needed for the LLM
- They are human-readable and editable without tooling
- The harness parses them into Pydantic models only for harness-level decision-making (score checking, feature status)

---

## Consequences

**Positive:**
- Reliable resumption after any interruption
- Full session state is inspectable at any time
- No state synchronization bugs between memory and disk
- Simple mental model: "the session is the files"

**Negative:**
- SQLite write on every event adds ~1ms latency per tool call (negligible)
- Reading spec.md on every sprint start adds a file I/O (negligible)
- No in-memory caching of session state (minor redundancy in multiple `get_spec()` calls within one orchestration pass)

**Mitigations:**
- The latency is dominated by Claude API call time (seconds); file I/O is irrelevant
- If caching becomes necessary, it can be added to `Session` as an `@cached_property` on the spec and eval without changing the harness interface
