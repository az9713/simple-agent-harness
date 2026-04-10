# ADR-002: Context Resets Instead of Compaction

**Status:** Accepted  
**Date:** April 2026

---

## Context

Every agent harness that runs sessions longer than ~10 turns must decide how to handle context growth. Two approaches exist:

**Compaction (summarization):** When history approaches the context limit, an LLM summarizes the oldest turns. The summary replaces the original turns. Used by mini-coding-agent (character clipping), pi (structured branch summarization with file tracking), and Claude Code (mechanism undisclosed).

**Context resets:** When a phase boundary is reached (role transition), the message history is discarded entirely. The next phase starts with a fresh context seeded from structured artifacts. Used by Anthropic's internal three-agent harness.

The question was which approach to use for inter-sprint context management.

---

## Decision

Context resets at every sprint boundary.

Each Generator sprint starts with a fresh `messages` list containing one seeded user message. This message is assembled by `build_sprint_context()` from:
- The current `spec.md` (full feature list with checkbox status)
- The latest `eval.md` (last Evaluator's verdict, score, checks, observations, next actions)
- The current `memory.md` (up to 60 lines of distilled factual observations)

No prior turn's content enters the new sprint's context window.

**Within a sprint,** a rolling window of 12 turns is maintained, but no summarization occurs. The seeded context (first message) is always preserved; the oldest intermediate turns are dropped when the window is exceeded.

---

## Alternatives considered

**Compaction (pi-style with file tracking):** pi's branch summarization is more careful than naive compaction — it preserves file operation history and reconstructs a structured context block. However, the LLM summarization step is still lossy: it will drop specific error messages, exact values, and subtle constraints that the next sprint may need. Not chosen.

**Compaction (rolling summary only):** Using an LLM to summarize only the tail of the conversation while keeping recent turns intact. Partially addresses precision loss but is complex to implement correctly and still degraded by the summarization step. Not chosen.

**Full history (no compaction, no resets):** Let the context window fill and fail with a context-too-long error. Clearly inadequate for long sessions. Not considered.

**Hybrid (resets at role boundaries, compaction within roles):** Could make sense for very long Generator sprints (30+ turns). Not implemented in the current version; the 12-turn rolling window addresses this case without compaction.

---

## Why resets beat compaction for inter-sprint memory

The core argument:

**Compaction is a compression problem.** You are taking N turns of rich information and producing M << N tokens of compressed information. Information is necessarily lost.

**Context resets are not a compression problem.** You are not compressing history — you are selecting exactly what the next sprint needs: the spec (what to build), the eval (how the last attempt scored and what went wrong), and memory (factual observations from prior sprints).

The spec contains the full feature list including completion status. The eval contains the Evaluator's objective assessment. Memory contains the Evaluator's distilled observations. Together, these three artifacts carry more *relevant* information than a compacted conversation history, with none of the noise.

---

## The memory.md design

Context resets create a concern: if each sprint is fresh, how does the Generator learn from prior failures?

`memory.md` addresses this. After each Evaluator sprint, the Evaluator appends 1–3 distilled factual bullets about what it observed. These are loaded into every subsequent sprint's seeded context.

Key constraints:
- **Max 60 lines, LRU eviction:** Oldest entries are dropped when the file exceeds 60 lines. Forces selection of the most recent and relevant observations.
- **Evaluator-only writes:** The Generator cannot write to `memory.md`. Only the Evaluator can. This grounds memory entries in objective observations (test results, file inspection) rather than the Generator's self-assessment.
- **Factual, not prescriptive:** Evaluator is instructed to write facts ("test_concurrent failed with TimeoutError") not instructions ("should use async"). The Generator decides what to do about the facts.

---

## Consequences

**Positive:**
- Each sprint starts with a clean, high-signal context
- No context drift — the Generator in sprint 5 is not confused by sprint 1's reasoning
- Artifacts are plain Markdown files — inspectable and editable by humans
- Resumption is trivial — just read the current artifacts

**Negative:**
- Information from mid-sprint tool calls is not carried forward (only the Evaluator's distilled observations)
- Very long sprints still risk context degradation via the rolling window (though the seeded context is preserved)
- If the Evaluator writes poor memory entries, the Generator gets poor cross-sprint memory

**Mitigations:**
- Evaluator is instructed with specific examples of good vs. bad memory entries
- The seeded context is always preserved in the rolling window
- Memory entries are human-readable and editable in `memory.md`
