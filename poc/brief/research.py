"""Retrieval over the tenant's 2048-d table for the research node (design 5.1).

Query vectors: Qwen3-Embedding-8B, instruction + question, first 2048 dims, L2 normalised,
the same treatment as the documents. Device: :8002 when the card is in embed mode, else
the lakehouse CPU embedder (allowed: a dozen short texts sit far inside the one hour
rule, and the estimate is printed), else refuse. Vectors are cached in
`Billecart.research_queries` so a re-run embeds nothing.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib
import subprocess
import time

import lancedb
import numpy as np
import pyarrow as pa
import requests

LAKEHOUSE = pathlib.Path(os.environ.get("BILLECART_LAKEHOUSE", "/mnt/projects/Deathstar-Lakehouse/lance/Billecart"))
EMBED_URL = "http://127.0.0.1:8002/v1/embeddings"
MODELS_URL = "http://127.0.0.1:8002/v1/models"
SERVED = "qwen3-embedding-8b"
HF_MODEL = "Qwen/Qwen3-Embedding-8B"
DIM = 2048
CPU_EMBEDDER = "/mnt/projects/Deathstar-Lakehouse/etl/bartholdi_embed_cpu.py"
CPU_PYTHON = "/mnt/projects/dev/hivemind/.venv/bin/python"
CPU_SECONDS_PER_TEXT = 1.4      # measured baseline on this box, feedback_pytorch_always_gpu
CPU_LOAD_SECONDS = 120
CPU_GATE_SECONDS = 3600
PRIMARY_TABLES = ("artifacts", "mail_attachments", "conversations", "source_facts")
QUERIES_TABLE = "research_queries"


def query_sha(instruction: str, question: str) -> str:
    return hashlib.sha256(f"{HF_MODEL}|{DIM}|{instruction}|{question}".encode()).hexdigest()


def _truncate(arr: np.ndarray) -> np.ndarray:
    cut = arr[:, :DIM].astype(np.float32)
    n = np.linalg.norm(cut, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return cut / n


def _gpu_up() -> bool:
    try:
        return SERVED in [m["id"] for m in requests.get(MODELS_URL, timeout=3).json()["data"]]
    except Exception:
        return False


def embed_texts(texts: list[str]) -> tuple[np.ndarray, str]:
    """Returns (vectors [n, 2048], device label). Fails closed with no embedder."""
    if not texts:
        return np.zeros((0, DIM), np.float32), "none"
    if _gpu_up():
        r = requests.post(EMBED_URL, json={"model": SERVED, "input": texts}, timeout=180)
        r.raise_for_status()
        data = sorted(r.json()["data"], key=lambda d: d["index"])
        return _truncate(np.asarray([d["embedding"] for d in data], np.float32)), "NVIDIA GeForce RTX 4090 via :8002"
    est = len(texts) * CPU_SECONDS_PER_TEXT + CPU_LOAD_SECONDS
    print(f"[research] :8002 not serving; CPU embed estimate {est:.0f}s for {len(texts)} texts "
          f"(gate {CPU_GATE_SECONDS}s): {'allowed' if est < CPU_GATE_SECONDS else 'REFUSED'}", flush=True)
    if est >= CPU_GATE_SECONDS or not pathlib.Path(CPU_EMBEDDER).exists():
        raise SystemExit("no embedder inside the rules: put the card in embed mode (tools/embed_2048_window.sh)")
    t0 = time.time()
    res = subprocess.run([CPU_PYTHON, CPU_EMBEDDER, "--stdio"], input=json.dumps(texts).encode(),
                         capture_output=True, timeout=CPU_GATE_SECONDS)
    if res.returncode != 0:
        raise SystemExit("CPU embedder failed: " + res.stderr.decode("utf-8", "replace")[-400:])
    vecs = np.asarray(json.loads(res.stdout.decode("utf-8")), np.float32)
    print(f"[research] CPU embed done in {time.time() - t0:.0f}s", flush=True)
    return _truncate(vecs), "CPU Qwen3-Embedding-8B (bartholdi_embed_cpu.py)"


def query_vectors(questions: list[dict], instruction: str) -> tuple[dict[str, np.ndarray], dict]:
    """Cached vectors for every question; embeds only the misses."""
    db = lancedb.connect(LAKEHOUSE)
    names = db.list_tables()
    names = set(names.tables) if hasattr(names, "tables") else set(names)
    cache: dict[str, dict] = {}
    if QUERIES_TABLE in names:
        for r in db.open_table(QUERIES_TABLE).search().select(["query_sha", "vector", "device", "embedded_at"]).limit(10000).to_list():
            cache[r["query_sha"]] = r
    out, misses = {}, []
    for q in questions:
        s = query_sha(instruction, q["question"])
        if s in cache:
            out[q["question_id"]] = np.asarray(cache[s]["vector"], np.float32)
        else:
            misses.append(q)
    info = {"cached": len(questions) - len(misses), "embedded": len(misses), "device": "cache"}
    if misses:
        vecs, device = embed_texts([instruction + q["question"] for q in misses])
        stamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
        rows = []
        for q, v in zip(misses, vecs):
            out[q["question_id"]] = v
            rows.append({"query_sha": query_sha(instruction, q["question"]), "question_id": q["question_id"],
                         "question": q["question"], "instruction": instruction, "model": HF_MODEL, "dim": DIM,
                         "device": device, "embedded_at": stamp, "vector": v.astype(np.float16)})
        flat = pa.array(np.stack([r["vector"] for r in rows]).ravel(), type=pa.float16())
        cols = {k: pa.array([r[k] for r in rows]) for k in ("query_sha", "question_id", "question", "instruction", "model", "device", "embedded_at")}
        cols["dim"] = pa.array([r["dim"] for r in rows], pa.int32())
        cols["vector"] = pa.FixedSizeListArray.from_arrays(flat, DIM)
        tbl = pa.Table.from_pydict(cols)
        if QUERIES_TABLE in names:
            db.open_table(QUERIES_TABLE).merge_insert("query_sha").when_matched_update_all().when_not_matched_insert_all().execute(tbl)
        else:
            db.create_table(QUERIES_TABLE, tbl)
        info["device"] = device
    return out, info


def search(vec: np.ndarray, k: int = 12) -> list[dict]:
    db = lancedb.connect(LAKEHOUSE)
    t = db.open_table("embeddings")
    where = "source_table IN (" + ", ".join(f"'{s}'" for s in PRIMARY_TABLES) + ")"
    hits = (t.search(vec.astype(np.float32).tolist(), vector_column_name="vector").where(where, prefilter=True)
            .metric("cosine").limit(k)
            .select(["embed_id", "source_table", "source_id", "kind", "title", "locator", "occurred_at", "text", "text_sha256", "_distance"])
            .to_list())
    out = []
    for rank, h in enumerate(hits, start=1):
        d = float(h.get("_distance", 0.0))
        out.append({"rank": rank, "score": round(1.0 - d, 4), "embed_id": h["embed_id"], "source_table": h["source_table"],
                    "source_id": h["source_id"], "kind": h["kind"], "title": h["title"], "locator": h["locator"],
                    "occurred_at": h["occurred_at"], "text": h["text"], "text_sha256": h["text_sha256"]})
    return out
