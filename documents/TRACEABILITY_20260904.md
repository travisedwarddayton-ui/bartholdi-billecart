# Traceability, 2026-09-04

Source of truth for the statuses: `logs/trace_results.json` recorded 2026-09-04T13:10:44+0000 (inside the container), pytest exit status 0. A requirement is `verified` only if a test marked with its id passed in that run.

| state | count |
| --- | --- |
| verified | 64 |
| failing | 0 |
| blocked | 3 |
| deferred | 12 |
| untraced | 0 |

## Functional requirements

| id | state | requirement | evidence |
| --- | --- | --- | --- |
| FR1 | verified | The tool shall ingest facts from more than one external source and from the client's own input into a single a | test_more_than_one_external_source_and_client_input_land_in_one_store |
| FR2 | verified | Every fact about an account shall carry how and when it was confirmed, and from where. | test_every_figure_has_a_how_and_resolves; test_every_external_fact_carries_url_time_and_hash |
| FR3 | verified | The client's own account list is the day one input the cockpit reads. | test_client_input_account_becomes_verified_on_external_fact |
| FR4 | deferred | External sources include partnerships the house has signed and the venues, sommeliers and merchants where the  | The retailer and venue source class is built and tested (FR1, FR2). The 'partnerships the house has signed' class has no working connector: billecart.fr refused the connection on 2026-09-04 and press sources are not in t |
| FR5 | verified | Ingestion shall be idempotent: re-running a source converges to the same rows. | test_resolve_accounts_is_deterministic |
| FR6 | verified | The unit of record and of display is the account: club, distributor, hotel, department store, auction house, n | test_no_forbidden_fields_anywhere; test_account_is_the_unit_and_has_the_stated_fields |
| FR7 | verified | Each account shows a verification status: verified, to confirm, or unverified. | test_client_input_account_becomes_verified_on_external_fact |
| FR8 | verified | Each account carries a community potential rating on a four point scale, with its basis shown. | test_potential_needs_operator_and_basis |
| FR9 | verified | Accounts filter by type in one click: private club, distributor, hotel, auction house. | test_filter_round_trip_under_one_second_on_1000_accounts; test_filter_by_type_reduces_to_that_type_only |
| FR10 | verified | Accounts render on a map, current and potential, by geography. | test_accounts_render_on_a_map_with_london_visible |
| FR11 | blocked | The tool shall 'track their habits'. At account grain this has no agreed definition, and per person purchase h | open in the capture; decided by Travis, François |
| FR12 | verified | The cockpit overlays the presence of a matching brand on the same account map, toggled per brand: Bollinger, P | test_benchmark_overlay_is_one_config_entry_and_same_grain |
| FR13 | verified | The comparison measure shall be a stated, mechanical derivation over sourced rows, never a judgement. | test_every_figure_has_a_how_and_resolves |
| FR14 | verified | Events are hosted at existing partner venues; there is no dedicated venue, lease or fixed cost. | test_only_confirmed_partner_can_host; test_event_record_fields_are_mandatory_and_host_must_exist |
| FR15 | verified | A partner enters the directory only once its independence, family or member owned, is confirmed; conglomerate  | test_partner_confirmed_needs_basis; test_only_confirmed_partner_can_host |
| FR16 | verified | The partner directory spans categories: cigar merchants, golf clubs, yacht clubs, alongside the house itself. | test_partner_directory_spans_categories |
| FR17 | verified | An event record carries date, host partner, capacity, status and the fact that the partner sends the invitatio | test_event_record_fields_are_mandatory_and_host_must_exist |
| FR18 | verified | The partner holds its list and invites through its own channel; no guest list is transmitted to the house. | test_person_enters_only_through_registration_with_consent |
| FR19 | verified | A person record exists only after the person registers of their own accord, and is bound to the event and to t | test_person_enters_only_through_registration_with_consent |
| FR20 | verified | Growth is by referral only: a member may nominate one +1. | test_person_enters_only_through_registration_with_consent |
| FR21 | deferred | The founding cohort is 150 to 300 members seeded from the nine accounts. | The 150 to 300 band is shown on the club summary; the per account share of the cohort needs registrations linked to accounts through partners, which needs the house's partner list (OQ6). Target: v0.3. |
| FR22 | verified | Targeting filters are limited to account type, region, partnership status and community potential. | test_filter_set_is_exactly_four |
| FR23 | verified | Individual identity, purchase history and inferred wealth are never available as filters. | test_no_forbidden_fields_anywhere |
| FR24 | deferred | An operator can define an exclusive action and attach it to a geography and a set of accounts. | Actions exist with geography, accounts and partner; drawing the targeted set on the map is UI work not yet done. Target: v0.3. |
| FR25 | verified | At day 90 the cockpit reports registration volume, attendance and referral effect against the nine account bas | test_club_summary_is_counts_only; test_day_90_read_is_counts_with_derivations |
| FR26 | deferred | Day 0 delivers two tools: the known customer analysis and the mapping platform. | Both day 0 tools are reachable from one login (the cockpit and the club); the client meeting date that closes this is François's (E10). Target: on the meeting date. |
| FR27 | blocked | Reconnaissance of known consumers on Instagram, LinkedIn and other networks to weigh known against unknown con | open in the capture; decided by Travis, François, then the client |
| FR28 | verified | The platform is private, behind a login, never exposed to search engines or social networks. | test_unauthenticated_is_401_and_noindex; test_bad_credentials |
| FR29 | verified | What the operator sees is exactly what a compliance review would see; there is no hidden scoring. | test_reviewer_cannot_write; test_operator_and_reviewer_see_identical_data |
| FR30 | blocked | The first market is the United Kingdom for the presentation; the call says Germany would be the pilot if the h | open in the capture; decided by Travis, François |
| FR31 | verified | A market is a parameter: a new country is added by configuration and connectors, not by changing the account m | test_market_is_a_parameter |
| FR32 | verified | A brand is a tenant: the platform serves other luxury houses later, and Bartholdi keeps the platform IP. | test_tenant_on_every_table_and_cross_tenant_read_is_empty |

