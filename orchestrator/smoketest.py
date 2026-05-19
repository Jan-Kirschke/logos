"""End-to-end smoke test: the canonical Pinguin test through the full pipeline.

Verifies that:
  - The German Pinguin test ("Kann Pingu fliegen?") produces the right
    "No, blocked by ab_fly" answer.
  - The same question for a sparrow produces "Yes, default fires".
  - LNN agrees with Clingo on the cases it was trained on
    (overfit territory; we expect 100% agreement here).
  - Out-of-grammar questions return a structured ungrounded answer
    rather than crashing.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass

from .pipeline import Orchestrator
from .trace import Answer


@dataclass
class Case:
    question: str
    expected_holds: bool | None
    expected_flag: str   # agreement / disagreement / uncertain / ungrounded
    note: str = ""


CASES: list[Case] = [
    # The canonical defeasible-logic test, in two languages.
    Case("Can pingu fly?",   expected_holds=False, expected_flag="agreement",
         note="penguin -> ab_fly blocks the default"),
    Case("Kann pingu fliegen?", expected_holds=False, expected_flag="agreement",
         note="German form of the Pinguin test"),

    # Positive defeasible: sparrow can fly via the default.
    Case("Can tweety fly?",  expected_holds=True,  expected_flag="agreement",
         note="sparrow -> default fires"),

    # Different exception family: platypus and live_birth.
    Case("Does perry live_birth?", expected_holds=False, expected_flag="agreement",
         note="platypus -> ab_live_birth blocks the default"),
    Case("Does rex live_birth?",  expected_holds=True,  expected_flag="agreement",
         note="dog -> mammal default fires"),

    # Question about a concept that is not in the antecedent of any rule:
    # dog isn't a bird, so can_fly should not derive.
    Case("Can rex fly?",     expected_holds=False, expected_flag="agreement",
         note="dog is not a bird; default doesn't fire"),

    # Out-of-grammar: should be marked ungrounded rather than crashing.
    Case("Tell me about pingu", expected_holds=None,
         expected_flag="ungrounded", note="not a yes/no question"),

    # Unknown entity: should ungroundd cleanly.
    Case("Can flarfle fly?", expected_holds=None,
         expected_flag="ungrounded", note="unknown entity name"),
]


def _format(ans: Answer, max_chars: int = 1200) -> str:
    payload = ans.model_dump()
    out = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    if len(out) > max_chars:
        out = out[:max_chars] + f"\n... ({len(out) - max_chars} more chars)"
    return out


def _check(case: Case, ans: Answer) -> tuple[bool, list[str]]:
    issues: list[str] = []
    if ans.verdict.flag != case.expected_flag:
        issues.append(
            f"flag: expected {case.expected_flag!r}, got {ans.verdict.flag!r}"
        )
    if case.expected_holds is not None and ans.verdict.holds != case.expected_holds:
        issues.append(
            f"holds: expected {case.expected_holds!r}, got {ans.verdict.holds!r}"
        )
    return len(issues) == 0, issues


def main() -> int:
    print("=" * 72)
    print("Self-Checking Loop V1 -- end-to-end smoke")
    print("=" * 72)
    print("Initializing orchestrator (trains LNN on first call, ~30s)...")
    print()

    orc = Orchestrator()
    fails: list[str] = []
    passes = 0

    for case in CASES:
        ans = orc.ask(case.question)
        ok, issues = _check(case, ans)
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {case.question!r}")
        if case.note:
            print(f"       note: {case.note}")
        print(f"       answer: {ans.verdict.human_answer}")
        print(f"       flag:   {ans.verdict.flag}")
        if ans.verdict.lnn_consistency is not None:
            print(
                f"       lnn:    P(consistent)={ans.verdict.lnn_consistency:.3f} "
                f"sigma={ans.verdict.lnn_uncertainty:.3f}"
            )
        print(f"       trace steps:")
        for ev in ans.trace.events:
            mark2 = "  " if ev.ok else "! "
            print(f"         {mark2}[{ev.step:<10}] {ev.summary}")
        print()
        if ok:
            passes += 1
        else:
            fails.append(f"{case.question!r}: {'; '.join(issues)}")

    total = len(CASES)
    print("=" * 72)
    print(f"SELF-CHECKING LOOP V1 VERDICT: {passes}/{total} passed")
    if fails:
        for f in fails:
            print(f"  - {f}")
        return 1
    print()
    print("Validated:")
    print("  - NL question -> parse -> ground -> Clingo -> LNN -> reconcile -> Answer")
    print("  - The canonical Pinguin test produces the right verdict with audit trail")
    print("  - LNN corroborates the symbolic verdict (within training distribution)")
    print("  - Ungroundable / unparseable inputs are surfaced, not crashed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
