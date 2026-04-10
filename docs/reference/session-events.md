# Session Events Reference

Every harness action is appended to `events.db` as a row in the `events` table. Events are never modified or deleted.

## Table schema

```sql
CREATE TABLE events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT    NOT NULL,   -- ISO 8601 UTC timestamp
    event_type TEXT    NOT NULL,
    data       TEXT    NOT NULL    -- JSON object
);
```

## Event types

### `session_start`

Logged when a new session is created.

```json
{
  "task": "write a fizzbuzz function and test it"
}
```

### `sprint_start`

Logged at the beginning of any role sprint (Planner, Generator, or Evaluator).

```json
{
  "role": "generator",
  "sprint": 2
}
```

### `llm_response`

Logged after each call to the Claude API. One per Claude API request within a sprint.

```json
{
  "role": "generator",
  "turn": 3,
  "stop_reason": "tool_use",
  "input_tokens": 2847,
  "output_tokens": 312
}
```

`stop_reason` values from the Anthropic API: `"tool_use"` (Claude called a tool), `"end_turn"` (sprint complete), `"max_tokens"` (hit token limit).

### `tool_call`

Logged before executing a tool.

```json
{
  "role": "generator",
  "tool": "bash",
  "input_preview": "{\"cmd\": \"python -m pytest -q\"}"
}
```

`input_preview` is capped at 200 chars.

### `tool_result`

Logged after a tool returns.

```json
{
  "tool": "bash",
  "output_preview": "..2\n2 passed in 0.12s\n"
}
```

`output_preview` is capped at 200 chars. The full output is not stored in the event log; it exists only in the Claude message list for that sprint.

### `sprint_complete`

Logged after a Generator sprint finishes (no tool calls in final response).

```json
{
  "sprint": 1,
  "feature_id": "fizzbuzz-fn",
  "tool_calls": 3,
  "summary_preview": "I implemented the fizzbuzz function in fizzbuzz.py. The function..."
}
```

`summary_preview` is capped at 300 chars.

### `planner_complete`

Logged after the Planner sprint finishes.

```json
{
  "output_preview": "{\"task\": \"...\", \"features\": [...]}"
}
```

### `artifact_saved`

Logged when an artifact file is written to disk.

```json
{"artifact": "spec.md"}
```

or

```json
{"artifact": "eval.md", "sprint": 2}
```

### `eval_result`

Logged after each Evaluator sprint. Contains the full structured eval data.

```json
{
  "sprint": 1,
  "verdict": "pass",
  "score": 0.9,
  "passed_checks": ["fizzbuzz(15) returns correct sequence"],
  "failed_checks": [],
  "observations": "Implementation is correct.",
  "next_actions": [],
  "memory_entries": ["fizzbuzz function returns correct values for all test cases"]
}
```

This is the authoritative eval record. `session.get_eval()` reads the last `eval_result` event, not the `eval.md` file.

### `feature_done`

Logged when a feature is marked `[x]` in the spec after a passing eval.

```json
{
  "feature_id": "fizzbuzz-fn",
  "sprint": 1
}
```

### `sprint_turn_limit`

Logged if a sprint exhausts its `max_turns` without a clean completion signal.

```json
{
  "role": "generator",
  "max_turns": 30
}
```

This is a warning event, not an error. The harness continues; the sprint summary is whatever the last text response was.

---

## Querying the event log

```bash
# All events for a session
sqlite3 ~/.harness/sessions/<id>/events.db \
  "SELECT id, ts, event_type, data FROM events ORDER BY id"

# Token usage summary
sqlite3 ~/.harness/sessions/<id>/events.db \
  "SELECT SUM(json_extract(data,'$.input_tokens')), \
          SUM(json_extract(data,'$.output_tokens')) \
   FROM events WHERE event_type='llm_response'"

# All tool calls
sqlite3 ~/.harness/sessions/<id>/events.db \
  "SELECT ts, json_extract(data,'$.tool'), json_extract(data,'$.input_preview') \
   FROM events WHERE event_type='tool_call'"

# Eval scores across sprints
sqlite3 ~/.harness/sessions/<id>/events.db \
  "SELECT json_extract(data,'$.sprint'), json_extract(data,'$.score'), \
          json_extract(data,'$.verdict') \
   FROM events WHERE event_type='eval_result'"
```

---

## Using Session programmatically

```python
from harness.session import Session

session = Session.resume("a1b2c3d4")

# Read all events
events = session.get_events()

# Filter by type
eval_events = session.get_events("eval_result")

# Get current spec
spec = session.get_spec()

# Get last eval
eval_ = session.get_eval()

# Get memory
memory = session.get_memory()

session.close()
```
