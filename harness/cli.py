"""
CLI entry point.

Usage:
    python -m harness run "<task>"              # start a new session
    python -m harness run "<task>" --dir /path  # run in a specific working directory
    python -m harness resume <session-id>       # resume an existing session
    python -m harness inspect <session-id>      # show session summary
    python -m harness list                      # list all sessions
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from harness.harness import run_generator_evaluator_loop, run_planner
from harness.session import Session


def cmd_run(args: argparse.Namespace) -> None:
    task = args.task
    work_dir = str(Path(args.dir).resolve()) if args.dir else str(Path.cwd())

    print(f"[harness] Starting new session")
    print(f"[harness] Task: {task}")
    print(f"[harness] Working directory: {work_dir}")

    session = Session.create(task)
    print(f"[harness] Session ID: {session.session_id}")
    print(f"[harness] Session directory: {session.directory}")
    print()

    # 1 — Planner
    print("[harness] Phase 1: Planning...")
    try:
        spec = run_planner(session, work_dir=work_dir, verbose=not args.quiet)
    except Exception as exc:
        print(f"[harness] Planner failed: {exc}", file=sys.stderr)
        session.close()
        sys.exit(1)

    print(f"\n[harness] Spec created — {len(spec.features)} features:")
    for f in spec.features:
        status = "[x]" if f.status.value == "done" else "[ ]"
        print(f"  {status} {f.id}: {f.description}")
    print()

    # 2 — Generator / Evaluator loop
    print("[harness] Phase 2: Generator → Evaluator loop...")
    try:
        success = run_generator_evaluator_loop(
            session,
            work_dir=work_dir,
            max_sprints=args.max_sprints,
            verbose=not args.quiet,
        )
    except Exception as exc:
        print(f"[harness] Loop error: {exc}", file=sys.stderr)
        session.close()
        sys.exit(1)

    session.close()

    if success:
        print("\n[harness] Task complete — all features implemented.")
    else:
        spec = session.get_spec()
        pending = spec.pending_features() if spec else []
        print(
            f"\n[harness] Session ended with {len(pending)} pending feature(s).",
            file=sys.stderr,
        )
        if pending:
            print("  Pending:", ", ".join(f.id for f in pending), file=sys.stderr)
        print(
            f"  Resume with: python -m harness resume {session.session_id}",
            file=sys.stderr,
        )
        sys.exit(1)


def cmd_resume(args: argparse.Namespace) -> None:
    work_dir = str(Path(args.dir).resolve()) if args.dir else str(Path.cwd())

    try:
        session = Session.resume(args.session_id)
    except FileNotFoundError as exc:
        print(f"[harness] {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"[harness] Resuming session {session.session_id}")
    print(f"[harness] Working directory: {work_dir}")
    print()

    spec = session.get_spec()
    if not spec:
        print("[harness] No spec found — re-running planner...")
        task_events = session.get_events("session_start")
        task = task_events[0]["data"].get("task", "") if task_events else ""
        if not task:
            print("[harness] No task found in session", file=sys.stderr)
            sys.exit(1)
        run_planner(session, work_dir=work_dir, verbose=not args.quiet)
        spec = session.get_spec()

    pending = spec.pending_features() if spec else []
    print(f"[harness] {len(pending)} pending feature(s):")
    for f in pending:
        print(f"  [ ] {f.id}: {f.description}")
    print()

    try:
        success = run_generator_evaluator_loop(
            session,
            work_dir=work_dir,
            max_sprints=args.max_sprints,
            verbose=not args.quiet,
        )
    except Exception as exc:
        print(f"[harness] Loop error: {exc}", file=sys.stderr)
        session.close()
        sys.exit(1)

    session.close()

    if success:
        print("\n[harness] Task complete.")
    else:
        print(
            f"\n[harness] Session ended with pending features. "
            f"Resume with: python -m harness resume {session.session_id}",
            file=sys.stderr,
        )
        sys.exit(1)


def cmd_inspect(args: argparse.Namespace) -> None:
    try:
        session = Session.resume(args.session_id)
    except FileNotFoundError as exc:
        print(f"[harness] {exc}", file=sys.stderr)
        sys.exit(1)

    print(session.summary())

    spec = session.get_spec()
    if spec:
        print("\n--- spec.md ---")
        print(spec.to_markdown())

    memory = session.get_memory()
    if memory.strip():
        print("\n--- memory.md ---")
        print(memory)

    events = session.get_events()
    print(f"\n--- event log ({len(events)} events) ---")
    for e in events:
        print(f"  {e['ts'][:19]}  {e['event_type']:20s}  {str(e['data'])[:80]}")

    session.close()


def cmd_list(args: argparse.Namespace) -> None:
    sessions = Session.list_sessions()
    if not sessions:
        print("No sessions found.")
        return
    print(f"{'ID':<12} {'Task'}")
    print("-" * 60)
    for s in sessions:
        task_preview = s["task"][:46] if s["task"] else "(no task)"
        print(f"{s['session_id']:<12} {task_preview}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="harness",
        description="Three-role coding agent harness (Planner -> Generator <-> Evaluator)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # harness run
    p_run = sub.add_parser("run", help="Start a new session")
    p_run.add_argument("task", help="Task description in quotes")
    p_run.add_argument("--dir", default=None, help="Working directory (default: cwd)")
    p_run.add_argument("--max-sprints", type=int, default=10)
    p_run.add_argument("--quiet", action="store_true", help="Suppress verbose output")
    p_run.set_defaults(func=cmd_run)

    # harness resume
    p_resume = sub.add_parser("resume", help="Resume an existing session")
    p_resume.add_argument("session_id", help="Session ID to resume")
    p_resume.add_argument("--dir", default=None, help="Working directory (default: cwd)")
    p_resume.add_argument("--max-sprints", type=int, default=10)
    p_resume.add_argument("--quiet", action="store_true")
    p_resume.set_defaults(func=cmd_resume)

    # harness inspect
    p_inspect = sub.add_parser("inspect", help="Inspect a session")
    p_inspect.add_argument("session_id", help="Session ID to inspect")
    p_inspect.set_defaults(func=cmd_inspect)

    # harness list
    p_list = sub.add_parser("list", help="List all sessions")
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
