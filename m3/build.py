"""End-to-end build: YAML -> build/program.lp + build/kg.kuzu + build/kg.lance.

Usage:  uv run python -m m3.build [project_root] [--skip-vectors]
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from .build_asp import materialize_asp
from .build_kuzu import materialize_kuzu
from .build_lance import materialize_lance
from .loader import load_kg

_SOURCE_DIRS = (
    "ontology",
    "facts",
    "rules",
    "datasets",
    "assertions",
    "revisions",
    "evidence",
    "source_versions",
)


@dataclass(frozen=True)
class BuildArtifacts:
    """A fully built, but not yet published, runtime state."""

    staging_root: Path
    fingerprint: str
    asp_path: Path
    kuzu_path: Path
    lance_path: Path | None
    manifest_path: Path


def source_fingerprint(project_root: Path) -> str:
    """Hash every active YAML source path and its bytes in stable order."""
    digest = hashlib.sha256()
    files: list[Path] = []
    for directory in _SOURCE_DIRS:
        root = project_root / directory
        if root.exists():
            files.extend(path for path in root.rglob("*.yaml") if path.is_file())
            files.extend(path for path in root.rglob("*.yml") if path.is_file())
    for path in sorted(set(files), key=lambda item: item.relative_to(project_root).as_posix()):
        relative = path.relative_to(project_root).as_posix().encode("utf-8")
        digest.update(relative)
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _copy_source_tree(source_root: Path, staging_root: Path) -> None:
    for directory in _SOURCE_DIRS:
        source = source_root / directory
        if source.exists():
            shutil.copytree(source, staging_root / directory, dirs_exist_ok=True)


def stage_build(
    project_root: Path,
    *,
    source_root: Path | None = None,
    staging_root: Path | None = None,
    skip_vectors: bool = False,
) -> BuildArtifacts:
    """Build YAML and all runtime indexes away from the active project state."""
    source_root = (source_root or project_root).resolve()
    fingerprint = source_fingerprint(source_root)
    staging_root = staging_root or project_root / "build" / ".staging" / fingerprint[:16]
    staging_root = staging_root.resolve()
    if staging_root.exists():
        shutil.rmtree(staging_root)
    staging_root.mkdir(parents=True, exist_ok=True)
    _copy_source_tree(source_root, staging_root)

    # Loading the copied source tree is the validation gate. Nothing under the
    # active project build directory is touched before all materializers succeed.
    kg = load_kg(staging_root)
    build_dir = staging_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    asp_path = build_dir / "program.lp"
    asp_path.write_text(materialize_asp(kg), encoding="utf-8")
    kuzu_path = build_dir / "kg.kuzu"
    materialize_kuzu(kg, kuzu_path)
    lance_path: Path | None = None
    if not skip_vectors:
        lance_path = build_dir / "kg.lance"
        materialize_lance(kg, lance_path)

    manifest_path = build_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "fingerprint": fingerprint,
                "source_root": str(source_root),
                "artifacts": {
                    "asp": asp_path.name,
                    "kuzu": kuzu_path.name,
                    "lance": lance_path.name if lance_path else None,
                },
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return BuildArtifacts(
        staging_root=staging_root,
        fingerprint=fingerprint,
        asp_path=asp_path,
        kuzu_path=kuzu_path,
        lance_path=lance_path,
        manifest_path=manifest_path,
    )


def build(project_root: Path, *, skip_vectors: bool = False) -> BuildArtifacts:
    print(f"Staging KG build from {project_root}...")
    artifacts = stage_build(project_root, skip_vectors=skip_vectors)
    from .publisher import Publisher

    Publisher(project_root, require_lance=not skip_vectors).publish(artifacts)
    print(f"Published build version {artifacts.fingerprint}.")
    return artifacts


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if not a.startswith("-")]
    skip_vectors = "--skip-vectors" in argv
    if args:
        root = Path(args[0]).resolve()
    else:
        # Default: project root is the parent of this file's directory.
        root = Path(__file__).resolve().parent.parent
    if not (root / "ontology").exists():
        print(f"ERROR: {root} does not look like a Logos project root", file=sys.stderr)
        return 1
    build(root, skip_vectors=skip_vectors)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
