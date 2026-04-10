# Harness Documentation

A three-role coding agent harness: Planner -> Generator <-> Evaluator.

Open-source, self-hostable, Python. Synthesizes the best-validated lessons from mini-coding-agent, pi, Claude Code, Anthropic's three-agent pattern, and Vercel's tool-reduction findings into a single, general-purpose implementation.

---

## Navigation

### Getting started

| Doc | Purpose |
|-----|---------|
| [Prerequisites](getting-started/prerequisites.md) | Python version, API key, dependencies |
| [Quickstart](getting-started/quickstart.md) | Run your first task in under 10 minutes |

### Overview

| Doc | Purpose |
|-----|---------|
| [What is this?](overview/what-is-this.md) | Mental model, architecture summary, why it exists |
| [Key Concepts](overview/key-concepts.md) | Glossary of every term used in the docs |

### Concepts (deep dives)

| Doc | Purpose |
|-----|---------|
| [Three-Role Architecture](concepts/three-role-architecture.md) | How Planner, Generator, and Evaluator work and interact |
| [Context Resets vs Compaction](concepts/context-resets-vs-compaction.md) | Why resets beat summarization for long tasks |
| [Session and Artifacts](concepts/session-and-artifacts.md) | spec.md, eval.md, memory.md, the SQLite event log |
| [Minimal Tool Set](concepts/minimal-tool-set.md) | Why 4 tools and what each one does |

### Reference

| Doc | Purpose |
|-----|---------|
| [CLI Reference](reference/cli.md) | All commands, flags, and exit codes |
| [Tools Reference](reference/tools.md) | bash, read_file, write_file, search — full API |
| [Artifacts Reference](reference/artifacts.md) | SpecArtifact and EvalArtifact schemas |
| [Session Events Reference](reference/session-events.md) | Every event type logged to events.db |

### Architecture

| Doc | Purpose |
|-----|---------|
| [System Design](architecture/system-design.md) | Component diagram, data flows, module responsibilities |
| [Comparative Analysis](architecture/comparative-analysis.md) | How this harness compares to mini-coding-agent, pi, Claude Code, Anthropic 3-agent, Managed Agents |
| [ADR-001: Role Separation](architecture/adr/001-role-separation.md) | Why three roles instead of one |
| [ADR-002: Context Resets](architecture/adr/002-context-resets.md) | Why resets instead of compaction |
| [ADR-003: Minimal Tools](architecture/adr/003-minimal-tools.md) | Why 4 tools instead of 15+ |
| [ADR-004: Stateless Harness](architecture/adr/004-stateless-harness.md) | Why session state lives outside the harness |

### Background

| Doc | Purpose |
|-----|---------|
| [Research Findings](background/research-findings.md) | Synthesis of OpenAI, LangChain, Vercel, and Anthropic harness engineering research |
| [Design Session](background/design-session.md) | Complete session history: research, design interview, plan evolution, implementation decisions |

---

## File structure

```
harness/
  __init__.py      # package marker
  __main__.py      # python -m harness entry point
  artifacts.py     # SpecArtifact and EvalArtifact Pydantic models
  cli.py           # argparse CLI: run / resume / inspect / list
  harness.py       # stateless run_turn() loop + role orchestration
  roles.py         # PLANNER, GENERATOR, EVALUATOR configs
  session.py       # SQLite event log + artifact store
  tools.py         # bash, read_file, write_file, search + dispatch()
pyproject.toml     # dependencies: anthropic, pydantic
```
