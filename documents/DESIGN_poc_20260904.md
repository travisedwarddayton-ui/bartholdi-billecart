# Engineering design, Billecart Lovers POC v0 (account intelligence cockpit)

Written 2026-09-04 before any POC code, against `documents/REQUIREMENTS_20260904.md`
(FR1 to FR32, DR rows) and `documents/QAW_20260904.md` (QAW-001 to QAW-020). Every
design decision below names the requirement it serves. This is the spec the code is
verified against; it awaits Travis's review, and building started on it because the
instruction of 2026-09-04 was "then start building the poc".

## 1. What v0 is, and is not

v0 is the thing E4 and E6 ask for and QAW-014 gates: a private cockpit on real UK
data that maps accounts, filters them by the four allowed filters, shows a
verification status with its basis, and overlays the benchmark brands. It is the
"tableau de bord d'intelligence compte" of deck slide 6 made real, plus the
benchmark toggle of E6, on the nine deck accounts plus whatever the connectors find.

v0 did NOT include: events and partner directory (UC3, FR14 to FR17), registration
and referral (UC4, FR18 to FR21), actions (FR24), the day 90 read (FR25). They were
designed in section 8 and built as v0.2 the same evening (section 8.1). The day 90 read
is the club summary's counts; attendance marking is still API only. v0 does not include social reconnaissance (FR27,
QAW-016); it is a disabled source class and stays so until the decision exists.

## 2. Services (hard rule 8, microservice; rule 3, modularity)

| service | kind | owns | talks to |
| --- | --- | --- | --- |
| `ingest` | LangGraph pipeline, batch, scheduled | source facts, projections | the web (connectors), the lakehouse tenant `Billecart` |
| `cockpit` | FastAPI + one static page | sessions, rendering | the lakehouse tenant `Billecart` (read only) |
| `registry` | data, not code | which sources exist per market and per brand | read by `ingest` |

Two processes, one data contract between them: the projection tables in section 5.
The cockpit never calls a connector; the ingest never renders. A second market or a
second brand is a registry entry and a tenant id, not code (FR31, FR32, QAW-009,
QAW-010).

## 3. Data grain and the evidence rule

Two kinds of table, kept apart because the house rule says the lakehouse holds
evidence and never our conclusions:

* **Evidence**: `source_facts`. One row per (source, locator, brand, fetched_at) with
  the verbatim snippet, url, content hash. A third party asserted it. Re-derivable.
* **Mechanical projections**: `accounts_projection`, `brand_presence`. Built only by
  deterministic code over evidence rows and client input rows, every row carrying the
  unit ids of the facts it was projected from. No model judgement, no score that is
  not a count (FR13, QAW-020, QAW-003).

Client input (the nine accounts) is evidence too: the client asserted it. It loads as
`source_key = client_input`, and the projection marks an account "to confirm" until a
second, external, fact exists (FR3, FR7, QAW-004).

Community potential (FR8) is an operator entered value with a basis text. In v0 it is
NOT in the lakehouse; it lives in the cockpit's operational store (section 5.3) with
who entered it and when, because it is a judgement, not evidence.

## 4. The ingest graph (hard rule 4, LangGraph-first)

```
plan_sources ─► fetch (Send fan-out, one per registry entry) ─► extract ─► normalise
     ─► resolve_accounts ─► geocode ─► verify ─► persist ─► report
```

### 4.1 State

```python
class IngestState(TypedDict):
    tenant: str                     # "billecart"
    market: str                     # "UK"
    run_id: str                     # ISO timestamp of the run start, UTC
    registry: list[SourceSpec]      # plan_sources writes
    facts: Annotated[list[Fact], merge_by_key]        # fetch/extract append; key = fact_id
    accounts: dict[str, Account]    # resolve_accounts writes, key = account_id
    presence: list[Presence]        # resolve_accounts writes
    problems: Annotated[list[Problem], add]           # any node appends, never raises past itself
    report: Report                  # report writes
```

Reducer `merge_by_key` keeps the last fact per `fact_id`, so a fan-out that returns the
same fact twice converges (hard rule 1). `problems` uses list add; a problem is a row,
not an exception, so one dead source does not kill the run (QAW-005, QAW-006).

### 4.2 Types

