# ADR-001: Role Separation (Planner / Generator / Evaluator)

**Status:** Accepted  
**Date:** April 2026

---

## Context

The initial design question was whether to build a single-agent harness (like mini-coding-agent, pi, and Claude Code) or a multi-role harness (like Anthropic's internal three-agent system).

A single-agent harness is simpler: one system prompt, one tool set, one loop. The agent plans and implements and evaluates in a single conversation. This is the architecture of every open-source coding agent as of early 2026.

The problem with single-agent harnesses on long tasks:

1. **Conflicting responsibilities in one context.** Planning requires broad, creative thinking about decomposition. Implementation requires focused, incremental problem-solving. Evaluation requires objective assessment of whether the implementation works. These are cognitively different modes. A single agent in a single conversation tries to do all three simultaneously, which introduces confusion between modes (the planning reasoning is still in context when the implementation is happening).

2. **Self-evaluation bias.** When the same agent that wrote the code evaluates whether it's correct, the evaluation is unreliable. The agent has an implicit stake in the outcome — it rationalizes failures and declares success prematurely. This is not a prompt engineering problem; it is a structural problem.

3. **Context drift across all tasks.** Without role isolation, the context window fills with the interleaved trace of planning, implementation attempts, backtracking, and partial evaluations. After 20+ turns, the model is reasoning over a tangled history.

---

## Decision

Three roles, each running in an isolated context with a role-specific system prompt and tool subset:

- **Planner:** Runs once. Reads the task and workspace. Produces a structured spec with features and acceptance criteria.
- **Generator:** Runs once per sprint. Reads the spec, eval, and memory. Implements one pending feature. Signals completion by returning a tool-free response.
- **Evaluator:** Runs once per Generator sprint. Reads the spec and Generator summary. Runs tests, checks acceptance criteria, produces a scored eval. Never writes code.

---

## Alternatives considered

**Single agent with better prompting:** Attempted by most prior harnesses. Works for simple tasks but degrades on complex, multi-step tasks due to context drift and self-evaluation bias. Not chosen.

**Two roles (Planner + Generator/Evaluator combined):** Reduces the evaluation independence benefit. The Generator/Evaluator split is the core of the feedback loop. Not chosen.

**Four+ roles (e.g., separate Debugger or Reviewer):** Adds complexity without a validated benefit. The three-role pattern is the minimum that provides role separation, context isolation, and independent evaluation. Not chosen for this implementation.

---

## Consequences

**Positive:**
- Each role starts with a clean context seeded from artifacts — no context drift between roles
- Evaluator is structurally independent from Generator — evaluation quality is higher
- System prompts can be tuned per role without affecting other roles
- Tool sets are minimal and purpose-specific

**Negative:**
- More API calls per task (three roles minimum, each with tool calls)
- Planner's spec quality determines task success — a poor spec produces a poor outcome
- Artifact serialization/deserialization adds code complexity
- JSON parsing of LLM responses introduces a failure mode (malformed JSON)

**Mitigations:**
- JSON parsing failures include a response preview for debugging
- Prompt caching on static system prompts reduces cost of additional API calls
- The spec format (2–6 features with acceptance criteria) is constrained to be parseable
