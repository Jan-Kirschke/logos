"""Structured trace + Answer types for the orchestrator.

Each ask() call produces a Trace with one event per pipeline step. The
final Answer holds the user-facing verdict plus the full Trace, so the
caller (CLI, MCP, UI) can either show the conclusion or drill into the
reasoning. This is the audit trail that distinguishes a verified
defeasible inference from an LLM hallucination.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


StepName = Literal[
    "parse",
    "ground",
    "clingo",
    "lnn",
    "reconcile",
    "abort",
]


class TraceEvent(BaseModel):
    """One step of the pipeline."""
    model_config = ConfigDict(extra="forbid")

    step: StepName
    summary: str            # one-line human-readable
    detail: dict[str, Any] = Field(default_factory=dict)
    duration_ms: float = 0.0
    ok: bool = True


class Trace(BaseModel):
    """All events for one ask() call."""
    model_config = ConfigDict(extra="forbid")

    question: str
    events: list[TraceEvent] = Field(default_factory=list)


# ---- The reconciler's verdict surface ------------------------------------

class Verdict(BaseModel):
    """Final answer + reasoning surfaces for an ask() call."""
    model_config = ConfigDict(extra="forbid")

    holds: bool | None      # None means "could not decide" (ungrounded, etc.)
    clingo_verdict: bool | None
    clingo_reason: str | None
    lnn_consistency: float | None
    lnn_uncertainty: float | None
    flag: Literal["agreement", "disagreement", "ungrounded", "uncertain"]
    human_answer: str


class Answer(BaseModel):
    """Top-level reply: question + verdict + full trace."""
    model_config = ConfigDict(extra="forbid")

    question: str
    parsed_predicate: str | None
    parsed_entity: str | None
    verdict: Verdict
    trace: Trace
