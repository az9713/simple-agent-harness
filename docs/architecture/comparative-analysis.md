# Comparative Analysis

This document analyzes five prior coding agent harnesses, identifies their core limitations, and explains how this harness addresses each one. All analysis is grounded in the source material studied during the design phase (see [Research Findings](../background/research-findings.md) and [Design Session](../background/design-session.md)).

---

## Summary comparison table

| Property | mini-coding-agent | pi | Claude Code | Anthropic 3-agent | Managed Agents | **This harness** |
|----------|------------------|----|------------|-------------------|---------------|-----------------|
| Open source | Yes | Yes | No | No | No | **Yes** |
| Self-hostable | Yes | Yes | Yes | No | No | **Yes** |
| Multi-role separation | No | No | No | Yes | Yes | **Yes** |
| Evaluation feedback loop | No | No | No | Yes | Partial | **Yes** |
| Context resets (not compaction) | No | No | No | Yes | Yes | **Yes** |
| Stateless harness + external session | No | No | Partial | No | Yes | **Yes** |
| Minimal tool set (<=4) | No (7 tools) | No (9 tools) | No (15+ tools) | N/A | N/A | **Yes (4 tools)** |
| Structured handoff artifacts | No | No | No | Yes | Yes | **Yes** |
| Step cap removed | No (6 steps) | Yes | Yes | Yes | Yes | **Yes** |
| General purpose (not app-gen only) | Yes | Yes | Yes | No | Partial | **Yes** |
| Language | Python | TypeScript | TypeScript | N/A | N/A | **Python** |

---

## mini-coding-agent (Sebastian Raschka)

**Source:** `raschka/agent_harness_raschka/mini_coding_agent.py`  
**Language:** Python (~1,400 lines, single file)  
**Purpose:** Educational reference implementation

### What it does well

mini-coding-agent is exceptional as a teaching artifact. The entire agent lives in one file, organized around six documented components that map cleanly to the key concerns of any agent harness:

1. Live Repo Context (`WorkspaceContext`)
2. Prompt Shape and Cache Reuse
3. Structured Tools, Validation, and Permissions
4. Context Reduction and Output Management
5. Transcripts, Memory, and Resumption
6. Delegation and Bounded Subagents

The tool approval gate (`approve()`), session persistence (JSON in `.mini-coding-agent/`), and the `delegate` tool for bounded child agents are all sophisticated choices for a single-file educational implementation.

### Core limitations

**Step cap (6 steps by default):** The `--max-steps` argument defaults to 6. Real tasks routinely need more. This is explicitly an educational constraint, but it means mini-coding-agent cannot complete non-trivial tasks without increasing the cap.

**Context reduction via clipping:** `history_text()` compresses old turns by deduplicating reads and hard-clipping items that exceed character limits. By turn 8 on a complex task, the context is a lossy approximation of what actually happened. The agent cannot reliably recall what it tried four turns ago.

**No evaluation loop:** When the agent says it's done, there is no independent check. The agent evaluates its own work, which is systematically biased toward optimism. Partial implementations pass silently.

**Single agent:** One agent plans, implements, and evaluates. These are fundamentally different cognitive tasks that benefit from different system prompts, different tool sets, and fresh context.

**7 tools (including `patch_file` and `delegate`):** `patch_file` requires exact string matches that become brittle on modified files. `delegate` creates a separate agent subprocess, which adds overhead and complexity without the structured handoff benefits of role separation.

### Key insight to preserve

mini-coding-agent's prompt cache architecture (`build_prefix()` builds a static prefix once and reuses it across all turns) is the right approach. This harness inherits it: the static system prompt never changes within a role, enabling cache hits on every API call.

---

## pi (Mario Zechner / badlogicgames)

**Source:** `pi-mono-main/packages/coding-agent/`, `packages/agent/`  
**Language:** TypeScript (monorepo, ~8 packages)  
**Purpose:** Production open-source coding agent

### What it does well

pi is a production-quality, actively maintained coding agent. Several design decisions are genuinely sophisticated:

**Multi-provider AI layer (`@mariozechner/pi-ai`):** A unified provider interface that abstracts over Anthropic, OpenAI, Google, and local models. This is useful for model portability.

**Structured compaction (`branch-summarization.ts`):** pi's compaction is more careful than mini-coding-agent's. It tracks which files were read and modified across compaction boundaries, and regenerates a structured context block that includes file operation history. This is substantially better than naive summarization.

**Rich TUI:** pi's terminal UI (differential rendering, custom TUI library) is significantly better than mini-coding-agent's readline REPL.

