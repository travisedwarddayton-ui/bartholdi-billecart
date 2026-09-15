# Embeddings, 2026-09-15: one 2048-d table over everything held for Billecart

## The instruction and the decision

Travis, 2026-09-15, after the inventory of what the box holds for Billecart: "we need to
build a tenant for it. create 2k embeddings of the material on our local GPU (swap models
as needed)".

The tenant `Billecart` already exists in the one lakehouse, created 2026-09-04 on his
instruction of that day. One client, one tenant: this work adds ONE table to it,
`Billecart.embeddings`, and creates no second tenant. "2k" is read as 2048 dimensions,
the width the Apostles tenant settled on (MRL truncation of the same model, fp16), and
not as a count: the material is 488 chunks.

## What is in the table

One row per chunk. `text` is the raw material, verbatim; `embed_text` is exactly what was
sent to the model (a one line provenance head, then the text), so a query can be compared
against the same shape.

| source | rows | what a row is |
| --- | --- | --- |
| `Billecart.artifacts` | 150 | one citable unit: email item (E), deck slide (D), call segment (T) |
| `Billecart.requirements` | 93 | one requirement with its acceptance criterion and evidence quotes |
| `Billecart.qaw_scenarios` | 20 | one SEI QAW scenario, stimulus to measure |
| `Billecart.source_facts` | 75 | one merchant catalogue fact that matched a brand (snippet of 40 chars or more) |
| repo documents | 127 | a heading section of `BRIEF.md`, `README.md` or `documents/*.md`, split at 1800 chars on paragraph boundaries |
| `Bartholdi.mail_attachments` | 20 | a page of the 15 page deck sent to the client on 13 Sep, or a part of the English v2 deck of 4 Sep |
| `Bartholdi.conversations` | 3 | the 13 Sep mail to Hélène Landais and Maxence Mauduit (2 chunks), François's forward note of 4 Sep |

Left out on purpose, and why:

* `BillecartLovers_UKPilot_Deck_04Sept2026_FR.pptx.pdf`: the same French deck as the D
  units, rendered a second time by pdftotext.
* the 4 Sep email row of `Bartholdi.conversations`: it is the E units.
* the calendar invitation and the acceptance: no content beyond the subject line.
* `poc/registry/*.json`, `poc/data/client_input_UK.csv`, the corpus renders and the
  transcript JSON: configuration or a second copy of what the artifacts table already holds.
* `source_facts` rows with `matched = false` or a snippet under 40 chars: "searched, no
  match" carries nothing to retrieve.

## How the vectors were made

* Model: `Qwen/Qwen3-Embedding-8B`, served by vLLM in pooling mode on `:8002`
  (`/mnt/projects/dev/framework-graph/serve_embed.sh`), on the RTX 4090. The script
  refuses to run unless `:8002` answers with that model and a vLLM process holds the
  card; there is no CPU fallback, by the GPU rule. `embed_device` on every row is the
  card's name as nvidia-smi reports it.
* Width: the model returns 4096 floats; the first 2048 are kept and L2 normalised, stored
  float16. That is the same MRL treatment as `~/code/Apostles/app/lakehouse/writer.py`,
  so vectors here and in `Apostles` are directly comparable. The other Billecart tables
  keep their 4096-d float32 vectors from the CPU run of 4 Sep; both come from the same
  model, so a 4096-d query truncated the same way searches this table too.
* Query side: Qwen3-Embedding takes an instruction on the query only. The instruction to
  use is recorded in `/mnt/projects/Deathstar-Lakehouse/lance/Billecart/.embedder`.
  Documents were embedded without instruction.
* Idempotent: `merge_insert` on `embed_id`; a row whose `embed_text_sha256` has not
  changed keeps its vector, `embedded_at`, device and `run_id`. Rows that disappear from
  the sources are not deleted (the script reports how many would be stale).

## The GPU window

`tools/embed_2048_window.sh` is the whole sequence, in this order, with no other path:

1. refuse if blender, ffmpeg, melt, kdenlive or comfyui holds the card (a render outranks
   this job, as in `model.sh`);
2. `systemctl stop vllm-chat.service beta-asr.service`, through systemd and never
   `kill -9`: `vllm-chat` is `Restart=always` with an `ExecStartPre` that waits at most
   300 s for VRAM and then starts anyway, so a raw kill would bring chat back beside the
   embedder within minutes;
3. wait until more than 18000 MiB is free, launch `serve_embed.sh`, wait for `:8002`;
4. `tools/embed_2048.py --embed`;
5. stop the embedder, wait for the card, `systemctl start vllm-chat.service`, which
   `Wants=beta-asr.service` and so restores the Beta recogniser with it; wait for `:8000`.

The Beta demonstration had no request in the 12 hours before the window (journal of
`beta-bff` and `beta-asr`), which is why stopping the recogniser for a few minutes was
taken as within "swap models as needed".

## Measured, run `20260915T101233Z`

| figure | value | how |
| --- | --- | --- |
| rows written | 488 | `logs/embed_2048_20260915T101233Z.json`, table created |
| characters embedded | 267,118 | same log |
| largest chunk | 5,596 chars (page 14 of the 13 Sep deck) | dry run |
| embed time on the 4090 | 8.6 s for 488 chunks (16 per request) | same log |
| device on every row | NVIDIA GeForce RTX 4090 | `embed_device` column |
| vector | fixed_size_list<halffloat>[2048], norms 0.9999 to 1.0001, no NaN | verified from the lakehouse's own venv (lancedb 0.34) |
| window, stop chat to embedder ready | 37 s (10:11:56 to 10:12:33 UTC) | `logs/embed_2048_window_20260915T101156Z.log` |
| window, embed done to chat restart issued | 2 s | same log |
| Beta demonstration requests in the 12 h before | 0 | journal of `beta-bff` and `beta-asr` |

Semantic check, cosine over the stored vectors: the nearest rows to the QAW scenario "a
partner tries to hand over its guest list" are the same scenario's section in
`QAW_20260904.md` (0.874), the sibling privacy scenario QAW-002 (0.753) and FR18 "the
partner holds its list" (0.712); the nearest row to slide D10 "Garde-fous" is the
matching page of the 15 page client deck (0.946); the nearest row to the 13 Sep mail to
the client is its own second chunk, then the Who is who table of the brief.

One side effect fixed on the way: DuckDB cannot import Arrow float16, so the lakehouse's
`connect_sql` failed on any database holding an fp16 vector table (Apostles had been in
that state since July). `lakehouse.py` now casts half floats to float32 when it registers
the views; the Lance tables are untouched. Also seen, not touched: the Bartholdi DuckDB
catalog file is locked by a long running python process (pid 1999), so
`lakehouse.py Bartholdi ...` fails independently of this work.

## Open

* Query side needs `:8002` (the card in embed mode) or a CPU pass through the same
  model with the instruction prefix from `.embedder`; nothing in the cockpit calls this
  table yet.
* Re-run `tools/embed_2048_window.sh` after the sources change (a new deck, a new mail
  in the warehouse, new documents); unchanged chunks keep their vectors, so the GPU
  window costs the model swap and little else.