```python
class SourceSpec(TypedDict):
    source_id: str          # "bbr_search", "wine_society_search", "client_input"
    kind: Literal["client_input", "retailer_search", "venue_page", "brand_site", "social"]
    enabled: bool           # social is False and cannot be flipped without a decision file
    market: str
    url_template: str       # "{base}/search?q={brand}" ; "" for client_input
    brands: list[str]       # ["Billecart-Salmon", "Bollinger", "Pol Roger", "Petrossian"]
    account_hint: dict      # name, type, city, region for venue pages (the venue IS the account)
    rate_limit_s: float
    parser: str             # name of a function in connectors/parsers.py

class Fact(TypedDict):
    fact_id: str            # sha256(source_id|locator|brand|text_sha)[:32]
    tenant: str; market: str; run_id: str
    source_id: str; source_kind: str
    brand: str              # the brand searched for
    locator: str            # the url actually fetched, or "row n" for client input
    fetched_at: str         # ISO UTC
    http_status: int
    content_sha256: str     # of the fetched body
    snippet: str            # verbatim text around the match, <= 600 chars
    matched: bool           # brand string found in the body (case-insensitive, accent-folded)
    account_name: str       # from account_hint or parser (retailer = the retailer itself)
    account_type: str       # club | distributor | hotel | department_store | auction | network | merchant
    city: str; region: str  # from hint or parser; "" if unknown
    parser: str; parser_version: str

class Account(TypedDict):
    account_id: str         # slug(tenant|market|normalised name)
    tenant: str; market: str
    name: str; account_type: str; city: str; region: str
    lat: float | None; lon: float | None; geocode_source: str
    verification: Literal["verified", "to_confirm", "unverified"]
    verification_method: str    # "external fact + client input" | "client input only" | ""
    verified_at: str            # max fetched_at of the facts behind it, "" if none
    fact_ids: list[str]         # provenance, every fact projected into this row
    brands_present: list[str]   # brands with matched=True facts at this account
    house_present: bool         # the tenant's own brand is in brands_present

class Presence(TypedDict):
    presence_id: str        # sha256(account_id|brand)[:32]
    account_id: str; brand: str; tenant: str; market: str
    fact_count: int; first_seen: str; last_seen: str; fact_ids: list[str]
    stale: bool             # last run found nothing where an earlier run had
```

### 4.3 Node contracts

| node | reads | writes | algorithm | failure |
| --- | --- | --- | --- | --- |
| `plan_sources` | tenant, market | registry | load `registry/<market>.json`, drop `enabled=false`, refuse to enable `kind=social` unless `documents/DECISION_social_sources.md` exists | missing registry file: one problem, empty registry, run ends with report |
| `fetch` (per SourceSpec, via `Send`) | one spec | facts | `client_input`: read `data/client_input_<market>.csv`, one fact per row per brand column. Others: for each brand, GET `url_template.format(brand=quote(brand))` with a named User-Agent, timeout 20 s, one retry, `rate_limit_s` sleep between calls; body → `parser`; a fact per (page, brand) with `matched` | HTTP error or timeout: fact with `http_status`, `matched=False`, plus a problem; never raises |
| `extract` | facts | facts | already done inside fetch by the parser; node exists so a later parser change is a graph change, not a connector change | none |
| `normalise` | facts | facts | fold accents, collapse whitespace, canonical brand spelling from `registry/brands.json`, canonical account_type from the enumeration | unknown type: keep raw in `account_type`, add problem |
| `resolve_accounts` | facts | accounts, presence | group facts by normalised account name within market; one Account per group; `verification` = verified if any external fact with matched=True, to_confirm if only client_input facts, unverified otherwise; `brands_present` = brands with a matched fact | none, deterministic |
| `geocode` | accounts | accounts | for accounts without lat/lon: Nominatim `search?q=<name>, <city>, UK` with the project User-Agent, 1 req/s, cache in `data/geocode_cache.json` keyed by query | miss: lat/lon None, problem row; the account still renders in the list |
| `verify` | accounts, presence | problems | assert every verified account has ≥1 fact with url and hash; assert no field of a person exists (schema test, FR23); assert `brands_present ⊆ registry brands` | any failure: problem rows and `report.ok=False`; persist still runs for evidence, projections are written only when ok |
| `persist` | facts, accounts, presence, report.ok | none | lakehouse tenant `Billecart`: `merge_insert` facts on fact_id; if ok, `merge_insert` accounts on account_id and presence on presence_id; mark presence `stale=True` where an existing row got no fact this run | lakehouse unreachable: problem, exit non-zero |
| `report` | everything | report | counts per source, facts matched, accounts by verification, problems; write `logs/ingest_<run_id>.json` | none |

### 4.4 Idempotency (hard rule 1)

* `fact_id` includes the text hash, so the same page content on two runs is one row;
  changed content is a new fact and the old one stays (history is evidence).
* `account_id` is a slug of the normalised name, so a re-run updates, never duplicates.
* `presence_id` likewise. `stale` flips, rows are never deleted (QAW-005).
* Geocode is cached by query string; Nominatim is asked once per new query.
* Acceptance (QAW-006): two consecutive runs on a frozen fixture give identical
  counts and zero duplicate keys.

