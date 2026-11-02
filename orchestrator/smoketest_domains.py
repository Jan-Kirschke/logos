"""End-to-end domain smoke test across animals, vehicles, materials, biology.

Runs every shared case (``dashboard.cases.CASES``) through the orchestrator
symbolically (run_lnn=False, investigate=False) so the suite is fast,
torch-free and deterministic -- no LNN training, no network, no KG mutation.
Asserts the epistemic truth status; unknown and conflicted are not reported
as negative answers.

Run as:  uv run python -m orchestrator.smoketest_domains
"""

from __future__ import annotations

import sys
from collections import defaultdict

from dashboard.cases import CASES

from .pipeline import Orchestrator


def _truth_status(answer) -> str:
    return answer.verdict.truth_status or (
        "ungrounded" if answer.verdict.flag == "ungrounded" else "unavailable"
    )


def main() -> int:
    print("=" * 72)
    print("DOMAIN E2E SMOKE -- symbolic verdict over all KG domains")
    print("=" * 72)

    orc = Orchestrator()
    failures: list[str] = []
    by_domain: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # [pass, total]

    for case in CASES:
        ans = orc.ask(case.question, run_lnn=False, investigate=False)
        got = _truth_status(ans)
        ok = got == case.expected_truth_status
        by_domain[case.domain][1] += 1
        if ok:
            by_domain[case.domain][0] += 1
        else:
            failures.append(
                f"{case.question!r}: expected {case.expected_truth_status}, "
                f"got {got} (holds={ans.verdict.holds}, flag={ans.verdict.flag})"
            )
        mark = "PASS" if ok else "FAIL"
        print(f"  [{mark}] [{case.domain:<9}] {case.question!r} -> {got}")

    print()
    print("-" * 72)
    for dom in sorted(by_domain):
        p, t = by_domain[dom]
        print(f"  {dom:<10} {p}/{t}")
    print("-" * 72)

    total = len(CASES)
    passed = total - len(failures)
    print(f"DOMAIN E2E VERDICT: {passed}/{total} passed")
    if failures:
        for f in failures:
            print(f"  - {f}")
        return 1
    print()
    print("Validated: defaults, explicit negatives, blocked-default unknowns,")
    print("and ungrounded inputs remain distinct across all shared domains.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
