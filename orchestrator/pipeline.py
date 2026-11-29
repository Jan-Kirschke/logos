"""Self-checking pipeline: parse -> ground -> clingo -> lnn -> reconcile -> Answer.
See DOCS.md 2.5.4. Reconciler thresholds in this module's constants.
"""

from __future__ import annotations

import functools
import time
from pathlib import Path

from lnn.lir_parser import parse_to_lir
from m1.grounder import Grounder, GrounderConfig, default_grounder
from m3 import tools as kg_tools
from m3.loader import load_kg

from .context_workspace import ContextWorkspace
from .question import parse_question
from .trace import Answer, Trace, TraceEvent, Verdict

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

        t0 = time.perf_counter()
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
            return self._ungrounded_answer(question, trace, "unparsed question", None, None)

        # Define a mock parsed object to keep the downstream pipeline fully compatible
        from dataclasses import dataclass
        @dataclass
        class MockParsed:
            entity_surface: str
            predicate_surface: str
        parsed = MockParsed(entity_surface=ent_surf, predicate_surface=pred_surf)

        trace.events.append(
            TraceEvent(
                step="parse",
                summary=f"parsed as predicate={pred_surf!r}, entity={ent_surf!r}",
                detail={
                    "predicate_surface": pred_surf,
                    "entity_surface": ent_surf,
                    "lir": lir_node.model_dump()
                },
                duration_ms=elapsed,
            )
        )

        t0 = time.perf_counter()
        if context_workspace is None:
            ent_term = self._grounder.ground(
                parsed.entity_surface, GrounderConfig(node_type_filter="entity")
            )
            pred_term = self._grounder.ground(
                parsed.predicate_surface,
                context=[ent_term],
            )
        else:
            ent_term = self._grounder.ground(
                parsed.entity_surface,
                GrounderConfig(node_type_filter="entity"),
                context_workspace=context_workspace,
            )
            pred_term = self._grounder.ground(
                parsed.predicate_surface,
                context=[ent_term],
                context_workspace=context_workspace,
            )
        elapsed = (time.perf_counter() - t0) * 1000

        ground_detail = {
            "entity": ent_term.model_dump(),
            "predicate": pred_term.model_dump(),
            "graph_evidence": [e.model_dump() for e in pred_term.graph_evidence],
            "remaining_candidates": [c.model_dump() for c in pred_term.candidates],
        }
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
            return self._ungrounded_answer(
                question,
                trace,
                "could not ground at least one term to the KG",
                None,
                None,
            )

        trace.events.append(
            TraceEvent(
                step="ground",
                summary=f"grounded to entity={ent_term.symbol_id}, predicate={pred_term.symbol_id}",
                detail=ground_detail,
                duration_ms=elapsed,
            )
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

        relation_id = (
            pred_term.symbol_id
            if pred_term.symbol_id in self._kg.properties
            else asp_predicate if asp_predicate in self._kg.properties else None
        )
        direct_requested = structured_query or any(
            value is not None for value in (object_value, conditions, known_at, valid_at, context_id)
        )
        t0 = time.perf_counter()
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


@functools.lru_cache(maxsize=1)
def _default_orchestrator() -> Orchestrator:
    return Orchestrator()