### 4.5 What is deliberately not an LLM call

Brand presence is string matching over a fetched body. A model would be faster to
write and impossible to defend in front of a compliance reviewer (QAW-020). If a
parser needs judgement later (which cuvée, which price), that becomes a separate
node with a confidence gate and a fail-closed default, per the box's rules, not a
change to this one.

## 5. Persistence

### 5.1 Lakehouse tenant `Billecart` (evidence and projections)

Already holds `artifacts` (150 evidence units), `requirements` (93), `qaw_scenarios`
(20), `qaw_workshop` (14). The ingest adds:

| table | key | kind | vector |
| --- | --- | --- | --- |
| `source_facts` | fact_id | evidence | none in v0 |
| `accounts_projection` | account_id | mechanical projection, provenance in fact_ids | none |
| `brand_presence` | presence_id | mechanical projection, provenance in fact_ids | none |

Every projection row carries `projected_by = "poc/ingest/graph.py@<version>"` and
`projected_at`, so the obvious-columns rule holds: a reader sees HOW the row was reached.

### 5.2 Registry (data, versioned in this repo)

`poc/registry/brands.json`: canonical spellings and aliases.
`poc/registry/UK.json`: the SourceSpec list. Seeded with the retailers and venues the
deck names where they have a searchable public catalogue (Berry Bros & Rudd, The Wine
Society, Harvey Nichols, Selfridges, Hedonism, 67 Pall Mall) and the brand sites.
Each entry names its parser. Adding a source is a JSON entry plus, at most, a parser
function.

### 5.3 Cockpit operational store (`poc/cockpit/state.sqlite` in v0, Postgres in v0.2)

Judgements and app state, never evidence:

```sql
CREATE TABLE community_potential (
  account_id TEXT PRIMARY KEY, tenant TEXT NOT NULL, rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 4),
  basis TEXT NOT NULL CHECK (length(basis) > 0), entered_by TEXT NOT NULL, entered_at TEXT NOT NULL);
CREATE TABLE sessions (token TEXT PRIMARY KEY, user TEXT NOT NULL, role TEXT NOT NULL, created_at TEXT NOT NULL);
```

SQLite is the v0 choice because there is one operator and the table is tiny; the
DDL is standard so the move to Postgres in v0.2 (registrations need real constraints)
is a connection string. No person table exists in v0 by construction (FR23, QAW-002).

## 6. The cockpit (FR6 to FR10, FR12, FR22, FR28, FR29)

* FastAPI, one static page, Leaflet with OpenStreetMap tiles, no build step.
* Auth: one operator credential and one reviewer credential from the environment,
  session cookie, every route 401 without it; `X-Robots-Tag: noindex, nofollow` on
  every response; `/robots.txt` disallows all (QAW-007).
* Roles differ only in the label on screen. One render function, one JSON endpoint,
  a test that diffs operator and reviewer responses to zero (QAW-003).
* Endpoints:
  * `GET /api/accounts?market=UK&type=&region=&partnership=&potential=` : the four
    filters and no others (FR22); returns accounts_projection joined with
    community_potential, each with `verification`, `verification_method`,
    `verified_at`, `fact_ids`.
  * `GET /api/presence?brand=` : brand_presence for the overlay (FR12).
  * `GET /api/facts/{account_id}` : the evidence behind a card (FR2, QAW-004).
  * `GET /api/summary` : counts accounts, verified, to confirm (QAW-018).
  * `PUT /api/potential/{account_id}` : rating and basis, operator role only (FR8).
* The map and the list share one filter state; a chip click filters without reload
  (FR9, QAW-012).
