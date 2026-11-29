"""Trace / Verdict / Answer Pydantic types. See DOCS.md 2.5.2."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from m3.query import TruthStatus

StepName = Literal[
    "parse",
    "ground",
    "clingo",
    "lnn",
    "reconcile",
    "investigate",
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
    context_id: str | None = None
    workspace_status: Literal["open", "answered", "blocked", "archived"] | None = None
    events: list[TraceEvent] = Field(default_factory=list)
    premise_statuses: list[dict[str, str]] | None = None
    open_gaps: list[dict[str, str]] | None = None


# ---- The reconciler's verdict surface ------------------------------------

class Verdict(BaseModel):
    """Final answer + reasoning surfaces for an ask() call."""
    model_config = ConfigDict(extra="forbid")

    holds: bool | None      # None means unknown, conflicted, or ungrounded.
    truth_status: TruthStatus | None = None
    origin: dict[str, Any] = Field(default_factory=dict)
    clingo_verdict: bool | None
    clingo_reason: str | None
    lnn_consistency: float | None
    lnn_uncertainty: float | None
    flag: Literal["agreement", "disagreement", "ungrounded", "uncertain"]
    human_answer: str
    context_id: str | None = None
    workspace_status: Literal["open", "answered", "blocked", "archived"] | None = None
    premise_statuses: list[dict[str, str]] | None = None
    open_gaps: list[dict[str, str]] | None = None


class Answer(BaseModel):
    """Top-level reply: question + verdict + full trace."""
    model_config = ConfigDict(extra="forbid")

    question: str
    parsed_predicate: str | None
    parsed_entity: str | None
    verdict: Verdict
    trace: Trace
    context_id: str | None = None
    workspace_status: Literal["open", "answered", "blocked", "archived"] | None = None
    premise_statuses: list[dict[str, str]] | None = None
    open_gaps: list[dict[str, str]] | None = None