**Skills and extensions:** pi supports loadable skills (Markdown instruction files) and extension points for adding tools, context, and behaviors without modifying the core.

### Core limitations

**Single agent:** pi is a single agent with no role separation. The same agent that plans implementation also evaluates whether it worked. The compaction system helps manage context length, but the fundamental problem — one agent doing everything — remains.

**No evaluation feedback loop:** When pi decides it's done, there is no independent Evaluator checking whether the implementation actually passes acceptance criteria. pi relies on the agent's self-assessment.

**Compaction precision loss:** Even pi's sophisticated compaction is lossy. The branch summarization (`branch-summarization.ts`) calls an LLM to summarize the conversation. That LLM summarization will drop details that matter to the next turn. The alternative — structured handoff artifacts with explicit fields — is more precise.

**Context control is manual developer burden:** pi's `AgentLoopConfig` exposes many knobs (`maxTokens`, `maxTurns`, `compactionContext`, custom context builders) that require the developer to understand and configure. This is appropriate for a library but not a harness — a harness should make the right decisions automatically.

**TypeScript only:** pi's AI layer and agent core are TypeScript packages. This is fine for JavaScript/Node.js projects but excludes Python-native workflows (ML pipelines, data science, Python web services).

### Key insight to preserve

pi's `@mariozechner/pi-ai` unified provider interface is the right long-term direction. This harness starts Anthropic-only but the provider abstraction layer is worth adding as a future improvement.

---

## Claude Code (Anthropic)

**Source:** Closed source. Analysis based on published documentation, CHANGELOG, and architectural descriptions in Anthropic's harness engineering blog posts.  
**Language:** TypeScript (Node.js CLI)  
**Purpose:** Production AI coding assistant

### What it does well

Claude Code represents the state of the art in single-agent coding tools as of 2026. Several features are production-validated at scale:

**Lazy tool loading:** Claude Code loads tool schemas on demand rather than providing all 50+ tools upfront. This reduces context size by ~95% and speeds up every API call. The "tool search" pattern (a meta-tool that fetches schemas for other tools) is genuinely clever.

**Prompt caching:** Static system prefixes are cache-stable across all turns, achieving near-100% cache hit rates for repeat calls.

**CLAUDE.md / MCP integration:** The ability to encode project-specific guidance in `CLAUDE.md` files and load custom tools via Model Context Protocol is a powerful extensibility pattern.

**TodoWrite for task tracking:** A structured task list within the agent's context that it can update allows long tasks to maintain coherence without losing track of what's been done.

**Worktree isolation:** Running tasks in separate git worktrees prevents agent actions from interfering with the user's working tree.

### Core limitations

**Closed source:** The harness internals — context compaction strategy, tool routing, session management — are opaque. Researchers and developers who want to understand, modify, or extend the harness cannot.

**Opaque context compaction:** Claude Code uses compaction to manage long sessions. The exact mechanism is not public. Based on behavior and documentation, it summarizes prior turns when approaching context limits. This has the same fundamental precision limitations as other compaction approaches.

**Monolithic single-agent:** Claude Code is one agent. It plans, implements, evaluates, and reports back. There is no external judge; the agent determines when it's satisfied.

**Not extensible for research:** Because it's closed source and not designed as a library, Claude Code cannot be used as a platform for harness research. You cannot swap in a different evaluation strategy, add a structured planning phase, or change the context management approach.

### Key insights to preserve

Claude Code's lazy tool loading (95% context reduction), prompt cache stability, and CLAUDE.md context injection are all worth adopting. This harness inherits the static system prompt (cache-stable) and role-specific tool subsets (lazy loading via `RoleConfig.tool_schemas`). Future work should add CLAUDE.md-style context injection.

---

## Anthropic Three-Agent Harness

**Source:** Anthropic's blog post "Harness design for long-running application development." No open implementation.  
**Language:** Unknown (internal Anthropic system)  
**Purpose:** Full-stack web application generation

### What it does well

The Anthropic three-agent harness is the direct inspiration for this implementation. It demonstrated three advances simultaneously:

**Role separation (Initializer / Generator / Evaluator):** Three specialized agents, each with a distinct purpose and limited responsibility. The Initializer creates a detailed spec from the user's task. The Generator implements features one at a time. The Evaluator runs the test suite and scores each sprint.

**Structured handoff artifacts:** Each role produces a structured artifact that the next role reads. The spec is not a conversation history summary — it's a precise, machine-parseable document. This is the key difference from compaction.

