# System Design

## High-level architecture

```
User
  |
  | python -m harness run "<task>"
  v
+------------------+
|    cli.py        |  Entry point: parses args, creates Session,
|                  |  calls run_planner() + run_generator_evaluator_loop()
+--------+---------+
         |
         | calls
         v
+------------------+      reads/writes      +------------------------+
|   harness.py     |<--------------------->|   Session (~/.harness) |
|                  |                        |                        |
|  run_turn()      |                        |  events.db (SQLite)    |
|                  |  reads PLANNER,        |  spec.md               |
|  build_sprint_   |  GENERATOR, EVALUATOR  |  eval.md               |
|  context()       |  configs from          |  memory.md             |
|                  |  roles.py              |                        |
|  _parse_json_    +----+-------------------+------------------------+
|  artifact()      |    |
+------------------+    | dispatches
                        | tool calls
         +--------------+--------------+
         |              |              |
         v              v              v
    +--------+    +----------+   +--------+
    | bash() |    |read_file |   |search()|
    |        |    |()        |   |        |
    +--------+    +----------+   +--------+
                        +
                  +----------+
                  |write_file|
                  |()        |
                  +----------+
                  (Generator only)

         All tools in tools.py, dispatched via dispatch()
```

## Component responsibilities

### `cli.py`

- Parses CLI arguments (`argparse`)
- Creates or resumes a `Session`
- Calls `run_planner()` for new sessions
- Calls `run_generator_evaluator_loop()` for the sprint cycle
- Prints human-readable progress output
- Sets exit code based on completion status

No business logic lives in `cli.py`. It is a thin wrapper over `harness.py` and `session.py`.

### `harness.py`

The core of the system. Three public functions:

**`build_sprint_context(session, role_name, extra)`**
Assembles the seeded user message for a sprint by reading the relevant artifacts from the session. Different content for each role:
- Planner: task string only
- Generator: spec.md + eval.md + memory.md
- Evaluator: spec.md + sprint number + Generator summary + memory.md

**`run_turn(session, role, work_dir, extra, verbose)`**
The stateless sprint loop:
1. Calls `build_sprint_context()` to create the initial message
2. Calls `client.messages.create()` with the role's system prompt and tool schemas
3. If response contains `tool_use` blocks: dispatches each, appends results, loops
4. If response has no `tool_use` blocks: sprint is complete, returns `(final_text, tool_call_count)`
5. Logs every LLM call, tool call, and tool result to the session

**`run_planner(session, work_dir, verbose)`**
Calls `run_turn(session, PLANNER)`, parses the JSON response into a `SpecArtifact`, saves it with `session.save_spec()`.

**`run_generator_evaluator_loop(session, work_dir, max_sprints, verbose)`**
Main sprint loop:
1. Gets pending features from `session.get_spec()`
2. For each sprint: runs Generator, runs Evaluator, scores result
3. If score >= threshold: marks feature done, saves spec
4. Terminates when all features done or max_sprints reached

### `session.py`

Owns all I/O. The harness never reads or writes files directly — everything goes through `Session` methods.

Key API:
```python
Session.create(task)          # new session
Session.resume(session_id)    # existing session

session.append(event_type, data)         # log an event
session.get_events(event_type=None)      # read events

session.save_spec(spec)        # write spec.md + log artifact_saved
session.get_spec()             # parse spec.md -> SpecArtifact

session.save_eval(eval_)       # write eval.md + log eval_result
session.get_eval()             # read last eval_result event -> EvalArtifact

session.get_memory()           # read memory.md as string
session.append_memory(entries) # append bullets + trim to 60 lines
session.trim_memory(max_lines) # LRU eviction
```

### `roles.py`

Static configuration. No runtime logic.

Three `RoleConfig` instances:
- `PLANNER` — planning system prompt, 3 tools, max 10 turns
- `GENERATOR` — implementation system prompt, 4 tools, max 30 turns
- `EVALUATOR` — evaluation system prompt, 3 tools, max 10 turns, pass threshold 0.7

