"""End-to-end orchestrator smoke (Pinguin test, EN+DE, 8 cases).

Run as:  uv run python -m orchestrator.smoketest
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
    expected_truth_status: str
    expected_flag: str   # agreement / disagreement / uncertain / ungrounded
    note: str = ""


CASES: list[Case] = [
    Case("Can pingu fly?", "unknown", "uncertain", "blocked default is not a negative fact"),
    Case("Kann pingu fliegen?", "unknown", "uncertain", "German form; blocked default remains unknown"),
    Case("Can tweety fly?", "confirmed", "agreement", "sparrow -> default fires"),
    Case("Does perry live_birth?", "unknown", "uncertain", "blocked default is not a negative fact"),
    Case("Does rex live_birth?", "confirmed", "agreement", "dog -> mammal default fires"),
    Case("Does rex flight_ability?", "unknown", "uncertain", "no positive or negative property assertion"),
    Case("Tell me about pingu", "ungrounded", "ungrounded", "not a yes/no question"),
    Case("Can flarfle fly?", "ungrounded", "ungrounded", "unknown entity name"),
]


def _format(ans: Answer, max_chars: int = 1200) -> str:
    payload = ans.model_dump()
    out = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    if len(out) > max_chars:
        out = out[:max_chars] + f"\n... ({len(out) - max_chars} more chars)"
    return out


def _check(case: Case, ans: Answer) -> tuple[bool, list[str]]:
    issues: list[str] = []
    actual_status = ans.verdict.truth_status or (
        "ungrounded" if ans.verdict.flag == "ungrounded" else "unavailable"
    )
    if actual_status != case.expected_truth_status:
        issues.append(
            f"truth_status: expected {case.expected_truth_status!r}, got {actual_status!r}"
        )
    if ans.verdict.flag != case.expected_flag:
        issues.append(
            f"flag: expected {case.expected_flag!r}, got {ans.verdict.flag!r}"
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
        print("       trace steps:")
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
