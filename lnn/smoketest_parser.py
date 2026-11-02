"""Smoke test for Hebel 1: LLM-based NLU Logic Parser.

Verifies correct parsing of complex relational and propositional claims.
"""

from __future__ import annotations

import io
import sys

from lnn.lir_parser import parse_to_lir


def main() -> int:
    if sys.platform == "win32":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

    print("=" * 72)
    print("LNN PHASE 2: LLM NLU-PARSER TO LIR SMOKE TEST")
    print("=" * 72)
    print()

    failures = 0

    def expect(label: str, cond: bool, reason: str) -> None:
        nonlocal failures
        mark = "PASS" if cond else "FAIL"
        print(f"  [{mark}] {label}: {reason}")
        if not cond:
            failures += 1

    # ------------------------------------------------------------------
    # Test 1: Simple existence question
    # ------------------------------------------------------------------
    print("1. Testing simple existence query...")
    node1 = parse_to_lir("Is there a god?")
    serialized1 = node1.serialize()
    print("  Input:  'Is there a god?'")
    print(f"  Output: {serialized1}")
    expect(
        "Existence kind",
        node1.kind == "atom",
        f"Expected atom kind, got {node1.kind}"
    )
    expect(
        "Existence name",
        node1.name == "god",
        f"Expected name 'god', got {node1.name}"
    )

    # ------------------------------------------------------------------
    # Test 2: Basic implication / rule query
    # ------------------------------------------------------------------
    print("\n2. Testing basic rule query...")
    node2 = parse_to_lir("Can pingu fly?")
    serialized2 = node2.serialize()
    print("  Input:  'Can pingu fly?'")
    print(f"  Output: {serialized2}")
    expect(
        "Rule kind",
        node2.kind == "implies",
        f"Expected implies kind, got {node2.kind}"
    )
    expect(
        "Rule operands count",
        len(node2.operands or []) == 2,
        f"Expected 2 operands, got {len(node2.operands or [])}"
    )

    # ------------------------------------------------------------------
    # Test 3: Complex relational comparator query
    # ------------------------------------------------------------------
    print("\n3. Testing complex relational comparison query...")
    node3 = parse_to_lir("Are male penguins taller than female penguins?")
    serialized3 = node3.serialize()
    print("  Input:  'Are male penguins taller than female penguins?'")
    print(f"  Output: {serialized3}")
    
    expect(
        "Relational kind",
        node3.kind == "implies",
        f"Expected implies kind, got {node3.kind}"
    )
    antecedent = node3.operands[0]
    consequent = node3.operands[1]
    
    expect(
        "Antecedent is conjunct",
        antecedent.kind == "and",
        f"Expected 'and' conjunct, got {antecedent.kind}"
    )
    expect(
        "Consequent is relation",
        consequent.kind == "relation",
        f"Expected 'relation' consequent, got {consequent.kind}"
    )
    expect(
        "Relation name",
        consequent.name == "greater_than",
        f"Expected relation name 'greater_than', got {consequent.name}"
    )

    print()
    print("=" * 72)
    if failures == 0:
        print("PHASE 2 SMOKE TEST PASSED.")
        print("LLM-based NLU-Parser cleanly parses and translates complex inputs to LIR trees.")
        return 0
    
    print(f"PHASE 2 SMOKE TEST FAILED with {failures} failure(s).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
