"""
Stateless harness loop.

run_turn(session, role, context_messages) → (final_text, tool_call_count)

The harness:
1. Builds the initial message list from handoff artifacts (spec, eval, memory)
2. Calls Claude with the role's system prompt and tool subset
3. Dispatches tool calls one by one, appending results to the message list
4. Loops until Claude returns a response with zero tool_use blocks
5. Logs all events to the session

Context reset between sprints is implemented at the caller level (cli.py):
each sprint calls run_turn() with a fresh message list — no history carries over.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple

import anthropic

from harness.artifacts import EvalArtifact, SpecArtifact
from harness.roles import RoleConfig
from harness.session import Session
from harness.tools import dispatch

# Default model — override with HARNESS_MODEL env var
DEFAULT_MODEL = "claude-sonnet-4-6"

# Rolling window: max turns kept in a single sprint's message list
ROLLING_WINDOW = 12


def _get_client() -> anthropic.Anthropic:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "ANTHROPIC_API_KEY environment variable is not set. "
            "Export it before running the harness."
        )
    return anthropic.Anthropic(api_key=api_key)


def _model() -> str:
    return os.environ.get("HARNESS_MODEL", DEFAULT_MODEL)


# ---------------------------------------------------------------------------
# Context construction
# ---------------------------------------------------------------------------

def build_sprint_context(
    session: Session,
    role_name: str,
    extra: Optional[str] = None,
) -> str:
    """
    Build the initial user message that seeds a sprint with handoff artifacts.

    This message is the first (and only) seeded turn in the sprint — it contains
    everything the role needs to begin work without prior conversation history.
    """
    parts: List[str] = []

    if role_name == "planner":
        task_events = session.get_events("session_start")
        task = task_events[0]["data"].get("task", "") if task_events else ""
        parts.append(f"## Task\n{task}")

    elif role_name == "generator":
        spec = session.get_spec()
        if spec:
            parts.append("## Current Spec\n" + spec.to_markdown())
        eval_ = session.get_eval()
        if eval_:
            parts.append("## Last Eval\n" + eval_.to_markdown())
        memory = session.get_memory()
        if memory.strip():
            parts.append(f"## Memory (lessons from prior sprints)\n{memory}")

    elif role_name == "evaluator":
        spec = session.get_spec()
        if spec:
            parts.append("## Spec\n" + spec.to_markdown())
        sprint_num = session.sprint_count() + 1
        parts.append(f"## Sprint Number\n{sprint_num}")
        if extra:
            parts.append(f"## Generator Sprint Summary\n{extra}")
        memory = session.get_memory()
        if memory.strip():
            parts.append(f"## Memory\n{memory}")

    return "\n\n---\n\n".join(parts)


# ---------------------------------------------------------------------------
# Core loop
# ---------------------------------------------------------------------------

def run_turn(
    session: Session,
    role: RoleConfig,
    work_dir: str,
    extra: Optional[str] = None,
    verbose: bool = False,
) -> Tuple[str, int]:
    """
    Run one complete sprint for *role* until Claude produces a tool-free response.

    Returns:
        (final_text, tool_call_count)

    The caller is responsible for context isolation — this function always
    starts with a fresh message list seeded from session artifacts.
    """
    client = _get_client()
    model = _model()

    # Seed the sprint context
    seed_content = build_sprint_context(session, role.name, extra=extra)
    messages: List[Dict[str, Any]] = [
        {"role": "user", "content": seed_content or "Begin."}
    ]

    session.append(
        "sprint_start",
        {"role": role.name, "sprint": session.sprint_count() + 1},
    )

    tool_call_count = 0
    final_text = ""

    for turn in range(role.max_turns):
        # Keep rolling window: always include first message (seed), then last N-1.
        # Always truncate at assistant-message boundaries so we never keep a
        # tool_result user-message whose corresponding tool_use was dropped —
        # the API rejects tool_result blocks with no matching tool_use.
        if len(messages) > ROLLING_WINDOW:
            tail = messages[-(ROLLING_WINDOW - 1):]
            # If truncation left a dangling user/tool_result at the start, drop it
            if tail and tail[0].get("role") == "user":
                tail = tail[1:]
            messages = [messages[0]] + tail

        response = client.messages.create(
            model=model,
            max_tokens=8096,
            system=role.system_prompt,
            tools=role.tool_schemas,  # type: ignore[arg-type]
            messages=messages,
        )

        session.append(
            "llm_response",
            {
                "role": role.name,
                "turn": turn,
                "stop_reason": response.stop_reason,
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            },
        )

        # Collect all content blocks
        assistant_content = []
        tool_uses = []
        text_parts = []

        for block in response.content:
            assistant_content.append(block)
            if block.type == "tool_use":
                tool_uses.append(block)
            elif block.type == "text":
                text_parts.append(block.text)

        final_text = "\n".join(text_parts)

        if verbose and final_text:
            print(f"  [{role.name}] {final_text[:200]}")

        # No tool calls → sprint complete (completion contract)
        if not tool_uses:
            break

        # Append assistant turn to message history
        messages.append({"role": "assistant", "content": assistant_content})

        # Dispatch all tool calls and collect results
        tool_results = []
        for tool_use in tool_uses:
            tool_call_count += 1
            tool_name = tool_use.name
            tool_input = tool_use.input

            if verbose:
                args_preview = json.dumps(tool_input)[:120]
                print(f"  [tool] {tool_name}({args_preview})")

            session.append(
                "tool_call",
                {
                    "role": role.name,
                    "tool": tool_name,
                    "input_preview": json.dumps(tool_input)[:200],
                },
            )

            result = dispatch(tool_name, tool_input, cwd=work_dir)

            session.append(
                "tool_result",
                {"tool": tool_name, "output_preview": str(result)[:200]},
            )

            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": result,
                }
            )

        # Append all tool results in a single user turn
        messages.append({"role": "user", "content": tool_results})

    else:
        # Exhausted max_turns without a clean completion
        session.append(
            "sprint_turn_limit",
            {"role": role.name, "max_turns": role.max_turns},
        )
        if verbose:
            print(f"  [{role.name}] Warning: reached max_turns={role.max_turns}")

    return final_text, tool_call_count


# ---------------------------------------------------------------------------
# Planner helper
# ---------------------------------------------------------------------------

def run_planner(
    session: Session,
    work_dir: str,
    verbose: bool = False,
) -> SpecArtifact:
    """Run the Planner role and save the resulting spec to the session."""
    from harness.roles import PLANNER

    final_text, _ = run_turn(session, PLANNER, work_dir=work_dir, verbose=verbose)
    session.append("planner_complete", {"output_preview": final_text[:300]})

    # Parse JSON from the response
    spec = _parse_json_artifact(final_text, SpecArtifact)
    session.save_spec(spec)

    if verbose:
        print(f"\n[planner] Spec saved — {len(spec.features)} features")
        for f in spec.features:
            print(f"  [ ] {f.id}: {f.description}")

    return spec


# ---------------------------------------------------------------------------
# Generator + Evaluator loop
# ---------------------------------------------------------------------------

def run_generator_evaluator_loop(
    session: Session,
    work_dir: str,
    max_sprints: int = 10,
    verbose: bool = False,
) -> bool:
    """
    Run the Generator→Evaluator loop until all features pass or max_sprints reached.

    Returns True if all features completed successfully, False otherwise.
    """
    from harness.roles import EVALUATOR, GENERATOR

    for sprint_num in range(1, max_sprints + 1):
        spec = session.get_spec()
        if not spec:
            raise RuntimeError("No spec found — run Planner first")

        pending = spec.pending_features()
        if not pending:
            if verbose:
                print(f"\n[harness] All features complete after {sprint_num - 1} sprints")
            return True

        target_feature = pending[0]
        if verbose:
            print(f"\n[harness] Sprint {sprint_num}: implementing '{target_feature.id}'")

        # --- Generator sprint ---
        gen_summary, gen_tools = run_turn(
            session, GENERATOR, work_dir=work_dir, verbose=verbose
        )
        session.append(
            "sprint_complete",
            {
                "sprint": sprint_num,
                "feature_id": target_feature.id,
                "tool_calls": gen_tools,
                "summary_preview": gen_summary[:300],
            },
        )

        if verbose:
            print(f"  [generator] Sprint {sprint_num} done ({gen_tools} tool calls)")

        # --- Evaluator sprint ---
        eval_text, _ = run_turn(
            session,
            EVALUATOR,
            work_dir=work_dir,
            extra=gen_summary,
            verbose=verbose,
        )

        eval_artifact = _parse_json_artifact(eval_text, EvalArtifact)
        # Ensure sprint number is correct
        eval_artifact.sprint = sprint_num
        session.save_eval(eval_artifact)

        # Write memory entries from eval
        if eval_artifact.memory_entries:
            session.append_memory(eval_artifact.memory_entries)

        if verbose:
            print(
                f"  [evaluator] Sprint {sprint_num}: "
                f"{eval_artifact.verdict.value} (score={eval_artifact.score:.0%})"
            )

        # If eval passes, mark the feature done in the spec
        if eval_artifact.score >= EVALUATOR.pass_threshold:
            spec.mark_done(target_feature.id)
            session.save_spec(spec)
            session.append(
                "feature_done",
                {"feature_id": target_feature.id, "sprint": sprint_num},
            )
            if verbose:
                print(f"  [harness] Feature '{target_feature.id}' marked done")
        else:
            if verbose:
                print(
                    f"  [harness] Feature '{target_feature.id}' needs more work "
                    f"(score={eval_artifact.score:.0%} < threshold)"
                )

    if verbose:
        print(f"\n[harness] Reached max_sprints={max_sprints}")
    return False


# ---------------------------------------------------------------------------
# JSON artifact parsing helper
# ---------------------------------------------------------------------------

def _parse_json_artifact(text: str, model_class):
    """
    Extract a JSON object from Claude's response text and parse it into *model_class*.

    Claude sometimes wraps JSON in markdown code fences — we strip those.
    """
    import re

    # Strip markdown code fences if present
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        # Try to find a bare JSON object
        obj_match = re.search(r"\{.*\}", text, re.DOTALL)
        if obj_match:
            text = obj_match.group(0)

    try:
        data = json.loads(text)
        return model_class(**data)
    except Exception as exc:
        raise ValueError(
            f"Could not parse {model_class.__name__} from response.\n"
            f"Error: {exc}\n"
            f"Response text (first 500 chars):\n{text[:500]}"
        ) from exc
