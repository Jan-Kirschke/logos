"""KG embeddings -> LanceDB table `nodes(node_id, node_type, text, vector)`. DOCS.md 2.2.6."""

from __future__ import annotations

import shutil
from pathlib import Path

import lancedb
import pyarrow as pa

from .embed import EMBEDDING_DIM, embed_texts, render_kg
from .schema import KnowledgeGraph


TABLE_NAME = "nodes"


def _schema() -> pa.Schema:
    return pa.schema(
        [
            pa.field("node_id", pa.string()),
            pa.field("node_type", pa.string()),
            pa.field("text", pa.string()),
            pa.field(
                "vector",
                pa.list_(pa.float32(), EMBEDDING_DIM),
            ),
        ]
    )


def materialize_lance(kg: KnowledgeGraph, db_path: Path) -> None:
    """Build a fresh LanceDB at db_path with one row per KG node."""
    if db_path.exists():
        if db_path.is_dir():
            shutil.rmtree(db_path)
        else:
            db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    rendered = list(render_kg(kg))
    if not rendered:
        # Empty KG -- still create the table so downstream code doesn't
        # crash on a missing dataset.
        db = lancedb.connect(str(db_path))
        db.create_table(TABLE_NAME, schema=_schema())
        return

    texts = [r.text for r in rendered]
    vectors = embed_texts(texts)

    rows = [
        {
            "node_id": r.node_id,
            "node_type": r.node_type,
            "text": r.text,
            "vector": v,
        }
        for r, v in zip(rendered, vectors, strict=True)
    ]

    db = lancedb.connect(str(db_path))
    db.create_table(TABLE_NAME, data=rows, schema=_schema())


def open_table(db_path: Path):
    """Open the existing LanceDB table for querying."""
    db = lancedb.connect(str(db_path))
    return db.open_table(TABLE_NAME)