## Data requirements

| id | state | requirement | evidence |
| --- | --- | --- | --- |
| DR-S1 | verified | Client input: the house's own account list and relationship notes | test_client_input_account_becomes_verified_on_external_fact |
| DR-S2 | deferred | External: partnerships the house has signed, public announcements | Same as FR4: partnership announcements need the house's list or a press source. Target: v0.3. |
| DR-S3 | verified | External: venues, sommeliers, restaurants and merchants that list the brand | test_more_than_one_external_source_and_client_input_land_in_one_store |
| DR-S4 | verified | External: the same listing classes for the benchmark brands | test_more_than_one_external_source_and_client_input_land_in_one_store |
| DR-S5 | deferred | External: Instagram and LinkedIn (OPEN, gated by FR27) | Social sources are disabled by rule until the OQ2 decision. Target: after OQ2. |
| DR-T1 | verified | Account: name, type, region, channel, verification status and basis, community potential 1 to 4, partnership s | test_account_is_the_unit_and_has_the_stated_fields |
| DR-T2 | verified | Partner venue: category, city, independence status and how confirmed | test_partner_confirmed_needs_basis |
| DR-T3 | verified | Event: date, host partner, capacity, status, invited by the partner | test_only_confirmed_partner_can_host |
| DR-T4 | verified | Registration: person, event or referring member, consent timestamp; created only by self registration | test_person_enters_only_through_registration_with_consent |
| DR-T5 | verified | Brand presence: brand, account, source, fetched_at; the benchmark overlay | test_benchmark_overlay_is_one_config_entry_and_same_grain |
| DR-T6 | verified | Action: geography, accounts, partner, status | test_action_targets_accounts_not_people |
| DR-C1 | verified | No individual identity, purchase history or inferred wealth as a filter | test_no_forbidden_fields_anywhere |
| DR-C2 | verified | The house builds, buys or receives no list of individuals to launch the pilot | test_person_enters_only_through_registration_with_consent |
| DR-C3 | verified | Hosted on secure servers by Bartholdi Labs; the deck calls the data 'completely anonymous' (OPEN, see OQ9) | test_store_and_app_bind_loopback_only |
| DR-C4 | verified | Nothing is exposed to search engines or social networks | test_unauthenticated_is_401_and_noindex |
| DR-Q1 | verified | A 'verified' account states how and when; without that it is unverified | test_client_input_account_becomes_verified_on_external_fact |
| DR-Q2 | verified | Independence is confirmed before a partner is listed | test_partner_confirmed_needs_basis |
| DR-Q3 | verified | Every external fact resolves to a source, a time and a locator; a fact whose source disappears is flagged stal | test_every_external_fact_carries_url_time_and_hash; test_vanished_presence_is_flagged_stale_not_deleted |
| DR-N1 | verified | Where in London and the other key UK cities the brand can be found | test_accounts_render_on_a_map_with_london_visible |
| DR-N2 | verified | Which accounts and geographies to deploy an exclusive action on | test_action_targets_accounts_not_people; test_filter_set_is_exactly_four |
| DR-N3 | verified | Registrations, attendance and referral effect at day 90 | test_club_summary_is_counts_only; test_day_90_read_is_counts_with_derivations |
| DR-N4 | verified | Where the benchmark brands are present and the house is not | test_every_figure_has_a_how_and_resolves |
| DR-N5 | deferred | Weight of known against unknown consumers (OPEN, gated by FR27) | Known versus unknown weight depends on DR-S5. Target: after OQ2. |
| DR-CN1 | verified | Maison operator, in the cockpit | test_operator_and_reviewer_see_identical_data |
| DR-CN2 | verified | Compliance reviewer, same view | test_operator_and_reviewer_see_identical_data |
| DR-CN3 | verified | Bartholdi, analytics sold back and reused across brands | test_export_is_open_formats_without_members |
| DR-CN4 | deferred | Partner venue: whether it gets any view is not stated (OPEN) | Whether a partner venue gets a view is not stated anywhere in the record. Target: after François answers. |

