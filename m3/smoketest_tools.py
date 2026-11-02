"""Smoke test for the agent tools.

Calls every tool exposed via MCP directly as a Python function, validates
that responses have the expected shape and contain plausible content.
This is the fast-feedback alternative to spawning the MCP server and
talking to it over stdio.

Run as:  python -m m3.smoketest_tools
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from . import tools
from .build import build
from .loader import load_kg


def _show(label: str, result: dict, max_chars: int = 500) -> None:
    pretty = json.dumps(result, indent=2, ensure_ascii=False)
    if len(pretty) > max_chars:
        pretty = pretty[:max_chars] + f"\n... ({len(pretty) - max_chars} more chars)"
    print(f"--- {label} ---")
    print(pretty)
    print()


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    if not (project_root / "build" / "program.lp").exists():
        print("Build artifacts missing; running build...")
        build(project_root)
        print()

    # Reset the module-level caches so the test uses fresh artifacts.
    tools._kg.cache_clear()
    tools._kuzu_conn.cache_clear()
    tools._lance_table.cache_clear()

    # Data-driven expectations: derive counts from the loaded KG rather than
    # hard-coding magic numbers, so adding a dataset domain never re-stales
    # these assertions.
    kg = load_kg(project_root)
    n_concepts = len(kg.concepts)
    n_rules = len(kg.rules)

    failures: list[str] = []

    def expect(label: str, cond: bool, reason: str) -> None:
        mark = "PASS" if cond else "FAIL"
        print(f"  [{mark}] {label}: {reason}")
        if not cond:
            failures.append(f"{label}: {reason}")

    # ------------------------------------------------------------------
    # 1. search_kg
    # ------------------------------------------------------------------
    r = tools.search_kg("a flightless bird", limit=5)
    _show("search_kg('a flightless bird', limit=5)", r)
    top_ids = {h["node_id"] for h in r["hits"]}
    flightless_species = {
        "penguin", "ostrich", "kiwi",                              # concepts
        "pingu", "emperor", "gentoo", "rockhopper",                # penguin instances
        "strauss", "big_bird", "speedy",                           # ostrich instances
        "kira", "kiwifruit", "kiwiwi",                             # kiwi instances
    }
    expect(
        "search_kg",
        bool(top_ids & flightless_species),
        f"flightless-bird query found at least one flightless species in top-5: {top_ids}",
    )

    r = tools.search_kg("a mammal", limit=3, node_type="entity")
    _show("search_kg('a mammal', node_type='entity')", r)
    expect(
        "search_kg node_type filter",
        all(h["node_type"] == "entity" for h in r["hits"]),
        "node_type filter returned only entities",
    )

    r = tools.search_kg("test", node_type="garbage")
    expect("search_kg input validation", "error" in r, "invalid node_type produced error")

    # ------------------------------------------------------------------
    # 2. get_node
    # ------------------------------------------------------------------
    r = tools.get_node("pingu")
    _show("get_node('pingu')", r)
    expect("get_node entity type", r.get("node_type") == "entity", f"node_type={r.get('node_type')}")
    expect("get_node instanceOf", r.get("instanceOf") == "penguin", f"instanceOf={r.get('instanceOf')}")
    expect(
        "get_node ancestors",
        set(r.get("ancestors", [])) >= {"penguin", "bird", "animal"},
        f"ancestors={r.get('ancestors')}",
    )
    expect(
        "get_node abnormalFor",
        "birds_fly" in r.get("abnormalFor", []),
        f"abnormalFor={r.get('abnormalFor')}",
    )

    r = tools.get_node("bird")
    _show("get_node('bird')", r)
    expect("get_node concept", r.get("node_type") == "concept", f"node_type={r.get('node_type')}")
    expect(
        "get_node subclasses",
        {"penguin", "ostrich", "kiwi", "sparrow", "eagle", "robin"} <= set(r.get("directSubclasses", [])),
        f"directSubclasses missing some children: {r.get('directSubclasses')}",
    )

    r = tools.get_node("birds_fly")
    _show("get_node('birds_fly')", r)
    expect("get_node rule", r.get("node_type") == "defeasible_rule", f"node_type={r.get('node_type')}")
    expect(
        "get_node rule exceptions",
        {"kira", "pingu", "strauss"} <= set(r.get("knownExceptions", [])),
        f"knownExceptions missing one of the original three: {r.get('knownExceptions')}",
    )

    r = tools.get_node("nonexistent_node_id")
    expect("get_node missing", "error" in r, "missing ID returns error")

    # ------------------------------------------------------------------
    # 3. list_concepts
    # ------------------------------------------------------------------
    r = tools.list_concepts()
    _show("list_concepts()", r)
    expect(
        "list_concepts roots",
        "animal" in r.get("roots", []),
        f"roots={r.get('roots')}",
    )
    expect(
        "list_concepts total",
        r.get("total") == n_concepts,
        f"total={r.get('total')} (expected {n_concepts} from loaded KG)",
    )

    # ------------------------------------------------------------------
    # 4. list_rules
    # ------------------------------------------------------------------
    r = tools.list_rules()
    _show("list_rules()", r)
    rule_ids = {rule["id"] for rule in r.get("rules", [])}
    expect(
        "list_rules count",
        len(rule_ids) == n_rules,
        f"rule count={len(rule_ids)} (expected {n_rules} from loaded KG)",
    )
    expect(
        "list_rules core ids present",
        {"birds_fly", "mammals_live_birth"} <= rule_ids,
        f"core rules missing from {rule_ids}",
    )

    # ------------------------------------------------------------------
    # 5. query (defeasible inference)
    # ------------------------------------------------------------------
    r = tools.query("can_fly", "pingu")
    _show("query('can_fly', 'pingu')", r)
    expect(
        "query penguin is unknown, not a negative fact",
        r.get("truth_status") == "unknown" and r.get("holds") is None,
        f"status={r.get('truth_status')}, holds={r.get('holds')}",
    )

    r = tools.query("can_fly", "tweety")
    _show("query('can_fly', 'tweety')", r)
    expect("query sparrow", r.get("holds") is True, f"holds={r.get('holds')}")
    expect(
        "query sparrow reason",
        "default" in (r.get("reason") or "").lower(),
        f"reason={r.get('reason')}",
    )

    r = tools.query("can_fly")
    _show("query('can_fly') -- list all", r)
    expect(
        "query without entity",
        {"tweety", "eddie", "rocky", "mystery_bird"} <= set(r.get("entities", [])),
        f"entities={r.get('entities')}",
    )
    expect(
        "query no false positives",
        not ({"pingu", "strauss", "kira"} & set(r.get("entities", []))),
        f"entities={r.get('entities')}",
    )

    # ------------------------------------------------------------------
    # 6. query_cypher (read-only)
    # ------------------------------------------------------------------
    r = tools.query_cypher(
        "MATCH (e:Entity)-[:InstanceOf]->(c:Concept {id: 'penguin'}) RETURN e.id"
    )
    _show("query_cypher penguin instances", r)
    expect(
        "query_cypher penguins",
        "rows" in r and ["pingu"] in r["rows"],
        f"rows={r.get('rows')}",
    )

    r = tools.query_cypher("CREATE (:Hacker {id: 'x'})")
    _show("query_cypher write attempt (should fail)", r)
    expect(
        "query_cypher write block",
        "error" in r,
        f"write blocked: {r}",
    )

    r = tools.query_cypher("MATCH (n:NotARealLabel) RETURN n")
    _show("query_cypher invalid label", r)
    expect(
        "query_cypher bad query",
        "error" in r,
        f"bad query produced error: {r}",
    )

    # ------------------------------------------------------------------
    print()
    print("=" * 72)
    if failures:
        print(f"SMOKE TEST FAILED ({len(failures)} failure(s)):")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("SMOKE TEST PASSED.")
    print()
    print("Tools verified: search_kg, get_node, list_concepts, list_rules,")
    print("query, query_cypher. Ready for MCP server consumption.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
