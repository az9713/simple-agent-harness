# Context Resets vs. Compaction

Every coding agent running long tasks faces the same problem: conversation history grows until it exceeds the context window. How you handle that growth determines whether your agent degrades or stays sharp.

---

## The two approaches

**Compaction (summarization):** When history gets too long, an LLM summarizes the oldest turns into a paragraph. The summary replaces the original turns. The summary plus the recent turns becomes the new context. Used by: pi, mini-coding-agent, Claude Code.

**Context resets:** When a sprint ends, the message history is discarded entirely. The next sprint starts with a fresh message list containing one seeded user message built from structured handoff artifacts. Used by: this harness, Anthropic's internal three-agent system.

---

## Why compaction degrades

Compaction looks reasonable on paper. In practice it has two failure modes:

### Precision loss

When you summarize "I tried writing to `/tmp/upload.txt` but it failed with a permission error, so I switched to `/var/data/uploads/` which worked" into "the agent had some file permission issues," the next agent doesn't know:
- Which path failed
- Which path succeeded
- That this is a known pitfall to avoid

This information is *exactly* what you need for the next sprint. Compaction destroys it.

mini-coding-agent's context reduction (`history_text()`) clips outputs at 4,000 chars and deduplicates old reads. It works for short sessions but by turn 8, the context is a heavily lossy summary. The agent literally cannot remember what it tried six turns ago.

### Context drift

Compaction keeps old turns in the message list, just summarized. This means the model is still reasoning over a tangled chain of prior attempts, backtracking, and superseded decisions. After enough compaction rounds, the "history" is a fiction that bears little relation to what actually happened. The model starts to contradict itself.

pi's compaction is more sophisticated (it tracks read/modified files across compaction boundaries and regenerates a structured context block), but it still has the fundamental precision tradeoff.

---

## Why resets work

A context reset is not amnesia — it's a clean handoff.

The new sprint starts with a single seeded user message assembled from three artifacts:

```
## Current Spec
[contents of spec.md — feature list with checkboxes, acceptance criteria]

---

## Last Eval
[contents of eval.md — what passed, what failed, next actions]

---

## Memory (lessons from prior sprints)
[contents of memory.md — 1-3 bullets per sprint, max 60 lines]
```

This is *more* information than compaction provides on what matters, and *zero* noise from prior conversation turns that are no longer relevant.

### The artifacts carry exactly what the model needs

**spec.md** tells the Generator: here is the full plan, here is the current state of completion, here are the acceptance criteria for the feature you need to implement.

**eval.md** tells the Generator: here is what the last sprint achieved, here is what failed, here are concrete next actions.

**memory.md** tells the Generator: here are the accumulated lessons from all prior sprints in this session — the approaches that failed, the constraints that emerged, the things that worked.

None of this requires conversation history to be preserved.

### Resets eliminate context drift

The Generator in sprint 5 cannot be confused by decisions made in sprint 1. It has the spec (current state), the eval (last result), and memory (factual observations). It reasons from a clean slate about a well-defined problem.

---

## The memory.md tradeoff

Context resets create a legitimate concern: if each sprint is fresh, how does the Generator learn that a particular approach failed?

The answer is `memory.md`. After each Evaluator sprint, the Evaluator appends 1–3 distilled factual bullets:

```
- pytest fails on test_concurrent_upload due to missing await in upload_handler()
- writing to /tmp during tests fails on CI; use tmp_path fixture instead
- the fizzbuzz edge case at n=15 requires both FizzBuzz, not Fizz
```

These bullets are read at the start of every subsequent sprint. They give the Generator institutional memory without conversation history.

Key constraints that prevent `memory.md` from becoming noise:
- **60-line LRU cap** — oldest lines are dropped when the file exceeds 60 lines. Forces the harness to keep only recent, relevant observations.
- **Evaluator-only writes** — the Generator never writes to `memory.md`. Only the Evaluator does, after objectively observing test results. This keeps entries grounded in facts ("test failed with X") rather than the Generator's self-assessments ("I think I should try Y").
- **1-3 entries per sprint max** — the Evaluator is instructed to distill the most important observations only.

---

## Comparison

| Property | Compaction | Context resets |
|----------|-----------|---------------|
| Precision | Lossy — LLM summarization drops details | Lossless — artifacts carry exactly what matters |
| Context drift | Accumulates over many compactions | Eliminated — each sprint starts clean |
| Cross-sprint memory | Degraded summary in context | Explicit `memory.md` with LRU |
| Implementation complexity | Requires summary LLM call + context reconstruction | Requires artifact serialization/deserialization |
| Debuggability | Hard — history is a fiction | Easy — artifacts are plain Markdown files |
| Resumability | Session state is the summary, which may be stale | Session state is always authoritative artifacts |

---

## The rolling window within a sprint

Within a single sprint, the harness does use a rolling window of 12 turns. This is not compaction — no summarization happens. It is simple truncation: when the message list exceeds 12 turns, the oldest turns (after the seeded context) are dropped.

The seeded context (first message) is always preserved regardless of window size. The model always has the full spec, eval, and memory available, even in long sprints.
