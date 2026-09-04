#!/usr/bin/env python3
"""Build the Billecart artifact database: one parquet file, one row per citable unit.

A unit is one thing a requirement can cite: a numbered email item (E4), a slide
(D6), a transcript segment (T:20). Every row carries the origin artifact's path
and sha256 from corpus/MANIFEST.json, the locator inside it, and the verbatim
text, so a citation resolves to bytes that still exist on this machine.

The rule the table enforces: a row is GROUNDED when its text is a verbatim span
of a primary artifact. Nothing here is paraphrased. A requirement that cannot
quote a row of this table verbatim is a requirement somebody invented, and
tools/requirements.py refuses to write it.

    ~/.venvs/billecart/bin/python tools/artifacts_parquet.py

Writes artifacts/billecart_artifacts.parquet and artifacts/GROUNDING.md.
Idempotent: same corpus, same rows, same text hashes.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
from datetime import datetime, timezone

import pyarrow as pa
import pyarrow.parquet as pq

REPO = pathlib.Path(__file__).resolve().parent.parent
CORPUS = REPO / "corpus"
ARTIFACTS = REPO / "artifacts"
PIPELINE_VERSION = "1.0.0"
NOW = datetime.now(timezone.utc).isoformat(timespec="seconds")

MANIFEST = json.loads((CORPUS / "MANIFEST.json").read_text("utf-8"))
SOURCES = MANIFEST["sources"]

rows: list[dict] = []


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def add(**kw) -> None:
    row = {
        "unit_id": "", "kind": "source_segment", "source_key": "", "artifact_title": "",
        "artifact_path": "", "artifact_sha256": "", "artifact_type": "",
        "authority_rank": 9, "locator": "", "title": "", "text": "", "lang": "",
        "occurred_at": "", "author": "", "speaker": "",
        "grounded": False, "grounding_method": "", "grounding_detail": "",
        "text_sha256": "", "chars": 0, "ingested_at": NOW, "pipeline_version": PIPELINE_VERSION,
    }
    row.update(kw)
    row["text_sha256"] = sha256_text(row["text"])
    row["chars"] = len(row["text"])
    rows.append(row)


def meta(key: str) -> dict:
    s = SOURCES[key]
    return {"source_key": key, "artifact_title": s["title"], "artifact_path": s["origin_path"],
            "artifact_sha256": s["origin_sha256"], "authority_rank": s["authority"],
            "occurred_at": s.get("occurred_at") or ""}


def text(key: str) -> str:
    return (CORPUS / SOURCES[key]["corpus_file"]).read_text("utf-8")


# ---------------------------------------------------------------- the email
def add_email() -> None:
    m = meta("E")
    body = text("E")
    head, _, rest = body.partition("===== E1 =====")
    add(unit_id="E0", locator="header", title="email header", text=head.strip(), lang="en",
        artifact_type="eml", author=SOURCES["E"]["meta"]["author"], grounded=True,
        grounding_method="verbatim_span", grounding_detail="RFC 5322 headers of the .eml", **m)
    parts = re.split(r"=====\s*E(\d+)\s*=====", "===== E1 =====" + rest)
    for i in range(1, len(parts), 2):
        n, item = parts[i], parts[i + 1].strip()
        add(unit_id=f"E{n}", locator=f"item {n}", title=item.splitlines()[0][:80], text=item,
            lang="en", artifact_type="eml", author=SOURCES["E"]["meta"]["author"],
            speaker="François Hoehlinger", grounded=bool(item), grounding_method="verbatim_span",
            grounding_detail=f"paragraph {n} of the email body, signature excluded", **m)


# ----------------------------------------------------------------- the deck
def add_deck() -> None:
    m = meta("D")
    parts = re.split(r"=====\s*SLIDE\s+(\d+)\s*=====", text("D"))
    for i in range(1, len(parts), 2):
        n, body = parts[i], parts[i + 1].strip()
        title = body.splitlines()[0] if body else ""
        add(unit_id=f"D{n}", locator=f"slide {n}", title=title, text=body, lang="fr",
            artifact_type="pptx", author="Bartholdi Labs (PptxGenJS, François's side)",
            grounded=bool(body), grounding_method="verbatim_span",
            grounding_detail=f"slide {n} text runs in shape order; images noted as [image ...]", **m)


# ----------------------------------------------------------- the transcript
SEG = re.compile(r"^T:(\d+) \[(\d\d:\d\d:\d\d)\] (Travis|François): (.*)$")


def add_transcript() -> None:
    m = meta("T")
    for line in text("T").splitlines():
        g = SEG.match(line)
        if not g:
            continue
        n, at, who, said = g.groups()
        add(unit_id=f"T:{n}", locator=f"segment {n} at {at}", title=said[:80], text=said.strip(),
            lang="en", artifact_type="transcript", author="live-transcribe faster-whisper distil-large-v3",
            speaker=who, grounded=True, grounding_method="verbatim_span",
            grounding_detail=f"segment {n} of session 20260903-110738, ASR confidence medium, "
                             f"'François' is the mixed far end", **m)


SCHEMA = pa.schema([
    ("unit_id", pa.string()), ("kind", pa.string()), ("source_key", pa.string()),
    ("artifact_title", pa.string()), ("artifact_path", pa.string()),
    ("artifact_sha256", pa.string()), ("artifact_type", pa.string()),
    ("authority_rank", pa.int32()), ("locator", pa.string()), ("title", pa.string()),
    ("text", pa.string()), ("lang", pa.string()), ("occurred_at", pa.string()),
    ("author", pa.string()), ("speaker", pa.string()), ("grounded", pa.bool_()),
    ("grounding_method", pa.string()), ("grounding_detail", pa.string()),
    ("text_sha256", pa.string()), ("chars", pa.int32()), ("ingested_at", pa.string()),
    ("pipeline_version", pa.string()),
])


def main() -> int:
    ARTIFACTS.mkdir(exist_ok=True)
    add_email()
    add_deck()
    add_transcript()
    ids = [r["unit_id"] for r in rows]
    assert len(ids) == len(set(ids)), "duplicate unit ids"
    table = pa.Table.from_pylist(rows, schema=SCHEMA)
    pq.write_table(table, ARTIFACTS / "billecart_artifacts.parquet")
    by_src = {}
    for r in rows:
        by_src.setdefault(r["source_key"], []).append(r)
    lines = ["# Grounding of the Billecart artifact database", "",
             f"Built {NOW} by tools/artifacts_parquet.py, pipeline {PIPELINE_VERSION}.",
             f"{len(rows)} citable units, {sum(1 for r in rows if r['grounded'])} grounded, "
             f"{sum(1 for r in rows if not r['grounded'])} not grounded.", "",
             "| source | authority | units | origin | sha256 |", "| --- | --- | --- | --- | --- |"]
    for k, rs in by_src.items():
        s = SOURCES[k]
        lines.append(f"| {k} | {s['authority']} | {len(rs)} | {pathlib.Path(s['origin_path']).name} | "
                     f"{s['origin_sha256'][:16]} |")
    lines += ["", "Unit id forms: `E<n>` email item, `D<n>` slide, `T:<n>` transcript segment.",
              "Every row is a verbatim span; nothing is paraphrased. A row that is empty is",
              "reported as not grounded rather than dropped."]
    ungrounded = [r["unit_id"] for r in rows if not r["grounded"]]
    if ungrounded:
        lines += ["", "Not grounded: " + ", ".join(ungrounded)]
    (ARTIFACTS / "GROUNDING.md").write_text("\n".join(lines) + "\n", "utf-8")
    print(f"{len(rows)} units: " + ", ".join(f"{k}={len(v)}" for k, v in by_src.items()))
    print("wrote artifacts/billecart_artifacts.parquet and artifacts/GROUNDING.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
