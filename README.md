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
| ingest graph (LangGraph) | `python -m poc.ingest.run --market UK` | `Billecart.source_facts`, `accounts_projection`, `brand_presence`, `logs/ingest_*.json` |
| operational store | `poc/docker-compose.yml`, schema `poc/store/schema.sql` | container `billecart-store`, 127.0.0.1:55434 |
| cockpit | `uvicorn poc.cockpit.app:app` (systemd user unit `billecart-cockpit`) | https://deathstar.tail944d3b.ts.net:8447 |
| seed the club from the deck | `python -m poc.store.seed_deck_UK` (operator password from `pass`) | partners pending or excluded; events refused until a host is confirmed |
| acceptance tests | `python -m pytest -q poc/tests` | 23 tests: all ten items of design section 9, the club guardrails, operations |
| health | `python -m poc.ops.healthcheck` (hourly timer `billecart-health`) | `/healthz`; mails on state change through the Bridge |

Python: `~/.venvs/billecart` (uv, 3.12). Design: `documents/DESIGN_poc_20260904.md`.
Lakehouse tenant: `Billecart` in `/mnt/projects/Deathstar-Lakehouse`, created 2026-09-04 on
Travis's instruction. Evidence goes in the tenant; conclusions stay in this repo.
