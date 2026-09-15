# bartholdi-billecart

Bartholdi Labs engagement: Billecart-Salmon, "Billecart Lovers" UK community pilot.
Travis Dayton (CTO, Bartholdi Tech) owns the POC. Private; carries client material.

Start with `BRIEF.md` (the grounding) and `documents/STATE_20260904.md` (what exists and
what is open). Then, in order:

| step | tool | output |
| --- | --- | --- |
| primary artifacts to citable text | `tools/corpus_build.py` | `corpus/*.txt`, `corpus/MANIFEST.json` |
| one row per citable unit | `tools/artifacts_parquet.py` | `artifacts/billecart_artifacts.parquet`, `GROUNDING.md` |
| functional and data requirements, verified | `tools/requirements.py [--write]` | `documents/REQUIREMENTS_20260904.md`, `Billecart.requirements` |
| non-functional, SEI QAW, verified | `tools/qaw.py [--write]` | `documents/QAW_20260904.md`, `Billecart.qaw_*` |
| evidence into the tenant | `tools/lakehouse_load.py` | `Billecart.artifacts` |
| ingest graph (LangGraph) | `docker compose run --rm ingest` (timer `billecart-ingest`, 06:40) | `Billecart.source_facts`, `accounts_projection`, `brand_presence`, `logs/ingest_*.json` |
| operational store | `poc/docker-compose.yml`, schema `poc/store/schema.sql` | container `billecart-store`, 127.0.0.1:55434 |
| the app, one isolated container | `docker compose up -d app store` (unit `billecart-stack`) | https://deathstar.tail944d3b.ts.net:8447 via 127.0.0.1:8163 |
| everything at once | `./validation/all.sh` | build, suite inside the container, traceability gate, loopback rule |
| seed the club from the deck | `python -m poc.store.seed_deck_UK` (operator password from `pass`) | partners pending or excluded; events refused until a host is confirmed |
| acceptance tests | `python -m pytest -q poc/tests` | 34 tests, each marked with the requirement ids it proves |
| traceability gate | `python tools/trace.py` | every FR, DR and QAW in one state; fails on failing or untraced |
| health | `python -m poc.ops.healthcheck` (hourly timer `billecart-health`) | `/healthz`; mails on state change through the Bridge |
| the CXO brief, five pages | `tools/measure_footprint.py`, `~/.venvs/browser/bin/python -m poc.brief.capture` (iGPU), then `python -m poc.brief.run` (or `docker compose run --rm brief`) | `out/brief_UK.pdf` + manifest; research pack `documents/RESEARCH_cxo_<date>.md`; `Billecart.cxo_brief_*`; design `documents/DESIGN_cxo_brief_20260915.md`, as built `documents/CXO_BRIEF_20260915.md` |
| 2048-d embeddings of all the material, on the 4090 | `tools/embed_2048.py --dry-run` then `bash tools/embed_2048_window.sh` | `Billecart.embeddings` (one row per chunk: evidence units, requirements, QAW, merchant facts, repo documents, the two later decks, the client mail), `logs/embed_2048_*.json`; design `documents/EMBEDDINGS_20260915.md` |

Python: `~/.venvs/billecart` (uv, 3.12). Design: `documents/DESIGN_poc_20260904.md`.
Lakehouse tenant: `Billecart` in `/mnt/projects/Deathstar-Lakehouse`, created 2026-09-04 on
Travis's instruction. Evidence goes in the tenant; conclusions stay in this repo.
