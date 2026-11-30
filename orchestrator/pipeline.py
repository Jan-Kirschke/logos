"""Self-checking pipeline: parse -> ground -> clingo -> lnn -> reconcile -> Answer.
See DOCS.md 2.5.4. Reconciler thresholds in this module's constants.
"""

from __future__ import annotations

import functools
import time
from datetime import UTC, datetime
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from lnn.lir_parser import parse_to_lir
from m1.grounder import Grounder, GrounderConfig, default_grounder
from m1.ir import GroundedTerm
from m3 import tools as kg_tools
from m3.loader import load_kg
from m3.query import StructuredQuery
from m3.schema import AssertionCondition, AssertionValue, DatePoint, normalize_alias

from . import context_workspace as context_workspace_module
from .context_workspace import (
    LOCATION_RELATION_ID,
    ContextScope,
    ContextWorkspace,
    RuleDerivation,
)
from .question import candidate_question_splits, parse_question
from .trace import Answer, ContextAnswer, Trace, TraceEvent, Verdict

_ASSERTION_VALUE_ADAPTER = TypeAdapter(AssertionValue)

# --------------------------------------------------------------------------
# Lazy-initialised resources
# --------------------------------------------------------------------------

def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


# LNN imports are lazy so the orchestrator runs without the `lnn` extra
# installed (no torch/ncps). _trained_lnn() returns None in that case.
_LNN_AVAILABLE: bool | None = None


@functools.lru_cache(maxsize=1)
def _trained_lnn():
    """Train (and cache) the LNN. Returns None if the `lnn` extra is absent."""
    global _LNN_AVAILABLE
    try:
        from lnn.train import TrainingUnavailable
        from lnn.train import train as train_lnn
    except ImportError:
        _LNN_AVAILABLE = False
        return None
    _LNN_AVAILABLE = True
    try:
        model, _ds, _samples, _outcome = train_lnn(_project_root())
    except TrainingUnavailable:
        _LNN_AVAILABLE = False
        return None
    return model


def _lnn_predict(model, entity_id: str, asp_predicate: str):
    """Lazy-import wrapper for lnn.inference.predict."""
    from lnn.inference import predict as fn
    return fn(_project_root(), model, entity_id, asp_predicate)


# --------------------------------------------------------------------------
# Reconciler
# --------------------------------------------------------------------------

# Reconciler thresholds. Tune here; behaviour documented in DOCS.md 2.5.3.
LNN_CONFIDENT_HIGH = 0.7
LNN_CONFIDENT_LOW = 0.3
LNN_HIGH_UNCERTAINTY = 0.1


def _reconcile(
    clingo_holds: bool,
    p_consistent: float,
    sigma: float,
) -> tuple[str, str]:
    """Return (flag, human-readable assessment)."""
    lnn_says_consistent = p_consistent >= 0.5
    if sigma >= LNN_HIGH_UNCERTAINTY:
        return (
            "uncertain",
            f"LNN's consistency check has high uncertainty (sigma={sigma:.3f}); "
            f"the symbolic verdict stands but is not corroborated.",
        )
    if clingo_holds == lnn_says_consistent:
        if p_consistent >= LNN_CONFIDENT_HIGH or p_consistent <= LNN_CONFIDENT_LOW:
            strength = "strong"
        else:
            strength = "moderate"
        return (
            "agreement",
            f"LNN agrees with the symbolic verdict ({strength} signal; "
            f"P(consistent)={p_consistent:.3f}, sigma={sigma:.3f}).",
        )
    return (
        "disagreement",
        f"LNN disagrees with the symbolic verdict (P(consistent)="
        f"{p_consistent:.3f}, sigma={sigma:.3f}). Symbolic verdict still "
        f"governs but the premise is structurally suspect -- review.",
    )


def _combine_query_results(direct: dict, symbolic: dict) -> dict:
    """Merge direct evidence and rule inference without overriding scoped unknowns."""
    direct_status = direct.get("truth_status", "unknown")
    symbolic_status = symbolic.get("truth_status", "unknown")
    opposite = {direct_status, symbolic_status} == {"confirmed", "refuted"}
    if "conflicted" in {direct_status, symbolic_status} or opposite:
        status = "conflicted"
        reason = "Direct assertions and symbolic support are conflicting or unresolved."
    elif direct_status in {"confirmed", "refuted"}:
        status = direct_status
        reason = direct.get("reason", "Direct assertion support exists.")
    elif symbolic_status in {"confirmed", "refuted"} and not direct.get("scoped_assertions"):
        status = symbolic_status
        reason = symbolic.get("reason", "Symbolic support exists.")
    else:
        status = "unknown"
        reason = direct.get("reason") or symbolic.get("reason", "No applicable support exists.")
    holds = True if status == "confirmed" else False if status == "refuted" else None
    return {
        "truth_status": status,
        "holds": holds,
        "reason": reason,
        "origin": {"direct": direct, "symbolic": symbolic.get("origin", {})},
    }


# --------------------------------------------------------------------------
# Orchestrator
# --------------------------------------------------------------------------

