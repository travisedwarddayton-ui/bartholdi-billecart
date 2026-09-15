#!/usr/bin/env python3
"""One 2048-d embedding table over everything we hold for Billecart, on the 4090.

Written 2026-09-15 on Travis's instruction "build a tenant for it. create 2k
embeddings of the material on our local GPU (swap models as needed)". The tenant
`Billecart` already exists (created 2026-09-04 on his instruction), so this adds
ONE table to it, `embeddings`, rather than a second tenant: one client, one
tenant (the one lakehouse rule). The material is what the 2026-09-15 inventory
listed:

  Billecart.artifacts       150 citable units (email E, deck D, call T)
  Billecart.requirements     93 verified requirements (actors, drivers, FR, DR, OQ)
  Billecart.qaw_scenarios    20 SEI QAW scenarios
  Billecart.source_facts     merchant page facts that matched a brand (snippet >= 40 chars)
  repo documents             BRIEF, README, documents/*.md, chunked on headings
  Bartholdi.mail_attachments the EN v2 deck (4 Sep) and the 15 page Luxe deck sent to
                             the client (13 Sep); the FR pptx.pdf is skipped because
                             the same FR deck is already the D units
  Bartholdi.conversations    the 13 Sep mail to the client and François's forward
                             note of 4 Sep; the 4 Sep email itself is the E units;
                             calendar invite and acceptance rows carry no content

Vectors: Qwen/Qwen3-Embedding-8B served by vLLM on :8002 (GPU only; this script
refuses to run without it and never falls back to CPU), 4096-d output truncated to
the first 2048 dimensions and L2 normalised, stored float16. That is the same MRL
treatment the Apostles tenant uses (app/lakehouse/writer.py), so the two spaces
are directly comparable. Query side: Qwen3-Embedding expects an instruction on the
QUERY only ("Instruct: <task>\nQuery: <text>"), documents are embedded raw. The
`text` column is the raw chunk; `embed_text` is exactly what was embedded.

    ~/.venvs/billecart/bin/python tools/embed_2048.py --dry-run     # counts, no GPU
    ~/.venvs/billecart/bin/python tools/embed_2048.py --embed       # needs :8002 up

Idempotent: merge_insert on embed_id; a row whose embed_text_sha256 is unchanged
keeps the vector it already paid for (and its embedded_at, device and run_id).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time

import lancedb
import numpy as np
import pyarrow as pa
import requests

REPO = pathlib.Path(__file__).resolve().parent.parent
LAKEHOUSE = pathlib.Path("/mnt/projects/Deathstar-Lakehouse/lance")
TENANT = "Billecart"
TABLE = "embeddings"
EMBED_URL = "http://127.0.0.1:8002/v1/embeddings"
MODELS_URL = "http://127.0.0.1:8002/v1/models"
SERVED_MODEL = "qwen3-embedding-8b"
HF_MODEL = "Qwen/Qwen3-Embedding-8B"
DIM = 2048
SOURCE_DIM = 4096
METHOD = "mrl_truncate_first_2048_l2norm_fp16"
PIPELINE_VERSION = "1.0.0"
CHUNK_CHARS = 1800          # a chunk of repo prose; well under the 8192 token limit
BATCH = 16
QUERY_INSTRUCTION = ("Instruct: Given a question about the Billecart Lovers pilot, "
                     "retrieve the passages that answer it\nQuery: ")

SCHEMA = pa.schema([
    pa.field("embed_id", pa.string()),            # "<source_table>:<source_id>:<chunk_ix>"
    pa.field("source_tenant", pa.string()),       # Billecart | Bartholdi | repo
    pa.field("source_table", pa.string()),        # artifacts | requirements | ... | repo_documents
    pa.field("source_id", pa.string()),           # unit_id, requirement_id, attachment_id, path
    pa.field("chunk_ix", pa.int32()),
    pa.field("n_chunks", pa.int32()),
    pa.field("kind", pa.string()),                # evidence_unit | requirement | qaw_scenario | source_fact | deck_page | email | document_section
    pa.field("title", pa.string()),
    pa.field("locator", pa.string()),             # slide, page, segment, heading path, brand@source
    pa.field("occurred_at", pa.string()),
    pa.field("lang", pa.string()),
    pa.field("text", pa.string()),                # the raw material, verbatim
    pa.field("text_sha256", pa.string()),
    pa.field("chars", pa.int32()),
    pa.field("embed_text", pa.string()),          # exactly what went to the model
    pa.field("embed_text_sha256", pa.string()),
    pa.field("vector", pa.list_(pa.float16(), DIM)),
    pa.field("embed_model", pa.string()),
    pa.field("embed_served_as", pa.string()),
    pa.field("embed_dim", pa.int32()),
    pa.field("embed_source_dim", pa.int32()),
    pa.field("embed_method", pa.string()),
    pa.field("embed_device", pa.string()),        # nvidia-smi name of the card that produced it
    pa.field("embed_endpoint", pa.string()),
    pa.field("embedded_at", pa.string()),
    pa.field("run_id", pa.string()),
    pa.field("pipeline_version", pa.string()),
])


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def row(source_tenant, source_table, source_id, chunk_ix, n_chunks, kind, title, locator,
        occurred_at, lang, text, embed_text):
    text = text.strip()
    embed_text = embed_text.strip()
    return {
        "embed_id": f"{source_table}:{source_id}:{chunk_ix}",
        "source_tenant": source_tenant, "source_table": source_table, "source_id": str(source_id),
        "chunk_ix": int(chunk_ix), "n_chunks": int(n_chunks), "kind": kind, "title": title or "",
        "locator": locator or "", "occurred_at": occurred_at or "", "lang": lang or "",
        "text": text, "text_sha256": sha(text), "chars": len(text),
        "embed_text": embed_text, "embed_text_sha256": sha(embed_text),
    }


# ---------------------------------------------------------------- collectors

def lance_rows(db, table, cols, where=None, limit=100000):
    q = db.open_table(table).search().select(cols).limit(limit)
    if where:
        q = q.where(where)
    return q.to_list()


def collect_billecart(db):
    out = []
    for r in lance_rows(db, "artifacts", ["unit_id", "source_key", "locator", "title", "text", "lang",
                                          "occurred_at", "speaker", "author", "artifact_type"]):
        who = r.get("speaker") or r.get("author") or ""
        head = f"{r['title']} [{r['source_key']} {r['locator']}]" + (f" {who}:" if who else "")
        out.append(row(TENANT, "artifacts", r["unit_id"], 0, 1, "evidence_unit", r["title"], r["locator"],
                       r["occurred_at"], r["lang"], r["text"], f"{head}\n{r['text']}"))
    for r in lance_rows(db, "requirements", ["requirement_id", "group", "category", "title", "statement",
                                             "acceptance_criterion", "status", "derivation",
                                             "evidence_quotes", "capture_date"]):
        quotes = [q for q in (list(r.get("evidence_quotes") or [])) if q]
        text = f"{r['requirement_id']} {r['title']}\n{r['statement']}"
        if r.get("acceptance_criterion"):
            text += f"\nAcceptance: {r['acceptance_criterion']}"
        if quotes:
            text += "\nEvidence: " + " | ".join(quotes)
        head = f"Requirement {r['requirement_id']} ({r['group']}/{r['category']}, {r['status']}, {r['derivation']})"
        out.append(row(TENANT, "requirements", r["requirement_id"], 0, 1, "requirement", r["title"],
                       f"{r['group']}/{r['category']}", r.get("capture_date") or "", "en", text, f"{head}\n{text}"))
    for r in lance_rows(db, "qaw_scenarios", ["scenario_id", "quality_attribute", "title", "stimulus",
                                              "source_of_stimulus", "environment", "response",
                                              "response_measure", "workshop_date"]):
        text = (f"{r['scenario_id']} {r['title']}\nQuality attribute: {r['quality_attribute']}\n"
                f"Stimulus: {r['stimulus']} (source: {r['source_of_stimulus']})\n"
                f"Environment: {r['environment']}\nResponse: {r['response']}\n"
                f"Measure: {r['response_measure']}")
        out.append(row(TENANT, "qaw_scenarios", r["scenario_id"], 0, 1, "qaw_scenario", r["title"],
                       r["quality_attribute"], r.get("workshop_date") or "", "en", text,
                       f"QAW scenario {r['scenario_id']}\n{text}"))
    facts = lance_rows(db, "source_facts", ["fact_id", "source_id", "brand", "matched", "snippet",
                                            "fetched_at", "locator", "account_name", "market"],
                       where="matched = true")
    for r in facts:
        snip = (r.get("snippet") or "").strip()
        if len(snip) < 40:
            continue
        text = f"{r.get('account_name') or r['source_id']} ({r['market']}), {r['brand']}: {snip}"
        out.append(row(TENANT, "source_facts", r["fact_id"], 0, 1, "source_fact",
                       r.get("account_name") or r["source_id"], f"{r['brand']}@{r['source_id']} {r.get('locator') or ''}",
                       r.get("fetched_at") or "", "en", text, f"Merchant catalogue fact\n{text}"))
    return out


HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


def chunk_markdown(md: str, doc_title: str):
    """Sections by heading, each split on blank lines into <= CHUNK_CHARS pieces.
    Yields (heading_path, chunk_text)."""
    path = [doc_title]
    buf = []
    sections = []

    def flush():
        body = "\n".join(buf).strip()
        if body:
            sections.append((" > ".join(path), body))
        buf.clear()

    for line in md.splitlines():
        m = HEADING.match(line)
        if m:
            flush()
            level = len(m.group(1))
            path = path[:max(1, level)] if level <= len(path) else path + [None] * (level - len(path))
            path = path[:level]
            while len(path) < level:
                path.append("")
            if level == 1:
                path = [m.group(2).strip()]
            else:
                path[level - 1] = m.group(2).strip()
            continue
        buf.append(line)
    flush()

    for hp, body in sections:
        if len(body) <= CHUNK_CHARS:
            yield hp, body
            continue
        piece, size = [], 0
        for para in re.split(r"\n\s*\n", body):
            para = para.strip()
            if not para:
                continue
            if size + len(para) > CHUNK_CHARS and piece:
                yield hp, "\n\n".join(piece)
                piece, size = [], 0
            while len(para) > CHUNK_CHARS:        # one enormous paragraph or table
                yield hp, para[:CHUNK_CHARS]
                para = para[CHUNK_CHARS:]
            piece.append(para)
            size += len(para)
        if piece:
            yield hp, "\n\n".join(piece)


def collect_repo():
    out = []
    files = [REPO / "BRIEF.md", REPO / "README.md"] + sorted((REPO / "documents").glob("*.md"))
    for f in files:
        rel = str(f.relative_to(REPO))
        md = f.read_text(encoding="utf-8")
        title = next((HEADING.match(l).group(2).strip() for l in md.splitlines() if HEADING.match(l)), f.stem)
        m = re.search(r"(\d{8})", f.name)
        occurred = f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:]}" if m else \
            dt.datetime.fromtimestamp(f.stat().st_mtime, dt.timezone.utc).date().isoformat()
        chunks = list(chunk_markdown(md, title))
        for i, (hp, body) in enumerate(chunks):
            out.append(row("repo", "repo_documents", rel, i, len(chunks), "document_section", title, hp,
                           occurred, "en", body, f"{rel} | {hp}\n{body}"))
    return out


PPTX_BOILERPLATE = {"Click to edit Master text styles", "Second level", "Third level", "Fourth level",
                    "Fifth level", "‹#›"}


def chunk_plain(text: str):
    piece, size = [], 0
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if size + len(para) > CHUNK_CHARS and piece:
            yield "\n\n".join(piece)
            piece, size = [], 0
        while len(para) > CHUNK_CHARS:
            yield para[:CHUNK_CHARS]
            para = para[CHUNK_CHARS:]
        piece.append(para)
        size += len(para)
    if piece:
        yield "\n\n".join(piece)


def collect_bartholdi(bdb):
    out = []
    atts = lance_rows(bdb, "mail_attachments", ["attachment_id", "filename", "text", "text_method",
                                                 "occurred_at", "subject"],
                      where="filename LIKE 'Billecart%'")
    for a in atts:
        fn = a["filename"]
        txt = a.get("text") or ""
        if fn.endswith(".pptx.pdf"):
            continue      # same FR deck as the D units, rendered twice
        if fn.endswith(".pdf"):
            pages = [p for p in txt.split("\x0c")]
            pages = [(i + 1, p.strip()) for i, p in enumerate(pages) if p.strip()]
            for k, (pno, body) in enumerate(pages):
                out.append(row("Bartholdi", "mail_attachments", a["attachment_id"], k, len(pages), "deck_page",
                               fn, f"page {pno}", a["occurred_at"], "fr", body, f"{fn} | page {pno}\n{body}"))
        elif fn.endswith(".pptx"):
            lines = [l for l in txt.splitlines() if l.strip() not in PPTX_BOILERPLATE
                     and not re.fullmatch(r"\s*\d{1,2}(/\d{1,2}/\d{2,4})?\s*", l)]
            clean = "\n".join(lines)
            chunks = list(chunk_plain(clean.replace("\n", "\n\n")))
            for k, body in enumerate(chunks):
                out.append(row("Bartholdi", "mail_attachments", a["attachment_id"], k, len(chunks), "deck_page",
                               fn, f"part {k + 1}", a["occurred_at"], "en", body, f"{fn} | part {k + 1}\n{body}"))
    convs = lance_rows(bdb, "conversations", ["conversation_id", "subject", "occurred_at", "from_addr",
                                              "to_addrs", "cc_addrs", "body_clean", "body"],
                       where="subject LIKE '%Billecart%'")
    for c in convs:
        subj = c["subject"] or ""
        body = (c.get("body_clean") or c.get("body") or "")
        if subj.startswith("Fwd:"):
            body = body.split("---------- Forwarded message", 1)[0]
        elif subj.startswith("Re: Billecart-Salmon x Bartholdi Labs"):
            pass
        else:
            continue      # the 4 Sep email is the E units; invite and acceptance carry no content
        body = body.replace("\xa0", " ").strip()
        if len(body) < 40:
            continue
        head = f"Email: {subj} | from {c['from_addr']} to {c['to_addrs']} cc {c.get('cc_addrs') or ''} | {c['occurred_at']}"
        chunks = list(chunk_plain(body))
        for k, ch in enumerate(chunks):
            out.append(row("Bartholdi", "conversations", c["conversation_id"], k, len(chunks), "email", subj,
                           f"from {c['from_addr']}", c["occurred_at"], "fr" if "Bonjour" in body else "en",
                           ch, f"{head}\n{ch}"))
    return out


# ---------------------------------------------------------------- GPU embed

def gpu_name() -> str:
    r = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True)
    return r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else ""


def assert_embedder_on_gpu() -> str:
    """Fail closed: the embedder must be the vLLM pooling server on :8002, on the card."""
    try:
        ids = [m["id"] for m in requests.get(MODELS_URL, timeout=5).json()["data"]]
    except Exception as e:
        sys.exit(f"REFUSING: :8002 is not serving ({e}). Put the card in embed mode first; no CPU fallback.")
    if SERVED_MODEL not in ids:
        sys.exit(f"REFUSING: :8002 serves {ids}, not {SERVED_MODEL}")
    apps = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name", "--format=csv,noheader"],
                          capture_output=True, text=True).stdout
    on_card = False
    for line in apps.strip().splitlines():
        pid = line.split(",")[0].strip()
        try:
            cmd = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
        except Exception:
            cmd = line
        if "vllm" in cmd.lower() and ("Qwen3-Embedding" in cmd or "8002" in cmd) or "VLLM::EngineCore" in line:
            on_card = True
    if not on_card:
        sys.exit("REFUSING: no vLLM process holds the GPU; the embedder is not on the card.")
    name = gpu_name()
    if "NVIDIA" not in name:
        sys.exit(f"REFUSING: device is {name!r}, not the NVIDIA card")
    return name


def embed_batch(texts):
    r = requests.post(EMBED_URL, json={"model": SERVED_MODEL, "input": texts}, timeout=180)
    r.raise_for_status()
    data = sorted(r.json()["data"], key=lambda d: d["index"])
    arr = np.asarray([d["embedding"] for d in data], dtype=np.float32)
    if arr.shape != (len(texts), SOURCE_DIM):
        sys.exit(f"REFUSING: model returned shape {arr.shape}, expected ({len(texts)}, {SOURCE_DIM})")
    cut = arr[:, :DIM]
    norms = np.linalg.norm(cut, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (cut / norms).astype(np.float16)


def to_arrow(rows):
    vec = np.stack([r["vector"] for r in rows]).astype(np.float16)
    flat = pa.array(vec.ravel(), type=pa.float16())
    vcol = pa.FixedSizeListArray.from_arrays(flat, DIM)
    cols = {}
    for f in SCHEMA:
        if f.name == "vector":
            cols[f.name] = vcol
        else:
            cols[f.name] = pa.array([r[f.name] for r in rows], type=f.type)
    return pa.Table.from_pydict(cols, schema=SCHEMA)


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dry-run", action="store_true", help="collect and count; write nothing")
    g.add_argument("--embed", action="store_true", help="embed on :8002 and merge into Billecart.embeddings")
    args = ap.parse_args()

    db = lancedb.connect(LAKEHOUSE / TENANT)
    bdb = lancedb.connect(LAKEHOUSE / "Bartholdi")
    rows = collect_billecart(db) + collect_repo() + collect_bartholdi(bdb)
    ids = [r["embed_id"] for r in rows]
    assert len(ids) == len(set(ids)), "duplicate embed_id"

    by_table = {}
    for r in rows:
        by_table[r["source_table"]] = by_table.get(r["source_table"], 0) + 1
    chars = sum(r["chars"] for r in rows)
    print(f"{len(rows)} rows, {chars} chars, max chunk {max(r['chars'] for r in rows)} chars")
    for k, v in sorted(by_table.items()):
        print(f"  {k:20s} {v}")

    existing = {}
    names = db.list_tables()
    names = set(names.tables) if hasattr(names, "tables") else set(names)
    if TABLE in names:
        for r in db.open_table(TABLE).search().select(
                ["embed_id", "embed_text_sha256", "vector", "embedded_at", "embed_device", "run_id",
                 "embed_model", "embed_served_as", "embed_dim", "embed_source_dim", "embed_method",
                 "embed_endpoint", "pipeline_version"]).limit(1000000).to_list():
            existing[r["embed_id"]] = r
    todo = [i for i, r in enumerate(rows)
            if existing.get(r["embed_id"], {}).get("embed_text_sha256") != r["embed_text_sha256"]
            or existing.get(r["embed_id"], {}).get("vector") is None]
    print(f"{len(todo)} to embed, {len(rows) - len(todo)} vectors preserved, "
          f"{len(set(existing) - set(ids))} stale rows in the table would remain (not deleted)")
    if args.dry_run:
        return 0

    device = assert_embedder_on_gpu()
    run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    t0 = time.time()
    done = 0
    for s in range(0, len(todo), BATCH):
        idx = todo[s:s + BATCH]
        vecs = embed_batch([rows[i]["embed_text"] for i in idx])
        stamp = now_iso()
        for k, i in enumerate(idx):
            rows[i].update(vector=vecs[k], embed_model=HF_MODEL, embed_served_as=SERVED_MODEL, embed_dim=DIM,
                           embed_source_dim=SOURCE_DIM, embed_method=METHOD, embed_device=device,
                           embed_endpoint=EMBED_URL, embedded_at=stamp, run_id=run_id,
                           pipeline_version=PIPELINE_VERSION)
        done += len(idx)
        print(f"  embedded {done}/{len(todo)}  {time.time() - t0:.1f}s", flush=True)
    elapsed = time.time() - t0
    todo_set = set(todo)
    for i, r in enumerate(rows):
        if i in todo_set:
            continue
        e = existing[r["embed_id"]]
        r.update(vector=np.asarray(e["vector"], dtype=np.float16), embed_model=e["embed_model"],
                 embed_served_as=e["embed_served_as"], embed_dim=e["embed_dim"], embed_source_dim=e["embed_source_dim"],
                 embed_method=e["embed_method"], embed_device=e["embed_device"], embed_endpoint=e["embed_endpoint"],
                 embedded_at=e["embedded_at"], run_id=e["run_id"], pipeline_version=e["pipeline_version"])

    out = to_arrow(rows)
    if TABLE in names:
        db.open_table(TABLE).merge_insert("embed_id").when_matched_update_all() \
            .when_not_matched_insert_all().execute(out)
        action = "merged"
    else:
        db.create_table(TABLE, out)
        action = "created"
    n = db.open_table(TABLE).count_rows()
    (LAKEHOUSE / TENANT / ".embedder").write_text(
        f"table embeddings: {HF_MODEL} served as {SERVED_MODEL} on :8002 (vLLM pooling), {METHOD}, dim {DIM}\n"
        f"query instruction: {QUERY_INSTRUCTION!r}\n"
        f"other tables (artifacts, requirements, qaw_*): 4096-d float32, same model, CPU, no truncation\n")
    log = {"run_id": run_id, "action": action, "rows": len(rows), "embedded": len(todo),
           "preserved": len(rows) - len(todo), "table_rows": n, "device": device, "model": HF_MODEL,
           "dim": DIM, "method": METHOD, "seconds": round(elapsed, 1), "by_table": by_table,
           "chars": chars, "finished_at": now_iso()}
    (REPO / "logs").mkdir(exist_ok=True)
    (REPO / "logs" / f"embed_2048_{run_id}.json").write_text(json.dumps(log, indent=2))
    print(json.dumps(log, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
