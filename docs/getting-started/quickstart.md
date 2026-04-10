# Quickstart

Get the harness running and complete a real task in under 10 minutes.

## 1. Install dependencies

```bash
pip install anthropic pydantic
```

## 2. Set your API key

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

## 3. Create a working directory for the task

```bash
mkdir my-task && cd my-task
```

The harness operates on files in the current directory (or the directory you pass with `--dir`). Start in an empty directory for a clean first run.

## 4. Run the harness

```bash
python -m harness run "write a fizzbuzz function in fizzbuzz.py and a pytest test suite in test_fizzbuzz.py"
```

You will see output like:

```
[harness] Starting new session
[harness] Task: write a fizzbuzz function in fizzbuzz.py and a pytest test suite in test_fizzbuzz.py
[harness] Working directory: /path/to/my-task
[harness] Session ID: a1b2c3d4
[harness] Session directory: /Users/you/.harness/sessions/a1b2c3d4

[harness] Phase 1: Planning...
  [planner] Analyzing task...

[harness] Spec created -- 2 features:
  [ ] fizzbuzz-fn: Implement fizzbuzz function that prints 1 to n
  [ ] test-suite: Write pytest tests covering fizzbuzz output

[harness] Phase 2: Generator -> Evaluator loop...

[harness] Sprint 1: implementing 'fizzbuzz-fn'
  [tool] write_file({"path": "fizzbuzz.py", "content": "..."})
  [tool] bash({"cmd": "python fizzbuzz.py"})
  [generator] Sprint 1 done (2 tool calls)
  [evaluator] Sprint 1: pass (score=90%)
  [harness] Feature 'fizzbuzz-fn' marked done

[harness] Sprint 2: implementing 'test-suite'
  [tool] write_file({"path": "test_fizzbuzz.py", "content": "..."})
  [tool] bash({"cmd": "python -m pytest -q"})
  [generator] Sprint 2 done (2 tool calls)
  [evaluator] Sprint 2: pass (score=100%)
  [harness] Feature 'test-suite' marked done

[harness] All features complete after 2 sprints.
[harness] Task complete -- all features implemented.
```

## 5. Verify the output

```bash
ls
# fizzbuzz.py  test_fizzbuzz.py

python -m pytest -q
# ..
# 2 passed in 0.1s
```

## 6. Inspect the session log

```bash
python -m harness inspect a1b2c3d4
```

This shows the session summary, the final `spec.md`, `memory.md`, and the full event log with timestamps.

## Next steps

- Run on a real project: `python -m harness run "..." --dir /path/to/project`
- Resume an interrupted session: `python -m harness resume <session-id>`
- List all past sessions: `python -m harness list`
- Understand how the roles work: [Three-Role Architecture](../concepts/three-role-architecture.md)
- See all CLI options: [CLI Reference](../reference/cli.md)