class Orchestrator:
    """Holds the per-process resources and exposes ask()."""

    def __init__(self, grounder: Grounder | None = None) -> None:
        self._grounder = grounder or default_grounder()
        self._kg = load_kg(_project_root())
        self.is_investigating = False

    def _parse_question_surfaces(
        self, question: str, trace: Trace
    ) -> tuple[str, str] | None:
        t0 = time.perf_counter()
        if not question.strip():
            elapsed = (time.perf_counter() - t0) * 1000
            trace.events.append(
                TraceEvent(
                    step="abort",
                    summary="failed to extract logical components from question",
                    detail={"lir": None},
                    duration_ms=elapsed,
                    ok=False,
                )
            )
            return None

        lir_node = parse_to_lir(question)
        ent_surf = None
        pred_surf = None

        def traverse(n):
            nonlocal ent_surf, pred_surf
            if n.kind == "atom" or n.kind == "relation":
                if n.args:
                    concrete_args = [a for a in n.args if len(a) > 1]
                    if concrete_args:
                        ent_surf = concrete_args[0]
                if n.name and n.name not in ("penguin", "bird", "mammal", "animal"):
                    pred_surf = n.name
            if n.operands:
                for op in n.operands:
                    traverse(op)

        traverse(lir_node)

        # Fallback to regex parser if extraction fails or returns raw sentence
        if not ent_surf or not pred_surf or ent_surf == question.lower().replace(" ", "_"):
            parsed_reg = parse_question(question)
            if parsed_reg:
                ent_surf = parsed_reg.entity_surface
                pred_surf = parsed_reg.predicate_surface

        elapsed = (time.perf_counter() - t0) * 1000

        if not ent_surf or not pred_surf:
            trace.events.append(
                TraceEvent(
                    step="abort",
                    summary="failed to extract logical components from question",
                    detail={"lir": lir_node.model_dump()},
                    duration_ms=elapsed,
                    ok=False,
                )
            )
            return None

        trace.events.append(
            TraceEvent(
                step="parse",
                summary=f"parsed as predicate={pred_surf!r}, entity={ent_surf!r}",
                detail={
                    "predicate_surface": pred_surf,
                    "entity_surface": ent_surf,
                    "lir": lir_node.model_dump(),
                },
                duration_ms=elapsed,
            )
        )
        return ent_surf, pred_surf

    def _ground_pair(
        self,
        ent_surf: str,
        pred_surf: str,
        *,
        context_workspace: ContextWorkspace | None = None,
    ) -> tuple[GroundedTerm, GroundedTerm]:
        if context_workspace is None:
            ent_term = self._grounder.ground(
                ent_surf, GrounderConfig(node_type_filter="entity")
            )
            pred_term = self._grounder.ground(
                pred_surf,
                context=[ent_term],
            )
        else:
            ent_term = self._grounder.ground(
                ent_surf,
                GrounderConfig(node_type_filter="entity"),
                context_workspace=context_workspace,
            )
            pred_term = self._grounder.ground(
                pred_surf,
                context=[ent_term],
                context_workspace=context_workspace,
            )
        return ent_term, pred_term

    def _ground_surfaces(
        self,
        ent_surf: str,
        pred_surf: str,
        trace: Trace,
        *,
        context_workspace: ContextWorkspace | None = None,
        question: str | None = None,
    ) -> tuple[GroundedTerm, GroundedTerm]:
        t0 = time.perf_counter()
        ent_term, pred_term = self._ground_pair(
            ent_surf, pred_surf, context_workspace=context_workspace
        )
        disambiguated_from: dict[str, str] | None = None
        initial_exact = (
            ent_term.is_grounded
            and pred_term.is_grounded
            and ent_term.confidence >= 1.0
            and pred_term.confidence >= 1.0
        )
        if not initial_exact and question:
            alt_matches: list[tuple[GroundedTerm, GroundedTerm, str, str]] = []
            exact_alt_matches: list[tuple[GroundedTerm, GroundedTerm, str, str]] = []
            for alt in candidate_question_splits(question):
                if alt.entity_surface == ent_surf and alt.predicate_surface == pred_surf:
                    continue
                alt_ent, alt_pred = self._ground_pair(
                    alt.entity_surface,
                    alt.predicate_surface,
                    context_workspace=context_workspace,
                )
                if alt_ent.is_grounded and alt_pred.is_grounded:
                    entry = (alt_ent, alt_pred, alt.entity_surface, alt.predicate_surface)
                    alt_matches.append(entry)
                    if alt_ent.confidence >= 1.0 and alt_pred.confidence >= 1.0:
                        exact_alt_matches.append(entry)
            chosen: tuple[GroundedTerm, GroundedTerm, str, str] | None = None
            if len(exact_alt_matches) == 1:
                chosen = exact_alt_matches[0]
            elif (not ent_term.is_grounded or not pred_term.is_grounded) and len(alt_matches) == 1:
                chosen = alt_matches[0]
            if chosen is not None:
                ent_term, pred_term, chosen_ent, chosen_pred = chosen
                disambiguated_from = {
                    "original_entity_surface": ent_surf,
                    "original_predicate_surface": pred_surf,
                    "resolved_entity_surface": chosen_ent,
                    "resolved_predicate_surface": chosen_pred,
                }
        elapsed = (time.perf_counter() - t0) * 1000

        ground_detail = {
            "entity": ent_term.model_dump(),
            "predicate": pred_term.model_dump(),
            "graph_evidence": [e.model_dump() for e in pred_term.graph_evidence],
            "remaining_candidates": [c.model_dump() for c in pred_term.candidates],
        }
        if disambiguated_from is not None:
            ground_detail["split_disambiguation"] = disambiguated_from
        if not ent_term.is_grounded or not pred_term.is_grounded:
            trace.events.append(
                TraceEvent(
                    step="ground",
                    summary="failed to ground at least one term",
                    detail=ground_detail,
                    duration_ms=elapsed,
                    ok=False,
                )
            )
        else:
            trace.events.append(
                TraceEvent(
                    step="ground",
                    summary=f"grounded to entity={ent_term.symbol_id}, predicate={pred_term.symbol_id}",
                    detail=ground_detail,
                    duration_ms=elapsed,
                )
            )
        return ent_term, pred_term

    def _relation_id_for(
        self, pred_symbol_id: str | None, asp_predicate: str
    ) -> str | None:
        if pred_symbol_id in self._kg.properties:
            return pred_symbol_id
        if asp_predicate in self._kg.properties:
            return asp_predicate
        return None

    def _build_structured_query(
        self,
        subject: str,
        predicate: str,
        *,
        object_value: dict | AssertionValue | None = None,
        conditions: list[dict | AssertionCondition] | None = None,
        known_at: str | datetime | None = None,
        valid_at: dict | DatePoint | None = None,
        context_id: str | None = None,
    ) -> StructuredQuery:
        value = (
            _ASSERTION_VALUE_ADAPTER.validate_python(object_value)
            if object_value is not None
            else None
        )
        parsed_conditions = [
            item
            if isinstance(item, AssertionCondition)
            else AssertionCondition.model_validate(item)
            for item in conditions or []
        ]
        parsed_known_at = (
            datetime.fromisoformat(known_at.replace("Z", "+00:00"))
            if isinstance(known_at, str)
            else known_at
        )
        parsed_valid_at = (
            valid_at
            if isinstance(valid_at, DatePoint)
            else DatePoint.model_validate(valid_at)
            if valid_at is not None
            else None
        )
        return StructuredQuery(
            subject=subject,
            predicate=predicate,
            object=value,
            conditions=parsed_conditions,
            known_at=parsed_known_at,
            valid_at=parsed_valid_at,
            context_id=context_id,
        )

    def _evaluate_grounded(
        self,
        *,
        question: str,
        trace: Trace,
        ent_term: GroundedTerm,
        pred_term: GroundedTerm,
        asp_predicate: str,
        relation_id: str | None,
        run_lnn: bool,
        investigate: bool,
        structured_query: bool,
        object_value: dict | None,
        conditions: list[dict] | None,
        known_at: str | None,
        valid_at: dict | None,
        context_id: str | None,
        symbolic_override: dict | None = None,
    ) -> Answer:
        direct_requested = structured_query or any(
            value is not None for value in (object_value, conditions, known_at, valid_at, context_id)
        )
        t0 = time.perf_counter()
        if symbolic_override is not None:
            clingo_result = symbolic_override
        else:
            direct_result = None
            if relation_id is not None:
                direct_result = kg_tools.query_assertions(
                    subject=ent_term.symbol_id,
                    predicate=relation_id,
                    object_value=object_value,
                    conditions=conditions,
                    known_at=known_at,
                    valid_at=valid_at,
                    context_id=context_id,
                )
            if direct_requested:
                clingo_result = (
                    direct_result
                    if direct_result is not None
                    else {
                        "error": "structured queries require a grounded relation type",
                        "truth_status": "unknown",
                        "holds": None,
                    }
                )
            else:
                symbolic_result = kg_tools.query(asp_predicate, entity=ent_term.symbol_id)
                clingo_result = (
                    _combine_query_results(direct_result, symbolic_result)
                    if direct_result is not None and "error" not in direct_result
                    else symbolic_result
                )
        elapsed = (time.perf_counter() - t0) * 1000

        clingo_holds: bool | None = None
        clingo_reason: str | None = None
        truth_status = clingo_result.get("truth_status")
        if "error" in clingo_result:
            trace.events.append(
                TraceEvent(
                    step="clingo",
                    summary=clingo_result["error"],
                    detail=clingo_result,
                    duration_ms=elapsed,
                    ok=False,
                )
            )
            return self._query_error_answer(
                question, trace, clingo_result["error"],
                ent_term.symbol_id, pred_term.symbol_id,
            )

        clingo_holds = clingo_result.get("holds")
        clingo_reason = clingo_result.get("reason")
        trace.events.append(
            TraceEvent(
                step="clingo",
                summary=(
                    f"{asp_predicate}({ent_term.symbol_id}) -> "
                    f"{truth_status}, holds={clingo_holds}"
                ),
                detail=clingo_result,
                duration_ms=elapsed,
            )
        )

        p_consistent: float | None = None
        sigma: float | None = None
        if run_lnn:
            t0 = time.perf_counter()
            model = _trained_lnn()
            if model is None:
                trace.events.append(
                    TraceEvent(
                        step="lnn",
                        summary="LNN extra not installed; running in symbolic-only mode",
                        ok=True,
                    )
                )
            else:
                try:
                    p_consistent, sigma = _lnn_predict(
                        model, ent_term.symbol_id, asp_predicate
                    )
                    elapsed = (time.perf_counter() - t0) * 1000
                    trace.events.append(
                        TraceEvent(
                            step="lnn",
                            summary=f"P(consistent)={p_consistent:.3f}, sigma={sigma:.3f}",
                            detail={
                                "p_consistent": p_consistent,
                                "sigma": sigma,
                                "entity": ent_term.symbol_id,
                                "predicate": asp_predicate,
                            },
                            duration_ms=elapsed,
                        )
                    )
                except Exception as exc:
                    trace.events.append(
                        TraceEvent(
                            step="lnn",
                            summary=f"LNN inference failed: {type(exc).__name__}: {exc}",
                            ok=False,
                        )
                    )

        if truth_status in {"unknown", "conflicted"}:
            flag = "uncertain"
            reconcile_msg = (
                f"Symbolic status is {truth_status}; the LNN cannot turn it into a "
                "confirmed or refuted answer."
            )
        elif p_consistent is None or sigma is None:
            flag = "uncertain"
            reconcile_msg = "LNN unavailable; symbolic verdict alone."
        else:
            flag, reconcile_msg = _reconcile(clingo_holds, p_consistent, sigma)

        trace.events.append(
            TraceEvent(
                step="reconcile",
                summary=reconcile_msg,
                detail={
                    "flag": flag,
                    "clingo_holds": clingo_holds,
                    "p_consistent": p_consistent,
                    "sigma": sigma,
                },
            )
        )

        human = self._format_human_answer(
            entity=ent_term.symbol_id,
            predicate=asp_predicate,
            truth_status=truth_status,
            reason=clingo_reason,
            flag=flag,
            reconcile_msg=reconcile_msg,
        )

        verdict = Verdict(
            holds=clingo_holds,
            truth_status=truth_status,
            origin=clingo_result.get("origin", {}),
            clingo_verdict=clingo_holds,
            clingo_reason=clingo_reason,
            lnn_consistency=p_consistent,
            lnn_uncertainty=sigma,
            flag=flag,
            human_answer=human,
            context_id=context_id,
            workspace_status=trace.workspace_status,
            premise_statuses=trace.premise_statuses,
            open_gaps=trace.open_gaps,
        )

        if investigate and not self.is_investigating:
            self.is_investigating = True
            try:
                from .agent import InvestigativeAgent

                agent = InvestigativeAgent(project_root=_project_root())
                agent.investigate(
                    entity_id=ent_term.symbol_id,
                    predicate=asp_predicate,
                    context_reason=reconcile_msg,
                )
                trace.events.append(TraceEvent(
                    step="investigate",
                    summary="Explizite Recherche ausgeführt; keine Wissensübernahme freigegeben.",
                ))
            except Exception as exc:
                trace.events.append(TraceEvent(
                    step="investigate",
                    summary=f"Recherche fehlgeschlagen: {type(exc).__name__}",
                    ok=False,
                ))
            finally:
                self.is_investigating = False

        return Answer(
            question=question,
            parsed_predicate=pred_term.symbol_id,
            parsed_entity=ent_term.symbol_id,
            verdict=verdict,
            trace=trace,
            context_id=context_id,
            workspace_status=trace.workspace_status,
            premise_statuses=trace.premise_statuses,
            open_gaps=trace.open_gaps,
        )

    def ask(
        self,
        question: str,
        *,
        run_lnn: bool = True,
        investigate: bool = False,
        structured_query: bool = False,
        object_value: dict | None = None,
        conditions: list[dict] | None = None,
        known_at: str | None = None,
        valid_at: dict | None = None,
        context_id: str | None = None,
        context_workspace: ContextWorkspace | None = None,
    ) -> Answer:
        """Beantwortet eine Frage ohne autonome Recherche oder KG-Änderungen.

        investigate=True fordert ausdrücklich Recherche an. Während der
        Umstellung entstehen dabei nur ungeprüfte Vorschläge, keine Fakten.
        """
        if context_workspace is not None:
            if context_id is not None and context_id != context_workspace.id:
                raise ValueError("context_id does not match context_workspace")
            context_id = context_workspace.id
        trace = Trace(
            question=question,
            context_id=context_id,
            workspace_status=context_workspace.status if context_workspace else None,
            premise_statuses=(
                [{"premise_id": item.id, "status": item.status} for item in context_workspace.premises]
                if context_workspace else None
            ),
            open_gaps=(
                [{"gap_id": item.id, "reason": item.reason} for item in context_workspace.gaps]
                if context_workspace else None
            ),
        )

        surfaces = self._parse_question_surfaces(question, trace)
        if surfaces is None:
            return self._ungrounded_answer(question, trace, "unparsed question", None, None)
        ent_surf, pred_surf = surfaces

        ent_term, pred_term = self._ground_surfaces(
            ent_surf, pred_surf, trace, context_workspace=context_workspace, question=question
        )
        if not ent_term.is_grounded or not pred_term.is_grounded:
            return self._ungrounded_answer(
                question,
                trace,
                "could not ground at least one term to the KG",
                None,
                None,
            )

        asp_predicate = self._asp_predicate_for(pred_term.symbol_id)
        if asp_predicate is None:
            trace.events.append(
                TraceEvent(
                    step="abort",
                    summary=f"could not map grounded predicate {pred_term.symbol_id!r} to an ASP predicate name",
                    detail={"symbol_id": pred_term.symbol_id, "node_type": pred_term.node_type},
                    ok=False,
                )
            )
            return self._ungrounded_answer(
                question, trace, "grounded predicate has no ASP counterpart",
                ent_term.symbol_id, pred_term.symbol_id,
            )

        relation_id = self._relation_id_for(pred_term.symbol_id, asp_predicate)
        return self._evaluate_grounded(
            question=question,
            trace=trace,
            ent_term=ent_term,
            pred_term=pred_term,
            asp_predicate=asp_predicate,
            relation_id=relation_id,
            run_lnn=run_lnn,
            investigate=investigate,
            structured_query=structured_query,
            object_value=object_value,
            conditions=conditions,
            known_at=known_at,
            valid_at=valid_at,
            context_id=context_id,
        )

    def _resolve_location_entity(self, location: str) -> str:
        if not isinstance(location, str) or not location.strip():
            raise ValueError("location must be a non-empty string")
        clean = location.strip()
        if clean in self._kg.entities:
            return clean
        target_norm = normalize_alias(clean)
        matches = [
            eid
            for eid, entity in self._kg.entities.items()
            if normalize_alias(eid) == target_norm
            or any(normalize_alias(label) == target_norm for label in entity.labels)
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ValueError(f"ambiguous location entity {location!r}: {matches}")
        term = self._grounder.ground(clean, GrounderConfig(node_type_filter="entity"))
        if term.is_grounded and term.symbol_id in self._kg.entities:
            entity = self._kg.entities[term.symbol_id]
            known_aliases = {normalize_alias(term.symbol_id), *(normalize_alias(label) for label in entity.labels)}
            if target_norm in known_aliases or term.confidence < 1.0:
                return term.symbol_id
        raise ValueError(f"unknown location entity {location!r}")

    def _resolve_scope(
        self,
        *,
        conditions: list[dict] | None,
        known_at: str | None,
        valid_at: dict | None,
        location: str | None,
        scope: ContextScope | None,
    ) -> tuple[ContextScope, list[dict] | None, str | None, dict | None]:
        parsed_known_at: datetime | None = None
        if known_at is not None:
            if not isinstance(known_at, str) or not known_at.strip():
                raise ValueError("known_at must be a non-empty ISO-8601 timestamp")
            parsed_known_at = datetime.fromisoformat(known_at.strip().replace("Z", "+00:00"))
            if parsed_known_at.tzinfo is None or parsed_known_at.utcoffset() is None:
                raise ValueError("known_at must include a timezone")
            parsed_known_at = parsed_known_at.astimezone(UTC)

        if scope is not None and scope.known_at is not None and parsed_known_at is not None:
            if scope.known_at.astimezone(UTC) != parsed_known_at:
                raise ValueError("known_at conflicts with scope.known_at")
        eff_known_at = parsed_known_at or (scope.known_at if scope is not None else None)

        parsed_valid_at = (
            valid_at
            if isinstance(valid_at, DatePoint)
            else DatePoint.model_validate(valid_at)
            if valid_at is not None
            else None
        )
        if scope is not None and scope.valid_at is not None and parsed_valid_at is not None:
            if scope.valid_at != parsed_valid_at:
                raise ValueError("valid_at conflicts with scope.valid_at")
        eff_valid_at = parsed_valid_at or (scope.valid_at if scope is not None else None)

        resolved_loc = (
            self._resolve_location_entity(location) if location is not None else None
        )
        if scope is not None and scope.location is not None and resolved_loc is not None:
            if scope.location != resolved_loc:
                raise ValueError("location conflicts with scope.location")
        eff_loc = resolved_loc or (scope.location if scope is not None else None)

        parsed_conditions = [
            item
            if isinstance(item, AssertionCondition)
            else AssertionCondition.model_validate(item)
            for item in (conditions or [])
        ]
        scope_conditions = list(scope.conditions) if scope is not None else []
        merged_conditions = list(
            {
                item.model_dump_json(): item
                for item in [*scope_conditions, *parsed_conditions]
            }.values()
        )
        effective_scope = ContextScope(
            known_at=eff_known_at,
            valid_at=eff_valid_at,
            location=eff_loc,
            conditions=merged_conditions,
        )
        eff_cond_dicts = [item.model_dump(mode="json") for item in merged_conditions]
        if eff_loc is not None:
            loc_cond = {
                "key": LOCATION_RELATION_ID,
                "value": {"kind": "entity", "entity_id": eff_loc},
            }
            if loc_cond not in eff_cond_dicts:
                eff_cond_dicts.append(loc_cond)
        conditions_arg = eff_cond_dicts if (eff_cond_dicts or conditions is not None) else None
        known_at_arg = eff_known_at.isoformat() if eff_known_at is not None else None
        valid_at_arg = eff_valid_at.model_dump(mode="json") if eff_valid_at is not None else None
        return effective_scope, conditions_arg, known_at_arg, valid_at_arg

    def _entity_has_concept(self, entity_id: str, concept_id: str) -> bool:
        entity = self._kg.entities.get(entity_id)
        if entity is None:
            return False
        stack = list(entity.all_types)
        visited: set[str] = set()
        while stack:
            cid = stack.pop()
            if cid == concept_id:
                return True
            if cid in visited:
                continue
            visited.add(cid)
            concept = self._kg.concepts.get(cid)
            if concept is not None:
                stack.extend(concept.subClassOf)
        return False

    def _evaluate_rule_for_workspace(
        self,
        *,
        entity_id: str,
        rule_id: str,
        asp_predicate: str,
        scope: ContextScope,
    ) -> tuple[RuleDerivation, dict]:
        primary_rule = self._kg.rules[rule_id]
        matching_rules = [
            primary_rule,
            *(
                r
                for r in self._kg.rules.values()
                if r.id != rule_id and r.consequent_predicate == asp_predicate
            ),
        ]
        entity_obj = self._kg.entities.get(entity_id)
        symbolic_result = kg_tools.query(asp_predicate, entity=entity_id)
        if "error" in symbolic_result:
            return (
                RuleDerivation(
                    subject=entity_id,
                    predicate=asp_predicate,
                    rule_id=rule_id,
                    truth_status="unknown",
                    holds=None,
                    reason=symbolic_result["error"],
                ),
                symbolic_result,
            )

        has_scope_filter = any(
            [
                scope.known_at is not None,
                scope.valid_at is not None,
                scope.location is not None,
                bool(scope.conditions),
            ]
        )
        truth_status = symbolic_result.get("truth_status", "unknown")
        holds = symbolic_result.get("holds")
        reason = symbolic_result.get("reason") or ""
        origin = dict(symbolic_result.get("origin") or {})

        blocked_rule = next(
            (
                r
                for r in matching_rules
                if entity_obj is not None
                and r.id in entity_obj.abnormalFor
                and self._entity_has_concept(entity_id, r.antecedent_concept)
            ),
            None,
        )
        applied_rule = next(
            (
                r
                for r in matching_rules
                if entity_obj is not None
                and r.id not in entity_obj.abnormalFor
                and self._entity_has_concept(entity_id, r.antecedent_concept)
            ),
            primary_rule,
        )

        if has_scope_filter:
            truth_status = "unknown"
            holds = None
            reason = (
                f"Default rule {primary_rule.id!r} ({primary_rule.consequent_predicate}) "
                "has no time- or location-scoped assertions matching the requested scope."
            )
            symbolic_result = {
                **symbolic_result,
                "truth_status": "unknown",
                "holds": None,
                "reason": reason,
            }
            derivation = RuleDerivation(
                subject=entity_id,
                predicate=asp_predicate,
                rule_id=primary_rule.id,
                truth_status="unknown",
                holds=None,
                reason=reason,
                ab_marker=blocked_rule.ab_marker if blocked_rule else None,
                antecedent_concept=primary_rule.antecedent_concept,
                source_ids=list(primary_rule.sources),
            )
            return derivation, symbolic_result

        if truth_status == "confirmed" and holds is True:
            chosen_rule = applied_rule or primary_rule
            derivation = RuleDerivation(
                subject=entity_id,
                predicate=asp_predicate,
                rule_id=chosen_rule.id,
                truth_status="confirmed",
                holds=True,
                reason=reason or f"{entity_id} satisfies default rule {chosen_rule.id!r}.",
                antecedent_concept=chosen_rule.antecedent_concept,
                source_ids=list(chosen_rule.sources),
                assertion_ids=list(origin.get("assertion_ids", ())),
            )
            return derivation, symbolic_result

        if truth_status == "unknown":
            if blocked_rule is not None:
                reason = (
                    f"{entity_id} is a {blocked_rule.antecedent_concept}, so default rule "
                    f"{blocked_rule.id!r} ({blocked_rule.description}) is blocked by exception "
                    f"marker {blocked_rule.ab_marker}; without explicit negative evidence, "
                    "the status remains unknown."
                )
                symbolic_result = {**symbolic_result, "reason": reason}
                derivation = RuleDerivation(
                    subject=entity_id,
                    predicate=asp_predicate,
                    rule_id=blocked_rule.id,
                    truth_status="unknown",
                    holds=None,
                    reason=reason,
                    ab_marker=blocked_rule.ab_marker,
                    antecedent_concept=blocked_rule.antecedent_concept,
                    source_ids=list(blocked_rule.sources),
                )
                return derivation, symbolic_result
            reason = reason or (
                f"{entity_id} is not a {primary_rule.antecedent_concept}; "
                f"rule {primary_rule.id!r} does not apply."
            )
            symbolic_result = {**symbolic_result, "reason": reason}
            derivation = RuleDerivation(
                subject=entity_id,
                predicate=asp_predicate,
                rule_id=primary_rule.id,
                truth_status="unknown",
                holds=None,
                reason=reason,
                antecedent_concept=primary_rule.antecedent_concept,
                source_ids=list(primary_rule.sources),
            )
            return derivation, symbolic_result

        derivation = RuleDerivation(
            subject=entity_id,
            predicate=asp_predicate,
            rule_id=primary_rule.id,
            truth_status=truth_status,
            holds=holds,
            reason=reason,
            antecedent_concept=primary_rule.antecedent_concept,
            source_ids=list(primary_rule.sources),
            assertion_ids=list(origin.get("assertion_ids", ())),
        )
        return derivation, symbolic_result

    def ask_with_context(
        self,
        question: str,
        *,
        run_lnn: bool = False,
        object_value: dict | None = None,
        conditions: list[dict] | None = None,
        known_at: str | None = None,
        valid_at: dict | None = None,
        location: str | None = None,
        scope: ContextScope | None = None,
        workspace_dir: Path | None = None,
    ) -> ContextAnswer:
        """Parse, ground, evaluate property or defeasible-rule query, persist workspace, and answer."""
        trace = Trace(question=question)
        surfaces = self._parse_question_surfaces(question, trace)
        if surfaces is None:
            answer = self._ungrounded_answer(question, trace, "unparsed question", None, None)
            return ContextAnswer(
                ok=False,
                status="parse_error",
                question=question,
                answer=answer,
                error="unparsed question",
                clarification={
                    "supported_forms": [
                        "Does <entity> <property>?",
                        "Has <entity> <property>?",
                        "Can <entity> <action>?",
                        "Is <entity> a <concept>?",
                        "Kann <entity> <verb>?",
                        "Fliegt <entity>?",
                        "Schwimmt <entity>?",
                        "Ist <entity> ein/eine <concept>?",
                        "Hat <entity> <property>?",
                    ]
                },
            )
        ent_surf, pred_surf = surfaces

        ent_term, pred_term = self._ground_surfaces(
            ent_surf, pred_surf, trace, question=question
        )
        if not ent_term.is_grounded or not pred_term.is_grounded:
            answer = self._ungrounded_answer(
                question,
                trace,
                "could not ground at least one term to the KG",
                None,
                None,
            )
            return ContextAnswer(
                ok=False,
                status="grounding_error",
                question=question,
                answer=answer,
                error="could not ground at least one term to the KG",
                clarification={
                    "entity_surface": ent_surf,
                    "predicate_surface": pred_surf,
                    "entity_grounded": ent_term.symbol_id,
                    "predicate_grounded": pred_term.symbol_id,
                    "entity_candidates": [c.model_dump(mode="json") for c in ent_term.candidates],
                    "predicate_candidates": [c.model_dump(mode="json") for c in pred_term.candidates],
                },
            )

        asp_predicate = self._asp_predicate_for(pred_term.symbol_id)
        if asp_predicate is None:
            trace.events.append(
                TraceEvent(
                    step="abort",
                    summary=f"could not map grounded predicate {pred_term.symbol_id!r} to an ASP predicate name",
                    detail={"symbol_id": pred_term.symbol_id, "node_type": pred_term.node_type},
                    ok=False,
                )
            )
            answer = self._ungrounded_answer(
                question,
                trace,
                "grounded predicate has no ASP counterpart",
                ent_term.symbol_id,
                pred_term.symbol_id,
            )
            return ContextAnswer(
                ok=False,
                status="grounding_error",
                question=question,
                answer=answer,
                error="grounded predicate has no ASP counterpart",
            )

        relation_id = self._relation_id_for(pred_term.symbol_id, asp_predicate)
        rule_id = pred_term.symbol_id if pred_term.symbol_id in self._kg.rules else None
        if relation_id is None and rule_id is None:
            reason = "structured queries require a grounded relation type or defeasible rule"
            trace.events.append(
                TraceEvent(
                    step="clingo",
                    summary=reason,
                    detail={
                        "entity": ent_term.symbol_id,
                        "predicate": pred_term.symbol_id,
                        "node_type": pred_term.node_type,
                    },
                    ok=False,
                )
            )
            answer = self._query_error_answer(
                question, trace, reason, ent_term.symbol_id, pred_term.symbol_id
            )
            return ContextAnswer(
                ok=False,
                status="query_error",
                question=question,
                answer=answer,
                error=reason,
                clarification={
                    "grounded_entity": ent_term.symbol_id,
                    "grounded_predicate": pred_term.symbol_id,
                    "grounded_node_type": pred_term.node_type,
                },
            )

        structured_query: StructuredQuery | None = None
        symbolic_override: dict | None = None
        try:
            effective_scope, effective_conditions, known_at_arg, valid_at_arg = self._resolve_scope(
                conditions=conditions,
                known_at=known_at,
                valid_at=valid_at,
                location=location,
                scope=scope,
            )
            if relation_id is not None:
                structured_query = self._build_structured_query(
                    ent_term.symbol_id,
                    relation_id,
                    object_value=object_value,
                    conditions=effective_conditions,
                    known_at=effective_scope.known_at,
                    valid_at=effective_scope.valid_at,
                )
                workspace = context_workspace_module.build_context_workspace(
                    self._kg,
                    question,
                    [structured_query],
                    entity_ids=[ent_term.symbol_id],
                    scope=effective_scope,
                )
            else:
                if object_value is not None:
                    raise ValueError("object_value requires a grounded KG property")
                derivation, symbolic_override = self._evaluate_rule_for_workspace(
                    entity_id=ent_term.symbol_id,
                    rule_id=rule_id,  # type: ignore[arg-type]
                    asp_predicate=asp_predicate,
                    scope=effective_scope,
                )
                if "error" in symbolic_override:
                    raise ValueError(symbolic_override["error"])
                workspace = context_workspace_module.build_context_workspace(
                    self._kg,
                    question,
                    [],
                    entity_ids=[ent_term.symbol_id],
                    scope=effective_scope,
                    rule_derivations=[derivation],
                )
        except (TypeError, ValueError, ValidationError) as exc:
            reason = f"{type(exc).__name__}: {exc}"
            trace.events.append(
                TraceEvent(step="clingo", summary=reason, detail={"error": reason}, ok=False)
            )
            answer = self._query_error_answer(
                question, trace, reason, ent_term.symbol_id, pred_term.symbol_id
            )
            return ContextAnswer(
                ok=False,
                status="query_error",
                question=question,
                answer=answer,
                error=reason,
            )

        trace.context_id = workspace.id
        trace.workspace_status = workspace.status
        trace.premise_statuses = [
            {"premise_id": item.id, "status": item.status} for item in workspace.premises
        ]
        trace.open_gaps = [
            {"gap_id": item.id, "reason": item.reason} for item in workspace.gaps
        ]

        answer = self._evaluate_grounded(
            question=question,
            trace=trace,
            ent_term=ent_term,
            pred_term=pred_term,
            asp_predicate=asp_predicate,
            relation_id=relation_id,
            run_lnn=run_lnn,
            investigate=False,
            structured_query=relation_id is not None,
            object_value=object_value,
            conditions=effective_conditions,
            known_at=known_at_arg,
            valid_at=valid_at_arg,
            context_id=workspace.id,
            symbolic_override=symbolic_override,
        )
        if answer.verdict.truth_status is None:
            return ContextAnswer(
                ok=False,
                status="query_error",
                question=question,
                answer=answer,
                structured_query=structured_query,
                error=answer.verdict.clingo_reason or "query evaluation failed",
            )

        target_dir = (
            workspace_dir
            if workspace_dir is not None
            else context_workspace_module.default_workspace_dir()
        )
        try:
            snapshot = context_workspace_module.WorkspaceStore(target_dir).save(workspace)
        except (OSError, ValueError) as exc:
            return ContextAnswer(
                ok=False,
                status="storage_error",
                question=question,
                answer=answer,
                structured_query=structured_query,
                error=f"{type(exc).__name__}: {exc}",
            )

        return ContextAnswer(
            ok=True,
            status="ok",
            question=question,
            answer=answer,
            structured_query=structured_query,
            workspace=workspace,
            context_id=workspace.id,
            fingerprint=snapshot.fingerprint,
            snapshot=snapshot,
        )

    def _asp_predicate_for(self, symbol_id: str | None) -> str | None:
        """Grounded symbol_id -> ASP predicate name (rule -> consequent,
        property -> has_<id>, concept -> id)."""
        if symbol_id is None:
            return None
        if symbol_id in self._kg.rules:
            return self._kg.rules[symbol_id].consequent_predicate
        if symbol_id in self._kg.properties:
            return f"has_{symbol_id}"
        if symbol_id in self._kg.concepts:
            return symbol_id
        return None

    def _query_error_answer(
        self,
        question: str,
        trace: Trace,
        reason: str,
        entity_id: str | None,
        pred_id: str | None,
    ) -> Answer:
        verdict = Verdict(
            holds=None,
            truth_status=None,
            origin={},
            clingo_verdict=None,
            clingo_reason=reason,
            lnn_consistency=None,
            lnn_uncertainty=None,
            flag="uncertain",
            human_answer=f"I cannot evaluate that query: {reason}.",
            context_id=trace.context_id,
            workspace_status=trace.workspace_status,
            premise_statuses=trace.premise_statuses,
            open_gaps=trace.open_gaps,
        )
        return Answer(
            question=question,
            parsed_predicate=pred_id,
            parsed_entity=entity_id,
            verdict=verdict,
            trace=trace,
            context_id=trace.context_id,
            workspace_status=trace.workspace_status,
            premise_statuses=trace.premise_statuses,
            open_gaps=trace.open_gaps,
        )

    def _ungrounded_answer(
        self,
        question: str,
        trace: Trace,
        reason: str,
        entity_id: str | None,
        pred_id: str | None,
    ) -> Answer:
        verdict = Verdict(
            holds=None,
            truth_status=None,
            origin={},
            clingo_verdict=None,
            clingo_reason=None,
            lnn_consistency=None,
            lnn_uncertainty=None,
            flag="ungrounded",
            human_answer=f"I cannot answer that: {reason}.",
            context_id=trace.context_id,
            workspace_status=trace.workspace_status,
            premise_statuses=trace.premise_statuses,
            open_gaps=trace.open_gaps,
        )
        return Answer(
            question=question,
            parsed_predicate=pred_id,
            parsed_entity=entity_id,
            verdict=verdict,
            trace=trace,
            context_id=trace.context_id,
            workspace_status=trace.workspace_status,
            premise_statuses=trace.premise_statuses,
            open_gaps=trace.open_gaps,
        )

    def _format_human_answer(
        self,
        *,
        entity: str,
        predicate: str,
        truth_status: str,
        reason: str | None,
        flag: str,
        reconcile_msg: str,
    ) -> str:
        answer = {
            "confirmed": "Yes.",
            "refuted": "No.",
            "unknown": "Unknown.",
            "conflicted": "Evidence conflicts.",
        }.get(truth_status, "Cannot determine.")
        bits = [f"{answer} ({predicate}({entity}))"]
        if reason:
            bits.append(reason)
        bits.append(reconcile_msg)
        return " ".join(bits)


def ask(
    question: str,
    *,
    run_lnn: bool = True,
    investigate: bool = False,
    structured_query: bool = False,
    object_value: dict | None = None,
    conditions: list[dict] | None = None,
    known_at: str | None = None,
    valid_at: dict | None = None,
    context_id: str | None = None,
    context_workspace: ContextWorkspace | None = None,
) -> Answer:
    """Standardantwort; strukturierte Zeit-/Kontextabfragen bleiben explizit."""
    return _default_orchestrator().ask(
        question,
        run_lnn=run_lnn,
        investigate=investigate,
        structured_query=structured_query,
        object_value=object_value,
        conditions=conditions,
        known_at=known_at,
        valid_at=valid_at,
        context_id=context_id,
        context_workspace=context_workspace,
    )


def ask_with_context(
    question: str,
    *,
    run_lnn: bool = False,
    object_value: dict | None = None,
    conditions: list[dict] | None = None,
    known_at: str | None = None,
    valid_at: dict | None = None,
    location: str | None = None,
    scope: ContextScope | None = None,
    workspace_dir: Path | None = None,
) -> ContextAnswer:
    """Beantwortet eine unterstützte Frage und speichert ihren Context Workspace."""
    return _default_orchestrator().ask_with_context(
        question,
        run_lnn=run_lnn,
        object_value=object_value,
        conditions=conditions,
        known_at=known_at,
        valid_at=valid_at,
        location=location,
        scope=scope,
        workspace_dir=workspace_dir,
    )


@functools.lru_cache(maxsize=1)
def _default_orchestrator() -> Orchestrator:
    return Orchestrator()
