"""The self-checking-loop pipeline.

  NL question
     |
     v
  parse_question           <- orchestrator/question.py
     |
     v
  ground entity            <- m1/grounder.py
  ground predicate
     |
     v
  Clingo inference         <- m3/tools.query (re-used)
     |                        symbolic verdict + reason
     v
  LNN consistency check    <- lnn/inference.predict
     |                        P(consistent) + sigma
     v
  reconcile                <- this module
     |
     v
  Answer + Trace
"""

from __future__ import annotations

import functools
import time
from pathlib import Path

from m1.grounder import Grounder, GrounderConfig, default_grounder
from m3 import tools as kg_tools
from m3.loader import load_kg

from .question import ParsedQuestion, parse_question
from .trace import Answer, Trace, TraceEvent, Verdict


# --------------------------------------------------------------------------
# Lazy-initialised resources
# --------------------------------------------------------------------------

def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


# LNN imports are lazy: the orchestrator works in symbolic-only mode
# when the `lnn` optional dependency is not installed (no torch/ncps).
# The first call to _trained_lnn() either succeeds or returns None.
_LNN_AVAILABLE: bool | None = None


@functools.lru_cache(maxsize=1)
def _trained_lnn():
    """Train the LNN once per process. ~30s on CPU for the toy KG.
    Returns None when the `lnn` extra is not installed."""
    global _LNN_AVAILABLE
    try:
        from lnn.train import train as train_lnn  # noqa: PLC0415
    except ImportError:
        _LNN_AVAILABLE = False
        return None
    _LNN_AVAILABLE = True
    model, _ds, _samples, _outcome = train_lnn(_project_root())
    return model


def _lnn_predict(model, entity_id: str, asp_predicate: str):
    """Wrapper that imports lnn.inference lazily."""
    from lnn.inference import predict as fn  # noqa: PLC0415
    return fn(_project_root(), model, entity_id, asp_predicate)


# --------------------------------------------------------------------------
# Reconciler
# --------------------------------------------------------------------------

# Thresholds (tunable; see plan §2.5.1)
LNN_CONFIDENT_HIGH = 0.7
LNN_CONFIDENT_LOW = 0.3
LNN_HIGH_UNCERTAINTY = 0.1


def _reconcile(
    clingo_holds: bool,
    p_consistent: float,
    sigma: float,
) -> tuple[str, str]:
    """Return (flag, human-readable assessment).

    Flags:
      agreement     -- both signals point the same way
      disagreement  -- signals point opposite ways (review needed)
      uncertain     -- LNN is too unsure to corroborate (high sigma)
    """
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


# --------------------------------------------------------------------------
# Orchestrator
# --------------------------------------------------------------------------

