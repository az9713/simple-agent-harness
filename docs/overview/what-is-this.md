# What Is This?

A coding agent harness is the scaffolding around an LLM that decides *what* the model sees, *what tools* it can call, *when* to reset its context, and *how* to know whether it succeeded.

This harness separates those responsibilities into three specialized roles — Planner, Generator, and Evaluator — that hand structured artifacts to each other across context resets. No single agent has to plan, implement, and judge its own work. Each role does one thing with a minimal tool set, and the harness loops until the spec is complete.

---

## Why it exists

Every major coding agent harness as of 2026 has at least one of these failure modes:

| Harness | Failure mode |
|---------|-------------|
| mini-coding-agent | 6-step cap, single agent, context compaction loses precision, no evaluation loop |
| pi | Single agent, no automated eval feedback, context control is manual developer burden |
| Claude Code | Closed source, opaque compaction, monolithic single-agent, not extensible for research |
| Anthropic 3-agent harness | No open implementation, built for full-stack app generation only, not general-purpose |
| Anthropic Managed Agents | Cloud-only, no self-hosted option |

This implementation unifies the three architectural advances that no single prior harness had combined:

1. **Role separation** — from Anthropic's three-agent research
2. **Stateless harness + external session state** — from Managed Agents
3. **Minimal tool set** — from Vercel's d0 agent case study

The result is open-source, self-hostable, general-purpose, and has no step cap.

---

## Mental model

Think of the harness as a factory floor with three workstations:

```
User task
    |
    v
[PLANNER] -- reads task, writes spec.md with [ ] features --> spec.md
                                                                  |
                                    .--------------------------.  |
                                    |                          |  |
                                    v                          |  v
                               [GENERATOR] -- reads spec,  -----> implements one feature
                                    |         reads memory  |
                                    |         reads eval    |
                                    v                       |
                               [EVALUATOR] -- runs tests, scores sprint
                                    |         writes eval.md
                                    |         appends memory.md bullets
                                    |
                              score >= 0.7?
                              /         \
                           yes            no
                            |              |
                    mark feature [x]   send back to Generator
                    next feature          (next sprint)
                            |
                    all [ ] gone?
                            |
                          done
```

The key insight: each workstation starts fresh. The Generator in sprint 3 has no memory of sprint 1's conversation history. What it *does* have is:
- `spec.md` — a precise artifact of what needs doing
- `eval.md` — structured feedback from the last evaluator
- `memory.md` — 1-3 distilled bullets per sprint, capped at 60 lines

This is not compaction (lossy summarization of old turns). It is a clean handoff with structured artifacts. The new agent gets exactly what it needs, nothing it doesn't.

---

## Architecture overview

```
+----------------------------------------------------------+
|                    SESSION (on disk)                      |
|  events.db (SQLite)  |  spec.md  |  eval.md  |  memory.md |
+----------+-----------+-----------+-----------+------------+
           |                                   |
    reads/writes                        reads/writes
           |                                   |
+----------v-----------------------------------v-----------+
|                HARNESS (stateless Python)                 |
|   run_turn(session, role) -> (text, tool_call_count)      |
|                                                           |
|  seed context from artifacts                              |
|  -> call Claude API                                       |
|  -> dispatch tool calls                                   |
|  -> loop until no tool_use blocks                         |
|  -> log all events                                        |
+---------------------+------------------------------------+
                       |
         +-------------+--------------+
         |             |              |
    [PLANNER]    [GENERATOR]    [EVALUATOR]
    reads bash   reads all 4    reads bash
    read_file    tools          read_file
    search                      search
```

The harness loop in `harness.py` is a pure function of session state. It has no internal state — everything it needs comes from the session, and everything it produces goes back into the session.

---

## How does it all fit together?

A complete task run looks like this:

1. `python -m harness run "write a fizzbuzz function and test it"` creates a new session
2. The **Planner** reads the task, probes the workspace with bash/read_file/search, and returns a JSON spec. The harness parses it into a `SpecArtifact` and saves `spec.md`.
3. The **Generator** reads `spec.md`, picks the first `[ ]` feature, implements it with all four tools, and ends its turn by returning plain text with no tool calls.
4. The **Evaluator** reads `spec.md` + the Generator's summary, runs the test command, inspects outputs, and returns a JSON eval. The harness parses it into an `EvalArtifact`, saves `eval.md`, and appends any `memory_entries` to `memory.md`.
5. If `score >= 0.7`, the feature is marked `[x]` in `spec.md`. Otherwise the Generator runs again in the next sprint.
6. When all features are `[x]`, the session is complete.

Every event — sprint start, tool call, tool result, eval result, feature completion — is logged to `events.db`. Sessions can be resumed after interruption with `python -m harness resume <session-id>`.
