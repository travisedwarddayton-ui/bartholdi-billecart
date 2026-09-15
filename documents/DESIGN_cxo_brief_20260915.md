# Engineering design, CXO brief graph (2026-09-15)

## 0. The instruction

Travis, 2026-09-15: "Deep research on the corpus and use a logical process to build a
PDF with a single page for, data, information, business case, and value for a CXO
audience. use their website for theme and color pallet. Build the requirements as
langgraph code so that it is idempotent."

Read as: one LangGraph, `poc/brief/graph.py`, whose nodes research the corpus, compute
the measured figures, verify every claim against primary evidence, take the house's
palette and type from its own stylesheet, render a four page A4 PDF (one page each for
Data, Information, Business case, Value) for the executives of Billecart-Salmon, and
persist evidence so that a second run with the same inputs writes nothing new and
produces a byte identical PDF. The requirements of the brief are gate nodes in that
graph (section 9): a requirement that is not a gate is not enforced.

Language: English, because Travis presents it and the English v2 deck exists; a French
rendering is one template away and is not built here.

## 1. What it is, and is not

* It is the deliverable Travis shows a CEO, CFO or CMO of the house in one sitting: four
  pages, each answering one question. Data: what we hold, measured today. Information:
  what that data says. Business case: what the pilot costs, what it replaces, what breaks
  the number. Value: what the house gets, in its own words.
* It is not a deck, not a proposal with a signed price, and not marketing. Nothing in it
  names a mechanism (no model, index, pipeline or hardware vocabulary; a gate enforces
  this list), and nothing in it names a private individual.
* Prior deliverables in this repo (`documents/*.md`) are read for structure and prior
  decisions only. The research node cannot retrieve them: the retrieval filter admits
  primary sources only (the three artifacts, the two later decks, the client mail, the
  measured facts). A claim that cites anything else fails the grounding gate.

## 2. Topology

```
START
  -> load_inputs            (claims module, theme sources, fonts, template; inputs_sha)
  -> metrics                (measured figures from the tenant tables; as_of run)
  -> gate_data_run          (the as_of run reached at least one external source)
  -> plan_research          -> Send("research_one", q) x N questions      (fan-out)
  -> research_one (xN)      (query vector, top k over primary sources, evidence rows)
  -> research_pack          (merge, rank, write RESEARCH_cxo_<date>.md, persist rows)
  -> compose_claims         (claims with evidence refs; numbers filled from metrics)
  -> gate_grounding         (verbatim quotes, numbers equal metrics, primary refs only,
                             concept pages labelled)            FAIL -> END (exit 2)
  -> gate_copy              (no em dash, no pipe, no internals vocabulary, page order)
  -> gate_business_case     (cost basis, comparable, sensitivity, timeline present; every
                             figure carries a source tag or an assumption tag)
  -> theme                  (palette + type from the pinned stylesheet)
  -> gate_theme             (every colour used is in the stylesheet; fonts on disk)
  -> render                 (HTML -> PDF, deterministic metadata, scale factor)
  -> gate_layout            (exactly 4 pages, each section starts a page)
        overflow -> refine_layout (scale *= 0.96, budget 5) -> render
  -> gate_idempotent        (same inputs_sha + metrics_sha as the last manifest =>
                             pdf sha must equal; else new version)
  -> persist                (claims, research rows, run manifest: merge_insert)
  -> report                 -> END
```

Each gate returns `{"gates": {name: {"ok": bool, "findings": [...]}}}`; a failing gate
routes to END with `report.ok = false` and exit code 2. The refine loop is the only loop
and it is budgeted.

## 3. State

```python
class BriefState(TypedDict, total=False):
    market: str                      # "UK"
    run_id: str                      # wall clock id of this invocation (not in the PDF)
    as_of: str                       # data date shown in the PDF: the accounts_projection run used
    inputs_sha: str                  # sha256 over claims.py, template, css, theme sources, fonts, graph version
    metrics: dict[str, int | float | str | list]   # measured figures (section 5.2)
    metrics_sha: str
    questions: list[dict]            # {question_id, question, purpose, k}
    evidence: list[dict]             # research rows: {evidence_id, question_id, rank, embed_id, score, source_table, source_id, locator, text}
    query_vectors: dict[str, list[float]]  # question_id -> 2048-d (cached in the tenant)
    claims: list[dict]               # section 5.3
    theme: dict                      # {palette: {role: hex}, fonts: {role: {family, files, substitute_for}}, source_sha256}
    scale: float                     # type scale for the render, starts 1.0
    refine_left: int                 # budget, starts 5
    html: str
    pdf_path: str
    pdf_sha256: str
    pages: int
    gates: dict[str, dict]
    problems: list[dict]
    report: dict
```