**GAN-style feedback loop:** The Generator/Evaluator cycle mirrors a generative adversarial network: the Generator produces code, the Evaluator challenges it. This loop drives the Generator toward implementations that actually pass acceptance criteria, not just implementations that look reasonable.

**Context resets between sprints:** Each role runs in a fresh context seeded from artifacts. No conversation history carries over.

### Core limitations

**No open implementation:** The Anthropic three-agent harness is described in a blog post but not released as code. Researchers and developers cannot use, study, or extend it.

**Purpose-built for full-stack app generation:** The harness was designed specifically for generating React + backend web applications. The spec format, tool set, and evaluation criteria are tuned for that use case. It is not general-purpose.

**Unknown generalization behavior:** Because the harness is internal and purpose-built, its behavior on non-web-app tasks (data processing, CLI tools, library refactors, configuration generation) is unknown.

### What this harness takes from it

Everything. Role separation, structured handoff artifacts, context resets, and the Generator/Evaluator loop are all directly derived from the Anthropic three-agent pattern. This harness generalizes it: the spec format works for any coding task, the tool set is not web-app-specific, and the evaluation criteria come from the acceptance criteria the Planner writes.

---

## Anthropic Managed Agents

**Source:** Anthropic's Managed Agents API documentation.  
**Language:** Cloud service (HTTP API)  
**Purpose:** Production agentic workflows

### What it does well

Managed Agents formalized the stateless harness + external session pattern. The key insight: a harness that is a pure function of session state is trivially resumable, horizontally scalable, and debuggable. State that lives outside the harness (in a database or object store) survives process restarts, network interruptions, and scaling events.

### Core limitations

**Cloud-only:** Managed Agents is a paid API service. There is no self-hosted option.

**Opaque infrastructure:** The session storage mechanism, event log format, and internal routing are not exposed.

**Not general-purpose for research:** Like Claude Code, Managed Agents is a product, not a research platform.

### What this harness takes from it

The stateless harness + external session pattern. `run_turn()` in `harness.py` is a pure function of `(session, role, work_dir)`. The session stores everything; the harness computes from it. This makes the harness trivially resumable: `Session.resume()` reads the current artifact state and `run_generator_evaluator_loop()` continues from wherever it left off.

---

## Vercel d0 Agent

**Source:** Vercel's blog post "We removed 80% of our agent's tools."  
**Language:** TypeScript  
**Purpose:** Data analysis agent (d0)

### What it does well

Vercel's case study provided the most counterintuitive and empirically validated finding in this research: stripping 13 specialized tools down to 1 (`bash`) produced better results across every metric.

Before: 16 tools, 80% success rate, slow responses  
After: 3 tools (bash + 2 minor), 100% success rate, 40% fewer tokens, 40% fewer steps, 3.5x faster

The mechanism: more tools create more decision overhead. Claude spends tokens deciding which specialized tool applies to each sub-problem. With bash, it writes the command. The powerful model reasons directly over raw data (Cube DSL files) without specialized tooling to intermediate it.

The implication: **tool minimalism is a performance optimization, not a simplicity preference.** The benefit scales with model capability — more capable models get more out of fewer tools because they can reason directly.

### What this harness takes from it

The 4-tool design. `bash` is the power tool; `read_file` and `search` exist only because they save subprocess overhead for common operations, not because they provide capabilities bash can't. There is no `list_dir`, `patch_file`, `move_file`, `install_package`, or role-specific meta-tool.

---

## Design decisions that differentiate this harness

### Why Python, not TypeScript

Claude Code and pi are TypeScript. Python was chosen for this harness because:
- The ML/AI research ecosystem (NumPy, PyTorch, Hugging Face, etc.) is Python-native
- The Anthropic Python SDK is the reference implementation
- mini-coding-agent and most agent research codebases are Python
- Python's readability makes the harness easier to study and extend

TypeScript has real advantages (streaming, event-driven UX, pi-ai's multi-provider layer) and is worth considering for a future rewrite.

### Why no framework (LangChain, LangGraph, etc.)

Direct Anthropic SDK calls. No framework dependency. This keeps the implementation:
- **Readable:** the 200-line `harness.py` is the complete sprint loop; no framework abstraction hides the logic
- **Debuggable:** every Claude API call is directly visible in `run_turn()`
- **Portable:** switching models means changing one environment variable; switching providers means changing the client initialization

LangChain and LangGraph are excellent for building production pipelines on top of agent patterns. They are overhead for a reference harness whose purpose is to be understood, not just used.
