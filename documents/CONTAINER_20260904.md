# The app as one isolated container, 2026-09-04

Instruction of the evening: "the app should be a stand alone isolated docker container."
What was built, what isolation means here, and what it deliberately does not mean.

## The image

`Dockerfile` at the repo root: `python:3.12-slim`, pinned dependencies from
`poc/requirements.txt`, the `poc/` package and the two requirement modules copied in,
an unprivileged user `app` (uid 1000, the host user, so files written to bind mounts keep
their owner), a `HEALTHCHECK` on `/healthz`. No secret is baked in; everything arrives as
environment from the host's env file at run time. One image, two entrypoints: the cockpit
(default) and the ingest graph (`python -m poc.ingest.run`).

## The stack (`docker-compose.yml`)

| service | what | network | publish |
| --- | --- | --- | --- |
| `app` | the cockpit, `restart: unless-stopped` | internal + bridge | 127.0.0.1:8163 |
| `ingest` | one ingest run, `profiles: [ingest]`, run by the host timer | internal + bridge (needs egress) | none |
| `store` | Postgres 17, healthcheck | internal | 127.0.0.1:55434 |

Isolation as configured on `app` and `ingest`: read only root filesystem, `cap_drop: ALL`,
`no-new-privileges`, tmpfs `/tmp`, uid 1000. Verified with `docker inspect`. Every
published port binds 127.0.0.1 because Docker publishes past UFW on this box; the tailnet
reaches the cockpit only through `tailscale serve` on 8447. `validation/all.sh` fails if a
`ports:` entry ever binds anything else.

## What is mounted, and why

* `/mnt/projects/Deathstar-Lakehouse/lance/Billecart` at `/lake`. There is exactly one
  lakehouse on this box and the tenant lives in it. The container reads and writes that
  directory and owns no copy. This is the one place "standalone" yields to a house rule,
  and it is the right place: a container that carried its own lakehouse would be a second
  lakehouse.
* `./logs` for the ingest reports and the traceability outcomes, so the host side gate
  can read what the container recorded.
* `./poc/data` for the client input CSV and the geocode cache.

## What changed on the host

* `billecart-cockpit.service` (host uvicorn) disabled and replaced by `billecart-stack.service`,
  a oneshot that runs `docker compose up -d app store`; the containers' restart policy
  keeps them up after that.
* `billecart-ingest.timer` now runs `docker compose run --rm ingest` daily at 06:40.
* `billecart-health.timer` checks `127.0.0.1:8163/healthz` hourly and mails only on two
  consecutive failures, then once on recovery. During the cut-over itself the earlier
  version mailed a down and a recovered notice ten seconds apart; that is why the two
  consecutive rule exists now.
* The old store container from the `poc/` compose was removed with its volume after its
  nine partner rows were dumped and restored into the new one. No member or event existed.

## The engineering process per requirement

`poc/tests/conftest.py` gives the suite a `req` marker. Every test names the requirement
ids it proves; the hook records each marked test's real outcome per id into
`logs/trace_results.json`. `tools/trace.py` then puts every functional requirement, data
requirement and QAW scenario in exactly one state: verified (a marked test passed in the
recorded run), failing, blocked (open in the capture, with who decides), deferred (a
written reason and a target), or untraced, and exits non zero on failing or untraced.
`validation/all.sh` runs the evidence check, builds the image, runs the suite inside the
container, runs the gate, and checks the loopback rule. Result today:

| state | count |
| --- | --- |
| verified | 73 (after the second pass the same evening) |
| blocked | 3 (FR11 habits, FR27 social reconnaissance, FR30 first market) |
| deferred | 3 (DR-S5 and DR-N5 wait on OQ2; DR-CN4 on François), reasons in `tools/trace.py` |
| failing, untraced | 0 |

Full table: `documents/TRACEABILITY_20260904.md`.

## Not done, on purpose

* The containers have network egress the cockpit does not use. Docker drops a port
  publish from an internal only network (it silently unpublished the store's loopback port
  on the first attempt), so the stack uses one bridge. Blocking the cockpit's egress needs
  a DOCKER-USER rule, which on this box is owned by the firewall guard, not this project.
* No image registry. The image is built on this box by `validation/all.sh`; moving it to
  a VPS is `docker compose build` there, with the same env file and a copy of the tenant.