Reducers: `evidence` and `problems` use list concatenation with de-duplication by id
(the fan-out appends). Everything else is last-writer.

## 4. Node contracts

| node | reads | writes | notes |
| --- | --- | --- | --- |
| load_inputs | files | inputs_sha, questions, scale=1.0, refine_left=5 | sha over every byte that shapes the PDF except data |
| metrics | Billecart tables | metrics, metrics_sha, as_of | pure function of the tables; section 5.2 |
| gate_data_run | metrics | gates.data_run | fails if `sources_reached == 0` in the as_of run |
| plan_research | questions | (Send) | one Send per question |
| research_one | question, embeddings table | evidence (partial) | 5.1 |
| research_pack | evidence | evidence (ranked, deduped), file | writes `documents/RESEARCH_cxo_<as_of date>.md` |
| compose_claims | claims module, metrics, evidence | claims | numbers come from metrics by key |
| gate_grounding | claims, artifacts + embeddings texts | gates.grounding | 5.3 |
| gate_copy | claims | gates.copy | 5.4 |
| gate_business_case | claims | gates.business_case | 5.5 |
| theme | theme/source/*.css | theme | 5.6 |
| gate_theme | theme, css template | gates.theme | every hex in the render CSS is in theme.palette; every font file exists |
| render | claims, theme, scale, template | html, pdf_path, pdf_sha256, pages | 5.7 |
| gate_layout | pages, html | gates.layout | pages == 4 and each section's page number == its order |
| refine_layout | scale, refine_left | scale, refine_left | scale *= 0.96; when refine_left hits 0 the gate fails |
| gate_idempotent | pdf_sha256, manifest on disk | gates.idempotent | 5.8 |
| persist | claims, evidence, report | report.persisted | merge_insert on stable keys |
| report | all | report, logs file | `logs/brief_<run_id>.json` |

## 5. Algorithms

### 5.1 Research (retrieval over the 2048-d table)

Questions are data (`poc/brief/questions.py`), one per thing the four pages must know,
each with a purpose and the page it serves. The query vector for a question is the
Qwen3-Embedding-8B vector of `INSTRUCTION + question`, truncated to 2048 and normalised,
exactly as the document side (`lance/Billecart/.embedder`). Device choice, in order:
`:8002` if it is serving (the card in embed mode); otherwise the lakehouse's CPU
embedder, which is inside the one hour rule for a dozen short texts (estimate printed:
n x 1.4 s + load); otherwise fail closed. Vectors are cached in
`Billecart.research_queries` keyed by `sha256(model, dim, instruction, question)`, so a
re-run embeds nothing. Search: cosine over `Billecart.embeddings`, filter
`source_table IN ('artifacts','mail_attachments','conversations','source_facts')`,
top k = 12 per question. Each hit becomes an evidence row with a deterministic id
`sha256(question_id, embed_id)[:32]`. The pack document lists, per question, the hits
with score, locator and the first 300 characters, so a reader can audit what the claims
were written from.

### 5.2 Metrics (the Data page, computed, never typed)

From the tenant, at `as_of` = the newest `accounts_projection.run_id` whose source facts
include at least one external fact with http 200 (a run that reached nothing is not a
data date):

`sources_in_registry`, `sources_enabled`, `sources_disabled` (with the registry's reason
string), `sources_reached` (distinct external source_id with http 200 in the run),
`sources_unreachable` (enabled, no 200), `facts_external`, `facts_external_matched`,
`accounts_total`, `accounts_verified`, `accounts_to_confirm`, `accounts_unverified`,
`deck_accounts` (rows with a client_status), `deck_accounts_verified_externally`,
`accounts_house_present`, per brand `accounts_present[brand]`, `merchants_all_three`
(accounts where Billecart-Salmon, Bollinger and Pol Roger are all present),
`accounts_house_only` (house present, both benchmark champagnes absent),
`petrossian_accounts`, `geocoded`, `evidence_units` (artifacts rows), `requirements`
(requirements rows), `qaw_scenarios`, `ingest_seconds` (from the run log if present).
`metrics_sha` is the sha256 of the sorted JSON.

### 5.3 Claims and the grounding gate

A claim is `{claim_id, page, order, kind, text, evidence: [ref], support: str | None,
metric: str | None, label: str | None}` where:

* `kind = quote`: `text` must be a verbatim, whitespace normalised substring of the
  referenced unit's text (artifacts unit_id, embeddings embed_id). Speaker and date are
  printed from the unit, not typed.
* `kind = number`: `text` is a template with `{value}`; `metric` names the metrics key;
  the rendered value is `metrics[metric]`. The gate refuses a number claim whose metric
  is missing.
* `kind = statement`: `support` is a verbatim span of one referenced unit (checked like a
  quote) and every integer in `text` must appear in `support` or equal a metric named in
  `metric`. This stops the paraphrase drift the sourcing rule warns about.
* `label = concept`: mandatory for any reference into pages 12 to 15 of the 13 Sep deck
  (the "explored, not built" note) and the claim text must carry the word "concept" or
  "explored"; the gate checks both.
* References may point only at `artifacts`, `mail_attachments`, `conversations`,
  `source_facts` rows or at `metrics`. A reference into `repo_documents` fails.

### 5.4 Copy gate

Rendered text (all claims, headings, captions, footer) contains no U+2014, no U+2013,
no "|" and no word from the internals list: embedding, vector, model, index, pipeline,
GPU, lakehouse, LangGraph, database, table, schema, container, server. "Server" is
allowed only inside the verbatim quote of the deck ("secure servers") because a quote is
the house's own words; the gate exempts quote claims.

### 5.5 Business case gate

The business case page must contain four blocks, each rendered from claims with these
`order` slots: cost basis (hosting, measured and re-fetched), the working commercial
model (labelled as floated on the call, not a quote), the comparable (what the house does
today and the alternative named in the corpus), sensitivity (venues x monthly, three
rows) and the timeline (day 0, 15, 90). Every figure in the page is either a `number`
claim (metric) or carries a source tag in its text (`[call]`, `[deck]`, `[measured]`,
`[assumption]`). A figure without a tag fails.

Internal cost build for Travis, not printed on the client page (the pricing rule allows
it in the build docstring): hosting 7.21 EUR HT per month for one OVHcloud VPS-2 carrying
the whole pilot (working set under 200 MB); operations are an assumption of 2 days per
month until Bartholdi's day rate is on paper; at the floated 200 EUR per venue per month,
10 venues cover hosting 277 times over and the margin question is entirely the
operations line, which is why it is flagged and not printed as fact.

### 5.6 Theme

Input: `theme/source/champagne-billecart.fr_style.css` (sha pinned in
`theme/source/FETCH_RECORD.json`). Algorithm, general for any brand stylesheet:

1. Collect every `#rgb`/`#rrggbb` and `rgb()` literal, expand to 6 hex, count.
2. Convert to HSL. Chromatic = saturation >= 0.25 and 0.15 <= lightness <= 0.85.
   Neutral otherwise.
3. `accent` = most frequent chromatic; `accent_soft` = next chromatic within 40 degrees
   of hue; `ink` = darkest neutral with count >= 3; `paper` = lightest neutral with count
   >= 3; `muted` = neutral nearest lightness 0.5; `rule` = neutral nearest 0.8;
   `wash` = lightest chromatic tint or the lightest non white neutral.
4. Fonts: body family from the `body` rule, heading family from the `h1..h5` rule.
   Substitution table for families not on disk with an open licence equivalent from
   the same foundry family: Source Sans (Pro) -> Source Sans 3; Melior -> Source
   Serif 4. The theme records `substitute_for` so the reader knows.

Output `theme.json` beside the PDF, and the gate checks that every hex the render CSS
uses is a member of the extracted palette.

### 5.7 Render

Template `poc/brief/templates/brief.html` (string template, no third party engine) and
`poc/brief/templates/brief.css` with `@page { size: A4; margin: 16mm }`, one `<section
class="page">` per page with `page-break-after: always`, type scale as a CSS variable
`--scale`. `<meta name="dcterms.created" content="{as_of}">` and `dcterms.modified`
identical, so WeasyPrint writes a fixed creation date and the PDF bytes depend only on
inputs. Fonts via `@font-face` with `file://` URLs into `poc/brief/fonts`. Page count
read from WeasyPrint's document object; the section to page mapping from the rendered
boxes (each section's first box page index).

### 5.8 Idempotency

`inputs_sha` covers claims.py, questions.py, template, css, theme sources, font bytes,
`GRAPH_VERSION`. `metrics_sha` covers the measured figures. The manifest
`out/brief_<market>.manifest.json` stores both with the PDF sha. On a run where both
match the manifest, the gate asserts the new PDF sha equals the stored one (byte
identical) and the persist node writes zero new rows (merge_insert on stable ids; the
runs table is keyed by `sha256(inputs_sha, metrics_sha)`). When either changes, a new
manifest version is written and the old PDF is kept under its sha.

## 6. Persistence (tenant `Billecart`)

| table | key | columns |
| --- | --- | --- |
| research_queries | query_sha | question_id, question, instruction, model, dim, device, embedded_at, vector fp16[2048] |
| research_evidence | evidence_id | question_id, rank, embed_id, score, source_table, source_id, locator, text_sha256, as_of, run_id |
| cxo_brief_claims | claim_id | page, order, kind, text_rendered, evidence (list), support, metric, value, verified, as_of, run_id |
| cxo_brief_runs | brief_key = sha256(inputs_sha, metrics_sha) | market, as_of, inputs_sha, metrics_sha, pdf_sha256, pdf_path, pages, scale, gates (json), first_run_id, last_run_id, run_count |

`run_count` increments on a repeated key (the only column that changes on an idempotent
re-run, and it is the proof that the run happened).

## 7. External I/O

Reads: `Billecart.{artifacts, embeddings, source_facts, accounts_projection,
brand_presence, requirements, qaw_scenarios}`, `poc/registry/UK.json`, `logs/ingest_*.json`,
`theme/source/*`, `poc/brief/fonts/*`. Network: none at run time. The embedder at
`:8002` or the CPU script; no other service. Writes: the four tables above, `out/`,
`documents/RESEARCH_cxo_<date>.md`, `logs/brief_<run_id>.json`.

## 8. Failure modes

| where | condition | behaviour |
| --- | --- | --- |
| metrics | no run with an external 200 | gate_data_run fails, exit 2, message names the last runs |
| research_one | neither :8002 nor CPU embedder available | exit 2, no partial pack |
| research_one | cached vector has a different model or dim | re-embed, overwrite the cache row |
| gate_grounding | any claim fails | list every failing claim with the reason; exit 2 |
| render | WeasyPrint missing or font missing | exit 2 |
| gate_layout | budget exhausted, still not 4 pages | exit 2 with the page map |
| gate_idempotent | same inputs, different sha | exit 2: something non deterministic entered the render |
| persist | merge_insert error | exit 2, PDF stays on disk, manifest not updated |

## 9. The requirements of the brief, as gates

| id | requirement | gate node |
| --- | --- | --- |
| BR1 | Exactly four pages in the order Data, Information, Business case, Value | gate_layout |
| BR2 | Written for a CXO: no mechanism vocabulary, no private individual | gate_copy, gate_grounding (statement refs) |
| BR3 | Every figure measured, every quote verbatim, every statement supported by a primary span | gate_grounding |
| BR4 | Palette and type from the house's own stylesheet, substitutes declared | gate_theme |
| BR5 | No em or en dash, no vertical bar in the rendered text | gate_copy |
| BR6 | Same inputs give a byte identical PDF and no new rows | gate_idempotent, persist keys |
| BR7 | Business case carries cost basis, working model, comparable, sensitivity, timeline, each figure tagged | gate_business_case |
| BR8 | Research over primary sources only; prior deliverables excluded | research_one filter, gate_grounding |
| BR9 | The data date is a run that reached external sources | gate_data_run |

Tests carry `@pytest.mark.req("BR1", ...)` and `tools/trace.py` treats BR ids like FR ids.

## 10. Acceptance tests (`poc/tests/test_brief.py`)

1. Two consecutive runs on a fixed tenant snapshot give equal `pdf_sha256` and the runs
   table has one row with `run_count == 2` (BR6).
2. A claim with a misquoted span fails gate_grounding with that claim id (BR3).
3. A number claim whose metric is absent fails (BR3).
4. A claim referencing `repo_documents` fails (BR8).
5. A claim containing an em dash or "pipeline" fails gate_copy (BR2, BR5).
6. A render CSS colour outside the palette fails gate_theme (BR4).
7. Forcing a long claim set makes gate_layout refine and either converge within the
   budget or fail with the page map (BR1).
8. A metrics snapshot with `sources_reached == 0` fails gate_data_run (BR9).
9. The palette algorithm on the pinned stylesheet returns accent `#c79411` (the gold used
   45 times), ink black, paper white (BR4).

## 11. The eight rules, checked

Idempotent (5.8), scalable (per market, fan-out per question, nothing per user),
modular (questions, claims, theme, render are data or pure helpers called from thin
nodes), LangGraph-first (gates, fan-out, budgeted refine loop), no band-aids (theme and
grounding algorithms are general, not per brand or per claim), security (no PII, read
only on shared tables except the four tenant tables it owns), operational (runs in the
one image as a compose profile `brief`, logs and manifest per run, exit codes),
microservice (a separate entrypoint in the same image; the cockpit does not import it).

## 12. Ingest fail-open fix (prerequisite, same branch)

Defect (found 2026-09-15): `connectors.fetch` maps any exception to `http_status 0`, and
`resolve_accounts` reads a fact that did not reach its source as "searched, no match",
so an Ethernet outage rewrote the projection to zero verified. Fix, root cause, no
special case per source:

* `resolve_accounts`: an external fact with `http_status != 200` is *unreached* and
  carries no information. Verification is computed from reached facts only. An account
  whose external facts were all unreached is flagged `external_unreachable` and its
  method says "external sources unreachable this run".
* `persist`: for a flagged account that already has a projection row, keep the row
  (do not overwrite); for a (account, brand) pair whose facts were all unreached, keep
  the existing presence row. Rows for new accounts are written with the flag visible.
* `report`: `sources_unreachable` (source_id -> statuses), `external_information`
  (any external 200), `degraded` (some unreachable). The cockpit summary and `/healthz`
  expose them; `ok` turns false only when no external source was reached, which is the
  outage case, so a single 429 does not page anyone.
* Test: an account verified in the store stays verified after a run whose external
  facts all carry status 0 (marked `FR7`, verification status shown truthfully).

## 13. As built, deviations from the design above

* The footer is a running element placed in the page's bottom margin box (`@page
  @bottom-left { content: element(foot) }`) and the page counter comes from the margin
  box; an absolutely positioned footer overlapped the content in the first render.
* `inputs_sha` also covers the renderer fingerprint (WeasyPrint and Pango versions): the
  same inputs are byte identical only inside one renderer, so another environment gets
  its own runs key rather than a false idempotency failure.
* The number word normaliser in the grounding gate covers English and French words with
  word boundaries; the deck is French and the call is English.
* The word "model" is not in the internals list: the business case needs "working model".
* Public sources carry a `quotes` list; every verbatim sentence a claim rests on is listed
  there, and the gate pools them.
* No refine step was needed: the four pages fit at scale 1.0 after the base size was
  raised to 11.4 pt to use the page.
* The render passes one `FontConfiguration` to the stylesheet and the document (WeasyPrint
  otherwise falls back to system fonts silently), returns the embedded font names, and
  the layout gate checks the theme's families are among them (`verify.fonts_gate`).
* The image installs the fonts system wide as well (`/usr/share/fonts/truetype/brief`).
* A fifth page, the tool: `mockup` node between `metrics` and `gate_data_run` reads the
  pinned capture record (`poc/brief/capture.py`, host, AMD iGPU through ANGLE gl-egl),
  checks file hashes, a GPU renderer, the pilot's URL and the ingest run against the
  data date (BR10), and adds `capture_text` and `cards_on_screen` to the figures.
  Screenshot heights scale with `--scale` so the refine loop acts on images too.
