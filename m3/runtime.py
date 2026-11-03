"""Published-runtime version checks and cache invalidation."""

from __future__ import annotations

import json
from pathlib import Path

from .build import source_fingerprint


class RuntimeUnavailable(RuntimeError):
    """The active runtime is currently not safe to read."""


class RuntimeVersionConflict(RuntimeError):
    """Source YAML no longer matches the published runtime version."""


def published_version(project_root: Path) -> str | None:
    """Return the active publication fingerprint after validating its baseline."""
    project_root = project_root.resolve()
    state_path = project_root / "build" / ".publication-state.json"
    if not state_path.exists():
        return None
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeUnavailable(f"Publication state cannot be read: {state_path}") from exc
    if state.get("status") in {"update_in_progress", "candidate_status_pending"}:
        raise RuntimeUnavailable("A knowledge publication is still in progress")
    fingerprint = state.get("fingerprint")
    if not isinstance(fingerprint, str) or not fingerprint:
        raise RuntimeUnavailable("Published state has no content fingerprint")
    actual = source_fingerprint(project_root)
    if actual != fingerprint:
        raise RuntimeVersionConflict(
            "Active YAML differs from the published baseline; rebuild and publish before reading"
        )
    return fingerprint


def invalidate_runtime_caches() -> None:
    """Drop process-local readers and connections after a successful publication."""
    modules_and_functions = (
        ("m3.tools", ("_kg", "_kuzu_conn", "_lance_table")),
        ("m1.grounder", ("_default_grounder",)),
        ("orchestrator.pipeline", ("_trained_lnn", "_default_orchestrator")),
        (
            "lnn.inference",
            ("_kg_data", "_kuzu_conn", "_node_embeddings", "_embed_predicate"),
        ),
    )
    for module_name, names in modules_and_functions:
        try:
            module = __import__(module_name, fromlist=list(names))
        except Exception:
            continue
        for name in names:
            function = getattr(module, name, None)
            clear = getattr(function, "cache_clear", None)
            if clear is not None:
                clear()
