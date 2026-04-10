# Artifacts Reference

Two structured artifacts carry information between roles: `SpecArtifact` and `EvalArtifact`. Both are Pydantic models defined in `harness/artifacts.py`.

---

## SpecArtifact

The Planner's output. Saved to `spec.md` and read by the Generator and Evaluator.

### Schema

```python
class SpecArtifact(BaseModel):
    task: str                    # Original user task verbatim
    summary: str                 # 1-3 sentence description of the goal
    features: List[Feature]      # Ordered list of features to implement
    test_command: str = ""       # Shell command to run tests (empty if not applicable)
    notes: str = ""              # Constraints, gotchas, or context
```

### Feature schema

```python
class Feature(BaseModel):
    id: str                              # Short lowercase slug, e.g. "fizzbuzz-fn"
    description: str                     # What this feature does
    status: FeatureStatus                # "pending" or "done"
    acceptance_criteria: List[str] = []  # Concrete, verifiable criteria
```

`FeatureStatus` is an enum: `pending` (value `"pending"`) or `done` (value `"done"`).

### Methods

| Method | Description |
|--------|-------------|
| `pending_features()` | Returns list of features with `status == pending` |
| `done_features()` | Returns list of features with `status == done` |
| `mark_done(feature_id)` | Sets feature's status to `done`. Raises `KeyError` if ID not found. |
| `to_markdown()` | Serializes to Markdown string (the `spec.md` format) |
| `from_markdown(text)` | Classmethod. Parses Markdown back to a SpecArtifact (best-effort). |

### Example JSON (Planner output)

The Planner returns this JSON; the harness calls `SpecArtifact(**data)`:

```json
{
  "task": "write a fizzbuzz function in fizzbuzz.py and test it",
  "summary": "Implement a fizzbuzz function that prints 1 to n with standard substitutions, and write a pytest test suite covering all cases.",
  "test_command": "python -m pytest -q",
  "notes": "",
  "features": [
    {
      "id": "fizzbuzz-fn",
      "description": "Implement fizzbuzz(n) function in fizzbuzz.py",
      "status": "pending",
      "acceptance_criteria": [
        "returns correct output for n=15",
        "replaces multiples of 3 with Fizz",
        "replaces multiples of 5 with Buzz",
        "replaces multiples of 15 with FizzBuzz"
      ]
    },
    {
      "id": "test-suite",
      "description": "Write pytest test suite in test_fizzbuzz.py",
      "status": "pending",
      "acceptance_criteria": [
        "covers all acceptance criteria for fizzbuzz-fn",
        "all tests pass with pytest -q"
      ]
    }
  ]
}
```

### Example Markdown (spec.md)

```markdown
# Spec: write a fizzbuzz function in fizzbuzz.py and test it

## Summary
Implement a fizzbuzz function that prints 1 to n with standard substitutions,
and write a pytest test suite covering all cases.

## Features
- [ ] **fizzbuzz-fn**: Implement fizzbuzz(n) function in fizzbuzz.py
  - returns correct output for n=15
  - replaces multiples of 3 with Fizz
  - replaces multiples of 5 with Buzz
  - replaces multiples of 15 with FizzBuzz
- [ ] **test-suite**: Write pytest test suite in test_fizzbuzz.py
  - covers all acceptance criteria for fizzbuzz-fn
  - all tests pass with pytest -q

## Test Command
```
python -m pytest -q
```
```

---

## EvalArtifact

The Evaluator's output for one sprint. Saved to `eval.md` and logged as an `eval_result` event.

### Schema

```python
class EvalArtifact(BaseModel):
    sprint: int                          # Sprint number (1-based)
    verdict: EvalVerdict                 # "pass" or "fail"
    score: float                         # 0.0 to 1.0
    passed_checks: List[str] = []        # Checks that succeeded
    failed_checks: List[str] = []        # Checks that failed
    observations: str = ""              # Prose notes for the Generator
    next_actions: List[str] = []         # Concrete steps for the next sprint
    memory_entries: List[str] = []       # 1-3 bullets for memory.md
```

`EvalVerdict` is an enum: `pass_` (value `"pass"`) or `fail` (value `"fail"`).

The `score` field has validators: `ge=0.0, le=1.0`.

### Score guide

| Score | Interpretation |
|-------|---------------|
| 1.0 | All acceptance criteria met, all tests pass |
| 0.7–0.9 | Most criteria met, minor issues |
| 0.4–0.6 | Partial implementation, significant gaps |
| 0.0–0.3 | Mostly broken or wrong approach |

The pass threshold is `0.7` (configurable in `EVALUATOR.pass_threshold`).

### Methods

| Method | Description |
|--------|-------------|
| `to_markdown()` | Serializes to Markdown string (the `eval.md` format) |

There is no `from_markdown()` for `EvalArtifact`. The harness stores the full structured data in the `eval_result` event log; `session.get_eval()` reads from there.

### Example JSON (Evaluator output)

```json
{
  "sprint": 1,
  "verdict": "pass",
  "score": 0.9,
  "passed_checks": [
    "fizzbuzz.py exists and is importable",
    "fizzbuzz(15) returns correct sequence",
    "Fizz at multiples of 3",
    "Buzz at multiples of 5",
    "FizzBuzz at multiples of 15"
  ],
  "failed_checks": [
    "n=0 raises no error (undefined behavior)"
  ],
  "observations": "Implementation is correct for all positive integers. The n=0 case is undefined in the spec but conventionally should raise ValueError.",
  "next_actions": [
    "Add n <= 0 guard: raise ValueError('n must be positive')"
  ],
  "memory_entries": [
    "fizzbuzz n=0 edge case not handled; add ValueError guard"
  ]
}
```

### Example Markdown (eval.md)

```markdown
# Eval: Sprint 1

**Verdict:** pass  **Score:** 90%

## Passed
- fizzbuzz.py exists and is importable
- fizzbuzz(15) returns correct sequence
- Fizz at multiples of 3
- Buzz at multiples of 5
- FizzBuzz at multiples of 15

## Failed
- n=0 raises no error (undefined behavior)

## Observations
Implementation is correct for all positive integers. The n=0 case is
undefined in the spec but conventionally should raise ValueError.

## Next Actions
- Add n <= 0 guard: raise ValueError('n must be positive')
```

---

## Parsing Claude responses

Both artifacts are returned by Claude as JSON. The harness uses `_parse_json_artifact()` in `harness.py` to extract and parse the JSON:

```python
def _parse_json_artifact(text: str, model_class):
    # Strip markdown code fences (```json ... ```) if present
    # Find bare JSON object if no fences
    # json.loads() + model_class(**data)
```

If parsing fails, a `ValueError` is raised with the original response text for debugging.