class Orchestrator:
    """Holds the per-process resources and exposes ask()."""

    def __init__(self, grounder: Grounder | None = None) -> None:
        self._grounder = grounder or default_grounder()
        self._kg = load_kg(_project_root())

    def ask(self, question: str, *, run_lnn: bool = True) -> Answer:
        trace = Trace(question=question)

        # 1. Parse question
        t0 = time.perf_counter()
        parsed = parse_question(question)
        elapsed = (time.perf_counter() - t0) * 1000
        if parsed is None:
            trace.events.append(
                TraceEvent(
                    step="abort",
                    summary="question did not match any supported grammar",
                    detail={"hint": "supported: Can/Does/Is/Has/Kann/Fliegt forms"},
                    duration_ms=elapsed,
                    ok=False,
                )
            )
            return self._ungrounded_answer(question, trace, "unparsed question", None, None)

        trace.events.append(
            TraceEvent(
                step="parse",
                summary=f"parsed as predicate={parsed.predicate_surface!r}, entity={parsed.entity_surface!r}",
                detail={
                    "predicate_surface": parsed.predicate_surface,
                    "entity_surface": parsed.entity_surface,
                },
                duration_ms=elapsed,
            )
        )

        # 2. Ground entity + predicate
        t0 = time.perf_counter()
        ent_term = self._grounder.ground(
            parsed.entity_surface, GrounderConfig(node_type_filter="entity")
        )
        pred_term = self._grounder.ground(parsed.predicate_surface)
        elapsed = (time.perf_counter() - t0) * 1000

        ground_detail = {
            "entity": ent_term.model_dump(),
            "predicate": pred_term.model_dump(),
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

        # 3. Translate predicate symbol to an ASP predicate name.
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

        # 4. Clingo inference
        t0 = time.perf_counter()
        clingo_result = kg_tools.query(asp_predicate, entity=ent_term.symbol_id)
        elapsed = (time.perf_counter() - t0) * 1000

        clingo_holds: bool | None = None
        clingo_reason: str | None = None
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
            return self._ungrounded_answer(
                question, trace, "symbolic solver failed",
                ent_term.symbol_id, pred_term.symbol_id,
            )

        clingo_holds = bool(clingo_result.get("holds"))
        clingo_reason = clingo_result.get("reason")
        trace.events.append(
            TraceEvent(
                step="clingo",
                summary=f"{asp_predicate}({ent_term.symbol_id}) -> holds={clingo_holds}",
                detail=clingo_result,
                duration_ms=elapsed,
            )
        )

        # 5. LNN consistency check (optional, skipped if `lnn` extra unavailable)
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

        # 6. Reconcile
        if p_consistent is None or sigma is None:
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

        # 7. Build the human-readable answer
        human = self._format_human_answer(
            entity=ent_term.symbol_id,
            predicate=asp_predicate,
            holds=clingo_holds,
            reason=clingo_reason,
            flag=flag,
            reconcile_msg=reconcile_msg,
        )

        verdict = Verdict(
            holds=clingo_holds,
            clingo_verdict=clingo_holds,
            clingo_reason=clingo_reason,
            lnn_consistency=p_consistent,
            lnn_uncertainty=sigma,
            flag=flag,
            human_answer=human,
        )

        return Answer(
            question=question,
            parsed_predicate=pred_term.symbol_id,
            parsed_entity=ent_term.symbol_id,
            verdict=verdict,
            trace=trace,
        )

    # --------------- helpers ---------------------------------------------

    def _asp_predicate_for(self, symbol_id: str | None) -> str | None:
        """Map a grounded symbol_id back to the ASP-level predicate name.

        - For a defeasible_rule node, return the rule's consequent_predicate.
        - For a property node, return has_<id>.
        - For a concept node, return the concept id itself (e.g. bird/1).
        """
        if symbol_id is None:
            return None
        if symbol_id in self._kg.rules:
            return self._kg.rules[symbol_id].consequent_predicate
        if symbol_id in self._kg.properties:
            return f"has_{symbol_id}"
        if symbol_id in self._kg.concepts:
            return symbol_id
        return None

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
            clingo_verdict=None,
            clingo_reason=None,
            lnn_consistency=None,
            lnn_uncertainty=None,
            flag="ungrounded",
            human_answer=f"I cannot answer that: {reason}.",
        )
        return Answer(
            question=question,
            parsed_predicate=pred_id,
            parsed_entity=entity_id,
            verdict=verdict,
            trace=trace,
        )

    def _format_human_answer(
        self,
        *,
        entity: str,
        predicate: str,
        holds: bool,
        reason: str | None,
        flag: str,
        reconcile_msg: str,
    ) -> str:
        yn = "Yes." if holds else "No."
        bits = [f"{yn} ({predicate}({entity}))"]
        if reason:
            bits.append(reason)
        bits.append(reconcile_msg)
        return " ".join(bits)


def ask(question: str) -> Answer:
    """Convenience: use the default singleton orchestrator."""
    return _default_orchestrator().ask(question)


@functools.lru_cache(maxsize=1)
def _default_orchestrator() -> Orchestrator:
    return Orchestrator()
