"""Pydantic schemas for structured handoff artifacts between roles."""
from __future__ import annotations

from enum import Enum
from typing import List

from pydantic import BaseModel, Field


class FeatureStatus(str, Enum):
    pending = "pending"
    done = "done"


class Feature(BaseModel):
    id: str = Field(..., description="Short slug, e.g. 'auth-login'")
    description: str
    status: FeatureStatus = FeatureStatus.pending
    acceptance_criteria: List[str] = Field(default_factory=list)


class SpecArtifact(BaseModel):
    """Created by the Planner; read by Generator and Evaluator."""

    task: str = Field(..., description="Original user task verbatim")
    summary: str = Field(..., description="1–3 sentence description of the overall goal")
    features: List[Feature] = Field(default_factory=list)
    test_command: str = Field(
        default="",
        description="Shell command to run tests, if determinable from the task",
    )
    notes: str = Field(default="", description="Any constraints or context worth preserving")

    def pending_features(self) -> List[Feature]:
        return [f for f in self.features if f.status == FeatureStatus.pending]

    def done_features(self) -> List[Feature]:
        return [f for f in self.features if f.status == FeatureStatus.done]

    def mark_done(self, feature_id: str) -> None:
        for f in self.features:
            if f.id == feature_id:
                f.status = FeatureStatus.done
                return
        raise KeyError(f"Feature '{feature_id}' not found in spec")

    def to_markdown(self) -> str:
        lines = [
            f"# Spec: {self.task}",
            "",
            f"## Summary\n{self.summary}",
            "",
            "## Features",
        ]
        for f in self.features:
            checkbox = "[x]" if f.status == FeatureStatus.done else "[ ]"
            lines.append(f"- {checkbox} **{f.id}**: {f.description}")
            for ac in f.acceptance_criteria:
                lines.append(f"  - {ac}")
        if self.test_command:
            lines += ["", f"## Test Command\n```\n{self.test_command}\n```"]
        if self.notes:
            lines += ["", f"## Notes\n{self.notes}"]
        return "\n".join(lines)

    @classmethod
    def from_markdown(cls, text: str) -> "SpecArtifact":
        """Best-effort parse of the markdown representation back to a model."""
        import re

        task_match = re.search(r"^# Spec: (.+)$", text, re.MULTILINE)
        task = task_match.group(1).strip() if task_match else ""

        summary_match = re.search(r"## Summary\n(.+?)(?=\n##|\Z)", text, re.DOTALL)
        summary = summary_match.group(1).strip() if summary_match else ""

        features: List[Feature] = []
        for m in re.finditer(
            r"- \[( |x)\] \*\*(.+?)\*\*: (.+?)$", text, re.MULTILINE
        ):
            done_flag, fid, desc = m.group(1), m.group(2), m.group(3)
            status = FeatureStatus.done if done_flag == "x" else FeatureStatus.pending
            features.append(Feature(id=fid, description=desc.strip(), status=status))

        test_match = re.search(r"## Test Command\n```\n(.+?)\n```", text, re.DOTALL)
        test_command = test_match.group(1).strip() if test_match else ""

        notes_match = re.search(r"## Notes\n(.+?)(?=\n##|\Z)", text, re.DOTALL)
        notes = notes_match.group(1).strip() if notes_match else ""

        return cls(
            task=task,
            summary=summary,
            features=features,
            test_command=test_command,
            notes=notes,
        )


class EvalVerdict(str, Enum):
    pass_ = "pass"
    fail = "fail"


class EvalArtifact(BaseModel):
    """Created by the Evaluator; read by Generator for the next sprint."""

    sprint: int = Field(..., description="Sprint number this eval covers (1-based)")
    verdict: EvalVerdict
    score: float = Field(..., ge=0.0, le=1.0, description="0.0–1.0")
    passed_checks: List[str] = Field(default_factory=list)
    failed_checks: List[str] = Field(default_factory=list)
    observations: str = Field(default="", description="Evaluator prose notes")
    next_actions: List[str] = Field(
        default_factory=list,
        description="Concrete steps for the Generator to take in the next sprint",
    )
    memory_entries: List[str] = Field(
        default_factory=list,
        description="1–3 distilled bullets for memory.md (written by harness, not Generator)",
    )

    def to_markdown(self) -> str:
        lines = [
            f"# Eval: Sprint {self.sprint}",
            "",
            f"**Verdict:** {self.verdict.value}  **Score:** {self.score:.0%}",
            "",
        ]
        if self.passed_checks:
            lines.append("## Passed")
            for c in self.passed_checks:
                lines.append(f"- {c}")
            lines.append("")
        if self.failed_checks:
            lines.append("## Failed")
            for c in self.failed_checks:
                lines.append(f"- {c}")
            lines.append("")
        if self.observations:
            lines.append(f"## Observations\n{self.observations}\n")
        if self.next_actions:
            lines.append("## Next Actions")
            for a in self.next_actions:
                lines.append(f"- {a}")
        return "\n".join(lines)