## Quality attribute scenarios

| id | state | requirement | evidence |
| --- | --- | --- | --- |
| QAW-001 | verified | A partner tries to hand over its guest list | test_person_enters_only_through_registration_with_consent |
| QAW-002 | verified | An operator looks for a filter on a named person | test_filter_set_is_exactly_four |
| QAW-003 | verified | A compliance reviewer asks to see what the operator sees | test_operator_and_reviewer_see_identical_data |
| QAW-004 | verified | An account shows as verified | test_client_input_account_becomes_verified_on_external_fact |
| QAW-005 | verified | A scraped listing says the brand is stocked at a venue | test_every_figure_has_a_how_and_resolves; test_every_external_fact_carries_url_time_and_hash; test_vanished_presence_is_flagged_stale_not_deleted |
| QAW-006 | verified | A connector is re-run on the same input | test_resolve_accounts_is_deterministic |
| QAW-007 | verified | A crawler or anonymous visitor reaches the platform | test_unauthenticated_is_401_and_noindex |
| QAW-008 | deferred | The house's IT asks where the data is processed | Processor chain and jurisdiction is a written deliverable, not a test; the container runs on this box and calls no model, but the document that names every processor is OQ7. Target: after OQ7. |
| QAW-009 | verified | A second market is added | test_market_is_a_parameter |
| QAW-010 | verified | A second luxury house is onboarded | test_tenant_on_every_table_and_cross_tenant_read_is_empty |
| QAW-011 | verified | A benchmark brand is toggled on the map | test_benchmark_overlay_is_one_config_entry_and_same_grain |
| QAW-012 | verified | An operator filters the cockpit by account type | test_filter_round_trip_under_one_second_on_1000_accounts |
| QAW-013 | deferred | Ten markets are loaded | Ten markets loaded is a load test on real connectors; the 1,000 account filter test covers the query side, the ingest side needs the sources of nine more markets. Target: when a second market exists. |
| QAW-014 | deferred | A first tool is shown to the client in September | Demonstrable by 2026-09-30 is a calendar fact; the tool is demonstrable today, the date is François's. Target: 2026-09-30. |
| QAW-015 | verified | A registered person asks to be forgotten | test_erasure_removes_person_and_registrations |
| QAW-016 | verified | Reconnaissance of named consumers on social networks is requested | test_social_source_cannot_be_enabled_without_decision |
| QAW-017 | deferred | The monthly hosting cost is asked for | Measured in documents/COST_TO_HOST_20260904.md; not a test. Target: done as a document. |
| QAW-018 | verified | An operator opens the cockpit | test_accounts_render_on_a_map_with_london_visible |
| QAW-019 | verified | The house decides to leave | test_export_is_open_formats_without_members |
| QAW-020 | verified | A comparison figure is questioned | test_every_figure_has_a_how_and_resolves |
