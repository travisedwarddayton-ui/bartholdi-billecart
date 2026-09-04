# Cost to host, measured 2026-09-04 (OQ10, the homework Travis took on the call)

T:100: "i'll need to do homework on what is the cost to host". This is that homework,
built the way the box's pricing rule requires: a measured cost basis, a named
comparable, and a sensitivity, so a CFO can argue with the inputs rather than the
conclusion. No margin is proposed here; that is a commercial decision.

## 1. Measured footprint of the POC as it runs on this machine

| component | measure | how measured |
| --- | --- | --- |
| cockpit service (FastAPI, uvicorn) | 118 MB resident, 2.0 s CPU over its first minutes | `systemctl --user show billecart-cockpit` |
| operational store (Postgres 17, container) | 57 MB resident, 0% CPU idle | `docker stats --no-stream` |
| store database on disk | 8 MB | `pg_database_size` |
| lakehouse tenant `Billecart` on disk | 4.8 MB, 7 tables, 37 facts + 150 evidence units + 127 requirement rows | `du -sh` |
| ingest run | 39 s wall, ~3 s CPU, 8 sources, 32 HTTP requests, daily | `logs/ingest_last.json`, `time` |
| geocoding | 14 queries cached; Nominatim public limit is 1 request per second | `poc/data/geocode_cache.json` |
| Python environment | 624 MB on disk | `du -sh ~/.venvs/billecart` |

Working set of the whole POC: under 200 MB RAM and under 1 GB disk including the
environment. Nothing here needs a GPU; the only model call is the CPU embedder for
requirement rows, run once.

## 2. Comparable

OVHcloud VPS, French page, fetched 2026-09-04 (`https://www.ovhcloud.com/fr/vps/`),
monthly, HT (ex VAT):

| plan | vCPU | RAM | NVMe | price HT / month |
| --- | --- | --- | --- | --- |
| VPS-1 | 2 | 4 GB | 40 GB | 3.81 EUR |
| VPS-2 | 4 | 8 GB | 75 GB | 7.21 EUR |
| VPS-3 | 6 | 12 GB | 100 GB | 10.40 EUR |
| VPS-4 | 8 | 24 GB | 200 GB | 19.96 EUR |

The page states unlimited traffic, automated daily backups and DDoS protection on
every plan. OVHcloud is chosen as the comparable because it is a French provider,
which matters for OQ7 (processor chain and jurisdiction), not because it is the
cheapest. Hetzner's page renders prices by script and was not readable today; it is
not cited.

## 3. Cost basis per tenant per month

A tenant is one luxury house in one market (design section 5, FR32). One VPS-2
carries many tenants, because the per tenant working set is about 200 MB of RAM and a
few megabytes of disk, and the daily ingest is seconds of CPU.

| tenants per VPS-2 | infrastructure per tenant per month |
| --- | --- |
| 1 | 7.21 EUR |
| 5 | 1.44 EUR |
| 10 | 0.72 EUR |
| 25 | 0.29 EUR |

Add per box, not per tenant: a domain and TLS (Let's Encrypt, 0 EUR), offsite backup
of the store dumps (a few GB on object storage, order of 1 EUR per month), and the
geocoder if traffic ever exceeds Nominatim's public policy (a paid geocoder or a
self-hosted instance; not needed at pilot scale).

What is NOT in this figure and dominates the real cost: the people. Adding a source
is a JSON entry plus at most a parser function; confirming a partner's independence
is a human reading Companies House; answering a client IT questionnaire is a human.
Those are consulting days, and the pricing rule says they must be priced as such,
separately from hosting.

## 4. Sensitivity

* Against the 200 EUR per venue per month floated on the call (T:100): hosting is
  under 4 percent of it at one tenant per box and under 0.4 percent at ten. The
  subscription price is not a hosting question.
* If the client requires a dedicated box per house (a plausible ask from a family
  owned maison): 7.21 EUR per month on VPS-2, 19.96 EUR on VPS-4 with room for a
  rendered browser connector. Still immaterial.
* If ingest grows to ten markets with 100 sources each at four brands: 4,000 requests
  per day, minutes of CPU. VPS-2 still carries it. The constraint becomes the
  sources' rate limits, not the box.
* CPU on a VPS is slower than this workstation; a 39 s run may take two to three
  minutes there. It is a daily batch, so this changes nothing.

## 5. What this does not answer

OQ7: whether Bartholdi Labs, Bartholdi Tech or a client account holds the VPS, and
the written processor chain. The number above is the same in every case; the
jurisdiction question is not a cost question.
