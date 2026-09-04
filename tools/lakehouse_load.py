#!/usr/bin/env python3
"""Load the primary evidence into the Billecart tenant of Deathstar-Lakehouse.

Tenant `Billecart` was created on Travis's explicit instruction of 2026-09-04
("save as new tenant in the database"), which is the consent the one lakehouse
rule requires. It holds this engagement the way `Beta` holds the Beta copilot,
while the Bartholdi relationship itself stays in `Bartholdi`.

What goes in here is EVIDENCE: the 150 citable units of the three primary
artifacts (email, deck, call), one row each, with the origin path and sha256,
so a later session re-derives from the same bytes. The requirement tables are
written by tools/requirements.py and tools/qaw.py, and every one of their rows
points back at these units.

Vectors are 4096-d Qwen3-Embedding-8B from the lakehouse's own CPU embedder,
the same space as Bartholdi, Beta and Brook, so one query embeds once and
searches every tenant. 150 short texts is minutes on CPU, inside the one hour
gate; the 4090 is not touched.

    ~/.venvs/billecart/bin/python tools/lakehouse_load.py

Idempotent: merge_insert on unit_id, so a re-run corrects and never duplicates.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import lancedb
import pyarrow as pa
import pyarrow.parquet as pq

REPO = pathlib.Path(__file__).resolve().parent.parent
PARQUET = REPO / "artifacts" / "billecart_artifacts.parquet"
LAKEHOUSE = "/mnt/projects/Deathstar-Lakehouse/lance/Billecart"
EMBEDDER = "/mnt/projects/Deathstar-Lakehouse/etl/bartholdi_embed_cpu.py"
EMBED_PYTHON = "/mnt/projects/dev/hivemind/.venv/bin/python"


def embed(texts):
    res = subprocess.run([EMBED_PYTHON, EMBEDDER, "--stdio"], input=json.dumps(texts).encode(),
                         capture_output=True, timeout=3600)
    if res.returncode != 0:
        print("embedder failed:", res.stderr.decode("utf-8", "replace")[-400:])
        return None
    return json.loads(res.stdout.decode("utf-8"))


def main():
    table = pq.read_table(PARQUET)
    rows = table.to_pylist()
    db = lancedb.connect(LAKEHOUSE)
    lt = db.list_tables()
    existing = set(lt.tables) if hasattr(lt, "tables") else set(lt)

    # Preserve vectors already in the lakehouse for unchanged text (same rule
    # as the Bartholdi mail ingest), embed only what is new or changed.
    old = {}
    if "artifacts" in existing:
        for r in db.open_table("artifacts").to_arrow().select(["unit_id", "text_sha256", "vector"]).to_pylist():
            old[r["unit_id"]] = (r["text_sha256"], r["vector"])
    todo = [i for i, r in enumerate(rows) if old.get(r["unit_id"], ("", None))[0] != r["text_sha256"]
            or not old.get(r["unit_id"], ("", None))[1]]
    print(f"{len(rows)} units, {len(todo)} to embed, {len(rows) - len(todo)} vectors preserved")
    vecs = embed([f"{rows[i]['source_key']} {rows[i]['locator']}: {rows[i]['text']}" for i in todo]) if todo else []
    if todo and vecs is None:
        print("no vectors; refusing to write a half embedded evidence table")
        return 1
    for r in rows:
        r["vector"] = old[r["unit_id"]][1] if r["unit_id"] in old and r["unit_id"] not in {rows[i]["unit_id"] for i in todo} else []
    for k, i in enumerate(todo):
        rows[i]["vector"] = [float(x) for x in vecs[k]]
    schema = pa.schema(list(table.schema) + [pa.field("vector", pa.list_(pa.float32(), 4096))])
    out = pa.Table.from_pylist(rows, schema=schema)
    if "artifacts" in existing:
        db.open_table("artifacts").merge_insert("unit_id").when_matched_update_all() \
            .when_not_matched_insert_all().execute(out)
        print(f"merged {len(rows)} rows into Billecart.artifacts")
    else:
        db.create_table("artifacts", out)
        print(f"created Billecart.artifacts with {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
