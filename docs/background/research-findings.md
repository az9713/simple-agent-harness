# Research Findings

This document synthesizes the harness engineering research that informed the design. Four primary sources were studied: OpenAI/Codex (Ryan Lopopolo, Frontier team), LangChain's deep-agent optimization work, Vercel's d0 agent case study, and Anthropic's published harness engineering blog posts.

The research was conducted at the start of the design session in April 2026, with three parallel scout agents reading source materials simultaneously. The full session history is in [Design Session](design-session.md).

---

## Source 1: OpenAI/Codex — Ryan Lopopolo, Latent Space Interview

### Zero human-written code experiment

Frontier (OpenAI's internal tooling team) ran an experiment: build an internal product with zero lines of manually written code across a 1+ million line codebase. They succeeded, achieving approximately 10x velocity compared to hand-authoring, after an initial 1.5-month ramp-up period.

Key finding: success depended not just on model quality but on **repo ergonomics and agent-facing infrastructure**. The harness, not the model, was the limiting factor.

### Repository as system of record

The most significant reframing from this work: the repository is not just an artifact store. It is the **system of record for agent behavior**.

Policy, context, and taste are encoded as persistent textual assets: docs, lint rules, test expectations, dashboards, CLI wrappers, specs. Every agent failure reveals a missing non-functional requirement — and the harness-engineering loop treats failures as process-design data to encode back into the repo.

This is closer to **process control engineering** than classical prompt engineering.

### Agent legibility over human legibility

Ryan introduced the concept of **agent-legible code**: code architecture optimized for agent comprehension rather than human readability. Standard commands, reusable abstractions with built-in observability, clean decomposition.

CLI design is critical: verb-efficient interfaces, minimal structured output, suppress noise (e.g., already-formatted-file spam, show only failing tests). The analogy: human engineers become tech leads of agent "organizations," not individual code authors.

### Skill distillation and self-improving workflows

Skills = "short top-level instruction + modular markdown docs" encoding engineering taste, tech constraints, quality scorecards, guardrails.

Daily loops over session logs, PR comments, and failed builds synthesize org-wide process improvements. This creates a **team-wide closed learning loop**: individual trajectory -> organizational process knowledge -> repo context -> better future runs.

The codebase becomes a continuously updated **organizational cognition substrate**.

### Entropy management and rework state

Large codebases grow chaotic. The key insight: if a PR is not good enough, **trash the worktree and start from scratch**. No sunk-cost attachment. Code is cheap; the harness is valuable.

### Spec-driven distribution ("ghost libraries")

Systems distributed not as full implementations but as **reconstruction-grade specs**: derive spec -> spawn agent to implement -> spawn agent to compare against upstream -> refine -> repeat. A new software artifact between "source code" and "design doc."

### Implications for this harness

- Structured specs as primary artifacts (SpecArtifact)
- Memory as encoded lessons (memory.md)
- The harness as the durable asset, not the generated code

---

## Source 2: LangChain — Deep Agent Harness Optimization

### Quantified improvement

LangChain improved their deepagents-cli from 52.8% -> 66.5% accuracy (13.7-point gain) on Terminal Bench 2.0, moving from top-30 to top-5 on the leaderboard. Model held constant: all improvements came from harness changes only.

Additional improvements: success rate 80% -> 100%, fewer tokens, fewer steps, faster responses.

### The three knobs

LangChain identified that a harness has many levers but focused on three:
1. **System prompt** — the instruction layer
2. **Tools** — what the agent can invoke
3. **Middleware** — hooks around model and tool calls

This compression strategy finds high-ROI improvements quickly.

### Trace-based error analysis

Models are black boxes; their inputs and outputs in text space are the window into failure.

Workflow: fetch traces (LangSmith) -> spawn parallel error-analysis agents -> synthesize findings -> aggregate feedback -> refine harness.

This is analogous to boosting: focus on previous mistakes to iteratively eliminate error classes. Makes harness improvement repeatable and scalable.

### Self-verification and feedback loops

Agents can self-improve via verification feedback. Emphasis on capturing failure patterns and encoding them as improvements. This is the inspiration for the Evaluator's `memory_entries` — distilled failure observations that feed forward into future sprints.

### Implications for this harness

- The three-role architecture directly maps to "system prompt" and "tools" knobs
- The Evaluator is the harness's built-in feedback mechanism
- memory.md is the encoded failure pattern store

---

## Source 3: Vercel — "We Removed 80% of Our Agent's Tools"

### The sophistication trap

Vercel's d0 agent (data analysis) started with a sophisticated design: specialized tools, heavy prompt engineering, careful context management.

Result: fragile, slow, required constant maintenance. 80% success rate.

### The radical pivot

Vercel removed 80% of the tools, stripping the agent down to essentially one tool: **execute arbitrary bash commands**.

Hypothesis: "What if bash is all you need? Models are getting smarter, context windows are getting larger, so maybe the best agent architecture is almost no architecture at all."

Results:
- 100% success rate (vs. 80%)
- 40% fewer tokens
- 40% fewer steps
- 3.5x faster

Simpler to maintain. No custom tool brittleness.

### The mechanism

The filesystem becomes the agent's interface to the world. Bash is the universal interface layer. Model capability and context window size are the limiting factors, not tool coverage.

More tools = more decision overhead. With bash, the model just writes the command. With 16 tools, the model spends tokens deciding which specialized tool applies.

### Implications for this harness

This was the most surprising and directly applicable finding. The 4-tool design is directly motivated by it. `bash` is the power tool. `read_file`, `write_file`, and `search` exist only where they provide clear advantages over bash equivalents (safety, line numbers, ripgrep performance) — not to add capabilities.

---

## Source 4: Anthropic — Harness Engineering Blog Posts

### Effective harnesses for long-running agents

Anthropic's blog identified the core challenges in long-running agent sessions:
- Context window management
- Task decomposition and spec creation
- Evaluation and feedback loops
- Session resumability

Their key recommendation: **structured handoff artifacts** (the spec/eval pattern) are more reliable than compaction because they carry exactly what matters forward with no precision loss.

### Harness design for long-running application development

This post described the internal three-agent system used for full-stack app generation: an initializer that creates a detailed spec, a generator that implements features incrementally, and an evaluator that runs tests and drives the generator.

Key design properties:
- Fresh context per role (context resets)
- Structured artifacts as the handoff mechanism
- GAN-style Generator/Evaluator feedback loop
- No step cap

This post was the primary architectural inspiration for this harness. The generalization from web-app-generation-only to general-purpose coding is this harness's main contribution.

### Anthropic Managed Agents

The Managed Agents API documented the stateless harness + external session pattern. The harness is a function; state lives outside. This makes the harness trivially resumable and horizontally scalable.

---

## Universal harness truths (points of agreement across all four sources)

All four sources converge on the same set of principles:

**1. Harness > model training.** All sources prioritize investment in harness over waiting for model improvements. LangChain demonstrates a 13.7-point gain from harness alone. Vercel achieves 100% success by stripping tools. OpenAI frames it as "on-policy harness design."

**2. Repository/filesystem as control surface.** OpenAI, LangChain, and Vercel all converge on the repo (or filesystem) as the primary interface through which humans shape agent behavior. Code, docs, tests, specs are a policy engine, not ancillary artifacts.

**3. Observability unlocks iteration.** LangChain uses traces explicitly; OpenAI builds in logging; Vercel relies on filesystem visibility. All three rely on transparent feedback loops to understand failures and refine.

**4. Fewer, simpler tools beat many specialized ones.** Vercel's empirical result validates the principle. Powerful models + raw data access > many narrow tools.

**5. Cost of sophistication grows nonlinearly.** Specialized prompt engineering, custom tools, and context management introduce fragility that requires constant tuning. Simpler harnesses scale better.

**6. Humans encode non-functional requirements.** Every agent failure reveals a missing non-functional requirement. Harness improvement = observe failure -> infer requirement -> encode into repo -> better future runs.

---

## Key design tradeoffs (productive disagreements)

**Tool proliferation vs. minimalism:** OpenAI favors CLI wrappers and specialized tooling to expose only what the agent needs. Vercel favors minimizing to one tool. This harness takes Vercel's position: bash-first, with three supporting tools for specific advantages.

**Spec-driven vs. filesystem-driven:** OpenAI invests in reconstruction-grade specs as the primary artifact. Vercel prioritizes raw filesystem access. This harness combines them: structured SpecArtifact for role coordination, filesystem-first for implementation (the Generator uses bash to inspect files directly, not just the spec).

**Continuous distillation vs. benchmark-driven:** OpenAI does daily loops synthesizing session logs into skills. LangChain does structured benchmark experiments. This harness takes the OpenAI approach for memory (continuous eval distillation) and the LangChain approach for evaluation (structured scored sprints).
