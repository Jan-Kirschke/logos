"""End-to-end build: YAML source -> ASP program + KuzuDB index.

Usage:  python -m m3.build [project_root]

Outputs:
  <project_root>/build/program.lp   -- Clingo ASP program
  <project_root>/build/kg.kuzu/     -- KuzuDB instance
"""

from __future__ import annotations

import sys
from pathlib import Path

from .build_asp import materialize_asp
from .build_kuzu import materialize_kuzu
from .loader import load_kg


def build(project_root: Path) -> None:
    print(f"Loading KG from {project_root}...")
    kg = load_kg(project_root)
    print(
        f"  loaded: {len(kg.concepts)} concepts, "
        f"{len(kg.properties)} properties, "
        f"{len(kg.entities)} entities, "
        f"{len(kg.rules)} rules"
    )

    build_dir = project_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)

    asp_out = build_dir / "program.lp"
    print(f"Writing ASP program to {asp_out}...")
    asp_out.write_text(materialize_asp(kg), encoding="utf-8")

    kuzu_out = build_dir / "kg.kuzu"
    print(f"Building KuzuDB index at {kuzu_out}...")
    materialize_kuzu(kg, kuzu_out)
    print("Done.")


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        root = Path(argv[1]).resolve()
    else:
        # Default: project root is the parent of this file's directory.
        root = Path(__file__).resolve().parent.parent
    if not (root / "ontology").exists():
        print(f"ERROR: {root} does not look like a Logos project root", file=sys.stderr)
        return 1
    build(root)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
