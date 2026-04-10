# CLI Reference

```
python -m harness <command> [options]
```

---

## Commands

### `run` — start a new session

```
python -m harness run "<task>" [--dir PATH] [--max-sprints N] [--quiet]
```

Starts a new session, runs the Planner to create a spec, then runs the Generator/Evaluator loop until all features are complete or `max-sprints` is reached.

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `task` | string (required) | — | Task description. Quote it. |
| `--dir` | path | cwd | Working directory for tool execution. The Generator and Evaluator read and write files here. |
| `--max-sprints` | integer | 10 | Maximum Generator/Evaluator cycles before stopping. |
| `--quiet` | flag | off | Suppress per-turn tool call and role output. Still prints phase headers and final result. |

**Output format (verbose, default):**

```
[harness] Starting new session
[harness] Task: <task>
[harness] Working directory: <dir>
[harness] Session ID: <id>
[harness] Session directory: ~/.harness/sessions/<id>

[harness] Phase 1: Planning...
  [tool] bash({"cmd": "..."})
  [planner] ...

[harness] Spec created -- N features:
  [ ] feature-id: description
  ...

[harness] Phase 2: Generator -> Evaluator loop...

[harness] Sprint N: implementing '<feature-id>'
  [tool] write_file({"path": "..."})
  [tool] bash({"cmd": "..."})
  [generator] Sprint N done (K tool calls)
  [evaluator] Sprint N: pass (score=X%)
  [harness] Feature '<feature-id>' marked done

[harness] Task complete -- all features implemented.
```

**Exit codes:**

| Code | Meaning |
|------|---------|
| 0 | All features completed successfully |
| 1 | Session ended with pending features, or an error occurred |

---

### `resume` — resume an existing session

```
python -m harness resume <session-id> [--dir PATH] [--max-sprints N] [--quiet]
```

Resumes a session by ID. Reads the current state of `spec.md` to determine which features are still pending, then continues the Generator/Evaluator loop.

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `session-id` | string (required) | — | 8-character session ID from a prior run |
| `--dir` | path | cwd | Working directory. Should match the original run's working directory. |
| `--max-sprints` | integer | 10 | Additional sprints to run before stopping. |
| `--quiet` | flag | off | Suppress verbose output. |

If the session has no `spec.md` (interrupted before planning completed), the Planner is re-run.

**Find your session ID:**

```bash
python -m harness list
```

---

### `inspect` — show session details

```
python -m harness inspect <session-id>
```

Prints:
- Session summary (ID, task, event count, sprint count, artifact presence, directory)
- Full contents of `spec.md`
- Full contents of `memory.md` (if any)
- Full event log with timestamps, event types, and data previews

No options.

---

### `list` — list all sessions

```
python -m harness list
```

Prints a table of all sessions, newest first:

```
ID           Task
------------------------------------------------------------
a1b2c3d4     write a fizzbuzz function and test it
e5f6g7h8     refactor auth module to use JWT
```

No options.

---

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `ANTHROPIC_API_KEY` | (required) | Your Anthropic API key |
| `HARNESS_MODEL` | `claude-sonnet-4-6` | Claude model ID to use for all roles |

To use a different model:

```bash
HARNESS_MODEL=claude-opus-4-6 python -m harness run "..."
```

---

## Session storage

Sessions are stored at `~/.harness/sessions/` by default. This is not configurable from the CLI, but the `Session` class accepts an optional `sessions_root` parameter for programmatic use.

To back up all sessions:

```bash
cp -r ~/.harness/sessions/ ~/harness-sessions-backup/
```

To delete a session:

```bash
rm -rf ~/.harness/sessions/<session-id>
```
