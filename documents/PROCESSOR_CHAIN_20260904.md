# Processor chain, as deployed on 2026-09-04 (QAW-008, input to OQ7)

Every system that touches the pilot's data, where it runs, and what it receives. This is
the current, box hosted deployment. The entity that will host the pilot for the client
(OQ7) is still Travis's decision; whichever it is, this table is what has to be re-issued
with the new hosting row before non-public client data loads.

| processor | what it receives | where it runs | jurisdiction | role |
| --- | --- | --- | --- | --- |
| Deathstar (this workstation), containers `billecart-app`, `billecart-ingest`, `billecart-store` | everything: the lakehouse tenant, the operational store, the logs | Barcelona, Spain, on premises | Spain, EU | hosting, processing |
| Deathstar-Lakehouse tenant `Billecart` (LanceDB files) | evidence units, requirement rows, source facts, projections | same machine, bind mounted | Spain, EU | storage |
| Tailscale (tailnet, `tailscale serve`) | encrypted transport between the operator's device and the cockpit; TLS certificate issuance | Tailscale coordination servers, relays if direct path fails | Tailscale Inc., USA; relays worldwide; traffic end to end encrypted, WireGuard | transport only, cannot read content |
| OpenStreetMap tile server, `tile.openstreetmap.org` | the operator's browser IP and the map viewport tiles it requests; never any account or member data | OpenStreetMap Foundation infrastructure | OSMF is a UK registered company; server location to confirm | map background, fetched by the viewer's browser, not by the app |
| Nominatim, `nominatim.openstreetmap.org` | account name and address strings for geocoding (venue addresses, public); never a person | OSMF public instance | as above, to confirm | geocoding, cached in `poc/data/geocode_cache.json` after first use |
| Retailer, venue and auction websites in `poc/registry/UK.json` | a brand name in a search URL, and the pilot's User-Agent with a contact address; never client data | each merchant's own hosting | UK companies; hosting varies | sources, not processors of client data |
| Proton Mail Bridge, SMTP 127.0.0.1:1025 | the health check's up/down notice (no content) | this machine, then Proton | Proton AG, Switzerland | alerting |

No model endpoint is called by the app. The only model in the pipeline is the CPU
embedder for requirement rows, run once on this machine.

Not in the chain by rule: Instagram, LinkedIn or any social network (FR27, QAW-016);
Google, Anthropic or any US hosted inference; any US hosted storage.

The test `test_processor_chain_names_every_outbound_host` fails if the code or the
registry gains an outbound host that this document does not name.