* Every comparison figure on screen is a count with a `how` string ("accounts where
  Bollinger has a matched fact and Billecart-Salmon does not: 3 of 14") (FR13, QAW-020).

## 7. Operations (hard rule 7)

* `ingest` runs by a user systemd timer, daily, `flock`ed, writing `logs/ingest_<run_id>.json`;
  freshness of that file is the health signal, not row growth (the lesson from the
  Bartholdi mail ingest).
* `cockpit` runs as a user systemd unit on the tailnet, HTTPS through `tailscale serve`,
  port from the environment. Nothing listens on a public interface in v0 (QAW-007).
* Secrets (the two credentials) live in `pass` for the unit and in Proton Pass with a
  note, per the credentials rule. Nothing in the repo.
* Tenant and market are environment variables to both services; there is no
  Billecart specific code path.

## 8. v0.2, designed now so the schema holds (BUILT the same evening, see 8.1)

Partners, events, registrations and actions (UC3, UC4, UC5, UC7) go in the operational
store as Postgres tables with the constraints the QAW demands:

```sql
CREATE TABLE partner (partner_id TEXT PRIMARY KEY, tenant TEXT, name TEXT, category TEXT, city TEXT,
  independence_status TEXT CHECK (independence_status IN ('confirmed','excluded','pending')),
  independence_basis TEXT, confirmed_at TEXT);
CREATE TABLE event (event_id TEXT PRIMARY KEY, tenant TEXT, partner_id TEXT REFERENCES partner,
  date TEXT NOT NULL, capacity INTEGER, status TEXT CHECK (status IN ('in_preparation','confirmed','held')),
  invited_by TEXT NOT NULL DEFAULT 'partner', invitation_count INTEGER);
-- a person exists only through a registration with consent (FR19, QAW-001)
CREATE TABLE registration (registration_id TEXT PRIMARY KEY, tenant TEXT, event_id TEXT REFERENCES event,
  referred_by TEXT REFERENCES registration, consent_at TEXT NOT NULL, person_ref TEXT NOT NULL,
  CHECK ((event_id IS NOT NULL) <> (referred_by IS NOT NULL)));
CREATE UNIQUE INDEX one_plus_one ON registration(referred_by) WHERE referred_by IS NOT NULL;  -- FR20
CREATE TABLE action (action_id TEXT PRIMARY KEY, tenant TEXT, geography TEXT, account_ids TEXT, partner_id TEXT, status TEXT);
```

Only a host partner with `independence_status='confirmed'` can be referenced by an
event (trigger, FR15). Erasure (QAW-015) deletes the registration rows for a
`person_ref`; every count is computed, never stored.

### 8.1 As built (2026-09-04, later)

`poc/store/schema.sql`, Postgres 17 in the `billecart-store` container bound to
127.0.0.1:55434, role `billecart_app` for the cockpit. Differences from the sketch above,
each forced by a test:

* `member` replaces `person_ref`: a person who registers gives a name and a contact,
  and that is the record the club needs to invite them. It is created ONLY by the
  `register()` function (SECURITY DEFINER); the application role has no INSERT on
  `member` or `registration`. The cockpit never returns member fields; the club
  endpoints return counts and event or partner rows only.
* `registration.door` records how the person came in (`event` or `plus_one`). Without
  it, erasing a referrer nulled `referred_by` and orphaned the +1's registration
  against the CHECK. Now the door survives erasure and names nobody.
* `event.invited_by` is constrained to `'partner'` (FR18), not merely defaulted.
* `community_potential` and sessions moved from SQLite into the same store, so there
  is one operational store, not two.
* The seed from the deck (`poc/store/seed_deck_UK.py`) loads nine partners as
  `pending` or `excluded` and its four events were refused by the FR15 trigger, which
  is the intended outcome: the deck's "Confirmé" cannot exist in the tool before an
  operator confirms a host with a basis.
* `/register?event=<id>` or `?ref=<member>` is the person's page, public and noindex.

Tests: `poc/tests/test_club.py`, seven cases, each one trying to break a guardrail
through the API and expecting the database to refuse.

## 9. Acceptance tests for v0 (what "done" means)

1. `tools/requirements.py` and `tools/qaw.py` pass (evidence intact).
2. Ingest on the fixture registry twice: identical counts, zero duplicate keys (QAW-006).
3. The nine deck accounts load from client input as `to_confirm`; any of them with a
   matched external fact becomes `verified` with method and timestamp (QAW-004).
4. `GET /api/accounts` unauthenticated returns 401; every response has `X-Robots-Tag` (QAW-007).
5. Operator and reviewer JSON for the same query are byte identical (QAW-003).
6. Schema test: no column named like person, email, phone, purchase, wealth, income
   exists in any projection or operational table (FR23, QAW-002).
7. Filter set is exactly four; a fifth query parameter is rejected with 400 (FR22).
8. A benchmark overlay figure carries a `how` string and resolves to fact ids (QAW-020).
9. Filter round trip under one second on a 1,000 account synthetic projection (QAW-012).
10. Social source kind cannot be enabled without the decision file (QAW-016).

## 10. Open, and deliberately not decided here

OQ1 (UK or Germany first) does not block v0: the registry is per market and the UK is
what the deck presents. OQ7 (hosting entity and processor chain) is answered for v0 by
the fact that everything runs on this box and calls no US model; it must be answered
properly before client data that is not public leaves this machine. OQ8 (what the
comparison measures) is answered for v0 by counts of matched facts per brand per
account; anything richer is a new node with a stated derivation.
