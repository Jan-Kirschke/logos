"""Auditierbare, lokale Incentives für evidenzbasierte Wissensarbeit."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

RewardStatus = Literal["preview", "eligible", "settled", "held", "reversed"]


class ResearchRewardTask(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    key: str
    priority: float = Field(ge=0.0, le=1.0)
    reason: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("key", "reason")
    @classmethod
    def _task_text_required(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("reward task fields must not be empty")
        return value.strip()


class ContributionEvent(BaseModel):
    """Immutable reference to a contribution; it does not assert truth."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = ""
    contributor_id: str
    candidate_id: str
    evidence_ids: list[str] = Field(min_length=1)
    independence_keys: list[str] = Field(default_factory=list)
    batch_id: str | None = None
    assertion_ids: list[str] = Field(default_factory=list)
    source_version: str | None = None
    result_version: str | None = None
    context_id: str | None = None
    context_gap_ids: list[str] = Field(default_factory=list)
    origin: Literal["research", "review", "import", "migration", "system"] = "research"
    agent_id: str | None = None
    synthetic: StrictBool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("contributor_id", "candidate_id")
    @classmethod
    def _required_ids(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("contribution identifiers must not be empty")
        return value.strip()

    @field_validator("created_at")
    @classmethod
    def _aware_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("created_at must include a timezone")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _validate_references_and_id(self) -> ContributionEvent:
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("evidence_ids must be unique")
        if len(self.independence_keys) != len(set(self.independence_keys)):
            raise ValueError("independence_keys must be unique")
        if len(self.context_gap_ids) != len(set(self.context_gap_ids)):
            raise ValueError("context_gap_ids must be unique")
        if self.context_gap_ids and self.context_id is None:
            raise ValueError("context gaps require a context_id")
        if self.agent_id is not None and self.agent_id == self.contributor_id:
            raise ValueError("contributor and agent must not self-reward each other")
        identity = {
            "contributor_id": self.contributor_id,
            "candidate_id": self.candidate_id,
            "evidence_ids": sorted(self.evidence_ids),
            "batch_id": self.batch_id,
            "assertion_ids": sorted(self.assertion_ids),
            "origin": self.origin,
        }
        expected = "contribution_" + hashlib.sha256(
            json.dumps(identity, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:24]
        if self.id and self.id != expected:
            raise ValueError("ContributionEvent.id does not match its content")
        object.__setattr__(self, "id", expected)
        return self

    @property
    def dedupe_key(self) -> str:
        return "\x1f".join(
            (self.candidate_id, *sorted(self.evidence_ids), self.batch_id or "")
        )


class RewardFactor(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: Literal[
        "novelty",
        "source_quality",
        "independence",
        "conflict_resolution",
        "reuse",
        "stability",
    ]
    value: float = Field(ge=0.0, le=1.0)
    weight: float = Field(ge=0.0, le=1.0)
    reason: str

    @field_validator("reason")
    @classmethod
    def _reason_required(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("reward factor reason must not be empty")
        return value.strip()


class RewardSettlement(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = ""
    event_id: str
    status: RewardStatus
    policy_version: str
    factors: list[RewardFactor] = Field(default_factory=list)
    score: float = Field(ge=0.0, le=1.0)
    reason: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    settled_at: datetime | None = None

    @field_validator("event_id", "policy_version", "reason")
    @classmethod
    def _required_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("settlement audit fields must not be empty")
        return value.strip()

    @field_validator("created_at", "settled_at")
    @classmethod
    def _timestamps_are_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("settlement timestamps must include a timezone")
        return value.astimezone(UTC) if value is not None else None

    @model_validator(mode="after")
    def _assign_stable_id(self) -> RewardSettlement:
        if self.status == "settled" and self.settled_at is None:
            raise ValueError("settled rewards require settled_at")
        if self.status != "settled" and self.settled_at is not None:
            raise ValueError("only settled rewards may have settled_at")
        expected = "settlement_" + hashlib.sha256(
            f"{self.event_id}\x1f{self.policy_version}".encode()
        ).hexdigest()[:24]
        if self.id and self.id != expected:
            raise ValueError("RewardSettlement.id does not match event and policy")
        object.__setattr__(self, "id", expected)
        return self


class RewardPolicy:
    """Calculate contribution value without changing epistemic truth."""

    policy_version = "reward-policy-v1"
    weights = {
        "novelty": 0.20,
        "source_quality": 0.25,
        "independence": 0.20,
        "conflict_resolution": 0.15,
        "reuse": 0.10,
        "stability": 0.10,
    }

    def evaluate(
        self,
        event: ContributionEvent,
        *,
        promoted: bool,
        novel: bool,
        source_quality: float,
        independent: bool,
        conflict_resolved: bool = False,
        reused: bool = False,
        stable: bool = False,
        duplicate: bool = False,
        withdrawn: bool = False,
    ) -> RewardSettlement:
        factors = [
            RewardFactor(
                name="novelty",
                value=1.0 if novel else 0.0,
                weight=self.weights["novelty"],
                reason="neue Aussage/Entität" if novel else "bereits bekannte Aussage",
            ),
            RewardFactor(
                name="source_quality",
                value=max(0.0, min(1.0, source_quality)),
                weight=self.weights["source_quality"],
                reason="qualifizierte Quellenmetadaten" if source_quality > 0 else "keine qualifizierte Quelle",
            ),
            RewardFactor(
                name="independence",
                value=1.0 if independent else 0.0,
                weight=self.weights["independence"],
                reason="unabhängige Ursprünge" if independent else "Abhängigkeit oder unbekannter Ursprung",
            ),
            RewardFactor(
                name="conflict_resolution",
                value=1.0 if conflict_resolved else 0.0,
                weight=self.weights["conflict_resolution"],
                reason="Konflikt geprüft" if conflict_resolved else "kein Konfliktlösungsbeitrag",
            ),
            RewardFactor(
                name="reuse",
                value=1.0 if reused else 0.0,
                weight=self.weights["reuse"],
                reason="im Folgezyklus wiederverwendet" if reused else "noch nicht wiederverwendet",
            ),
            RewardFactor(
                name="stability",
                value=1.0 if stable else 0.0,
                weight=self.weights["stability"],
                reason="Stabilitätsprüfung bestanden" if stable else "Stabilitätsprüfung ausstehend",
            ),
        ]
        score = round(sum(item.value * item.weight for item in factors), 3)
        if duplicate or event.synthetic or withdrawn:
            status: RewardStatus = "reversed" if withdrawn else "held"
            reason = "Reward wegen Duplikat, synthetischer Evidenz oder Rücknahme blockiert."
        elif not promoted:
            status = "held"
            reason = "Kandidat ist noch nicht veröffentlicht; kein settled Qualitätsreward."
        elif stable and score >= 0.5:
            status = "settled"
            reason = "Beitrag erfüllt die versionierte Reward-Policy."
        else:
            status = "eligible"
            reason = "Beitrag ist eligible; Stabilitäts- oder Qualitätsbedingung steht aus."
        return RewardSettlement(
            event_id=event.id,
            status=status,
            policy_version=self.policy_version,
            factors=factors,
            score=score,
            reason=reason,
            settled_at=datetime.now(UTC) if status == "settled" else None,
        )


class RewardLedger:
    """Small local append/replace ledger with idempotent event keys."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.events_path = root / "contribution-events.yaml"
        self.settlements_path = root / "reward-settlements.yaml"
        self.tasks_path = root / "research-reward-tasks.yaml"

    def _read(self, path: Path, model: type[BaseModel]) -> list[BaseModel]:
        if not path.exists():
            return []
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
        if not isinstance(data, list):
            raise ValueError(f"{path}: expected a YAML list")
        return [model.model_validate(item) for item in data]

    def _write(self, path: Path, records: list[BaseModel]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(
            yaml.safe_dump(
                [record.model_dump(mode="json") for record in records],
                sort_keys=False,
                allow_unicode=True,
            ),
            encoding="utf-8",
        )
        temporary.replace(path)

    def events(self) -> list[ContributionEvent]:
        return [item for item in self._read(self.events_path, ContributionEvent)]

    def settlements(self) -> list[RewardSettlement]:
        return [item for item in self._read(self.settlements_path, RewardSettlement)]

    def research_tasks(self) -> list[ResearchRewardTask]:
        return [item for item in self._read(self.tasks_path, ResearchRewardTask)]

    def add_research_task(self, task: ResearchRewardTask) -> ResearchRewardTask:
        tasks = self.research_tasks()
        if any(existing.key == task.key for existing in tasks):
            return next(existing for existing in tasks if existing.key == task.key)
        tasks.append(task)
        self._write(self.tasks_path, tasks)
        return task

    def submit(
        self, event: ContributionEvent, *, context_workspace: object | None = None
    ) -> ContributionEvent:
        if context_workspace is not None:
            context_id = getattr(context_workspace, "id", None)
            if not isinstance(context_id, str) or not context_id:
                raise ValueError("context workspace requires an id")
            if event.context_id is not None and event.context_id != context_id:
                raise ValueError("contribution context_id does not match the workspace")
            event = ContributionEvent.model_validate({
                **event.model_dump(mode="python"),
                "context_id": context_id,
                "context_gap_ids": [gap.id for gap in context_workspace.gaps],
            })
        events = self.events()
        for index, existing in enumerate(events):
            if existing.id == event.id:
                if existing.context_id is not None and event.context_id not in {
                    None, existing.context_id
                }:
                    raise ValueError("contribution is already linked to another context")
                if event.context_id is None:
                    return existing
                if existing.context_id == event.context_id and set(event.context_gap_ids) <= set(
                    existing.context_gap_ids
                ):
                    return existing
                linked = ContributionEvent.model_validate({
                    **existing.model_dump(mode="python"),
                    "context_id": event.context_id,
                    "context_gap_ids": sorted(set(existing.context_gap_ids) | set(event.context_gap_ids)),
                })
                events[index] = linked
                self._write(self.events_path, events)
                return linked
            if existing.dedupe_key == event.dedupe_key:
                raise ValueError("duplicate contribution for candidate and evidence")
        events.append(event)
        self._write(self.events_path, events)
        return event

    def preview(self, settlement: RewardSettlement) -> RewardSettlement:
        return settlement

    def settle(self, settlement: RewardSettlement) -> RewardSettlement:
        settlements = self.settlements()
        for existing in settlements:
            if existing.id == settlement.id:
                if existing.status == "settled" and settlement.status != "settled":
                    raise ValueError("settled reward cannot move backwards")
                return existing
        settlements.append(settlement)
        self._write(self.settlements_path, settlements)
        return settlement

    def reverse(self, event_id: str, *, reason: str) -> RewardSettlement:
        existing = next((item for item in self.settlements() if item.event_id == event_id), None)
        if existing is None:
            raise ValueError(f"no settlement exists for contribution {event_id}")
        reversed_settlement = RewardSettlement(
            id="",
            event_id=existing.event_id,
            status="reversed",
            policy_version=existing.policy_version,
            factors=existing.factors,
            score=existing.score,
            reason=reason,
        )
        settlements = [item for item in self.settlements() if item.id != existing.id]
        settlements.append(reversed_settlement)
        self._write(self.settlements_path, settlements)
        return reversed_settlement

    def validate_references(
        self,
        event: ContributionEvent,
        *,
        candidate_ids: set[str],
        evidence_ids: set[str],
        batch_ids: set[str] | None = None,
        assertion_ids: set[str] | None = None,
    ) -> None:
        if event.candidate_id not in candidate_ids:
            raise ValueError(f"unknown candidate reference: {event.candidate_id}")
        if not set(event.evidence_ids) <= evidence_ids:
            raise ValueError("event references unknown evidence")
        if event.batch_id is not None and batch_ids is not None and event.batch_id not in batch_ids:
            raise ValueError("event references unknown decision batch")
        if assertion_ids is not None and not set(event.assertion_ids) <= assertion_ids:
            raise ValueError("event references unknown assertion")
