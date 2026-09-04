# Grounding of the Billecart artifact database

Built 2026-09-04T12:04:11+00:00 by tools/artifacts_parquet.py, pipeline 1.0.0.
150 citable units, 150 grounded, 0 not grounded.

| source | authority | units | origin | sha256 |
| --- | --- | --- | --- | --- |
| E | 1 | 13 | 2026-09-04_francois_billecart_first_deck_and_poc.eml | 22f847075c97fb4e |
| D | 2 | 11 | BillecartLovers_UKPilot_Deck_04Sept2026_FR.pptx | f11c9ba281619537 |
| T | 3 | 126 | 2026-09-03_quick_chat_travis_francois_segments.json | 9626fe30e58f9fed |

Unit id forms: `E<n>` email item, `D<n>` slide, `T:<n>` transcript segment.
Every row is a verbatim span; nothing is paraphrased. A row that is empty is
reported as not grounded rather than dropped.