`RoleConfig.tool_schemas` filters `TOOL_SCHEMAS` to the role's allowed tools. The Claude API only receives schemas for allowed tools.

### `artifacts.py`

Pydantic models + serialization logic. No I/O.

- `SpecArtifact` — `to_markdown()`, `from_markdown()`, `mark_done()`, `pending_features()`
- `EvalArtifact` — `to_markdown()`
- `Feature`, `FeatureStatus`, `EvalVerdict` enums

### `tools.py`

Pure functions + Anthropic JSON schemas.

- `bash()`, `read_file()`, `write_file()`, `search()` — implementations
- `_resolve_safe()` — path-escape validation shared by `read_file` and `write_file`
- `TOOL_SCHEMAS` — dict of Anthropic tool schema dicts, keyed by tool name
- `dispatch(tool_name, tool_input, cwd)` — routes Claude's `tool_use` to the correct function

---

## Data flows

### New session

```
cli.run()
  Session.create(task)
    events.db created
    session_start event logged
  run_planner(session)
    run_turn(session, PLANNER)
      build_sprint_context() -> "## Task\n..."
      Claude API call (system=PLANNER_SYSTEM, tools=[bash,read_file,search])
      tool calls dispatched: bash(), read_file(), search()
      sprint complete (no tool_use)
      events logged: sprint_start, llm_response*, tool_call*, tool_result*, planner_complete
    JSON parsed -> SpecArtifact
    session.save_spec(spec)
      spec.md written
      artifact_saved logged
  run_generator_evaluator_loop(session)
    [for each sprint]:
      run_turn(session, GENERATOR)
        build_sprint_context() -> spec.md + eval.md + memory.md content
        Claude API calls, tool dispatches
        sprint_complete event logged
      run_turn(session, EVALUATOR, extra=gen_summary)
        build_sprint_context() -> spec.md + sprint# + gen_summary + memory.md
        Claude API calls, tool dispatches
        sprint complete
      JSON parsed -> EvalArtifact
      session.save_eval(eval_artifact)
        eval.md written
        eval_result event logged
      session.append_memory(eval_artifact.memory_entries)
        memory.md updated, trimmed to 60 lines
      if score >= 0.7:
        spec.mark_done(feature_id)
        session.save_spec(spec)
        feature_done event logged
```

### Resume

```
cli.resume()
  Session.resume(session_id)
    opens existing events.db
  session.get_spec()
    reads spec.md -> SpecArtifact
    pending_features() determines where to restart
  run_generator_evaluator_loop()
    continues from current spec state
```

---

## Context shape per sprint

Every Claude API call receives:

```
system: <role system prompt>          # static, prompt-cached

messages: [
  {                                   # seeded context (turn 0)
    "role": "user",
    "content": "## Current Spec\n..." # spec.md + eval.md + memory.md
  },
  ... up to 12 turns of tool calls/results (rolling window)
]

tools: [<role-specific subset>]       # planner: 3, generator: 4, evaluator: 3
```

The system prompt never changes within a role. This enables Anthropic prompt caching: the static prefix gets a cache hit on every call within a sprint, substantially reducing token cost.

---

## Error handling

| Error scenario | Behavior |
|---------------|---------|
| ANTHROPIC_API_KEY not set | `EnvironmentError` raised in `_get_client()`, printed by CLI, exit 1 |
| Planner returns unparseable JSON | `ValueError` raised with response preview, printed by CLI, exit 1 |
| Evaluator returns unparseable JSON | Same as Planner |
| Tool call returns error string | Error string fed back to Claude as tool_result; Claude decides what to do |
| Sprint exceeds max_turns | `sprint_turn_limit` event logged; last text response used as summary; session continues |
| Session directory not found on resume | `FileNotFoundError` raised, exit 1 |
| Path escape attempt in read_file/write_file | Error string returned; Claude sees it as tool_result |
| bash command timeout | `[bash] Command timed out after Ns` returned as tool_result |
