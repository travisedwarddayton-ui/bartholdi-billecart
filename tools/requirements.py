#!/usr/bin/env python3
"""Capture the Billecart pilot requirements, then check every one against the record.

The process, run in this order and as run for the Beta copilot on this box:

    1. stakeholders and actors      who acts, who decides, who reviews
    2. business drivers             why the client and Bartholdi want it, quoted
    3. use cases                    what an actor does with the tool
    4. functional requirements      what the tool shall do, one testable
                                    acceptance criterion each, grounded
    5. data requirements            sources, types, consumers, constraints,
                                    quality rules, information needs
    6. open questions               where the record contradicts itself or is
                                    silent, recorded rather than resolved

Non-functional requirements are the quality attribute scenarios in
tools/qaw.py, produced by the SEI Quality Attribute Workshop method, and are
not repeated here.

Three honesty rules govern this file:

  * Every requirement cites units of artifacts/billecart_artifacts.parquet and
    quotes them. This refuses to write if a unit id is missing or a quote is
    not present verbatim in the row it claims.
  * `status` says how the requirement was reached. `stated` means a source
    says it. `derived` means it follows from stated ones and the derivation is
    written in `derivation`. `open` means the record contradicts itself or is
    silent, and the requirement must not be built until the question is
    answered by the people named in `decided_by`.
  * Nothing here is a stakeholder decision. No client was in the room. The
    rows record what the record says, and where it does not say.

    ~/.venvs/billecart/bin/python tools/requirements.py            # verify
    ~/.venvs/billecart/bin/python tools/requirements.py --write    # then write
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
from datetime import datetime, timezone

import pyarrow as pa
import pyarrow.parquet as pq

REPO = pathlib.Path(__file__).resolve().parent.parent
PARQUET = REPO / "artifacts" / "billecart_artifacts.parquet"
LAKEHOUSE = "/mnt/projects/Deathstar-Lakehouse/lance/Billecart"
EMBEDDER = "/mnt/projects/Deathstar-Lakehouse/etl/bartholdi_embed_cpu.py"
EMBED_PYTHON = "/mnt/projects/dev/hivemind/.venv/bin/python"

CAPTURE_ID = "REQ-BILLECART-V1-20260904"
CAPTURE_DATE = "2026-09-04"
METHOD = ("Stakeholder, driver, use case, functional, data, open question capture, "
          "evidence checked verbatim against the artifact table; ISO/IEC/IEEE 29148 "
          "shaped, as run for the Beta copilot")

R = dict

# ------------------------------------------------------------ 1. actors
ACTORS = [
    R(id="A1", name="Maison operator", role="Billecart-Salmon staff who reads the cockpit and decides "
      "where to deploy an action", evidence=[("D10", "Ce que le tableau de bord montre à un opérateur")]),
    R(id="A2", name="Partner venue", role="A club, merchant, hotel, distributor, golf or yacht club that "
      "holds its own guest list and sends its own invitations",
      evidence=[("D8", "Le club ou le commerçant invite depuis sa propre liste d'invités, via son propre canal.")]),
    R(id="A3", name="Person, then member", role="An individual who self-registers at a partner's "
      "invitation and may later nominate a +1",
      evidence=[("D8", "Un nom n'atteint Billecart qu'une fois la personne inscrite de son propre chef."),
                ("D9", "Chaque membre peut désigner un “+1” faisant grandir la communauté par cooptation.")]),
    R(id="A4", name="Bartholdi Labs", role="Builds and hosts the platform, owns the framework with the "
      "client, keeps the platform IP",
      evidence=[("D3", "construit et hébergé par Bartholdi Labs"), ("T:102", "we keep the IP")]),
    R(id="A5", name="Compliance reviewer", role="Sees exactly what the operator sees; the deck makes this "
      "a design property", evidence=[("D10", "exactement ce qu'une revue de conformité verrait")]),
    R(id="A6", name="François Hoehlinger", role="Owns the client relationship and the next client meeting; "
      "validates the pilot framework with Travis",
      evidence=[("E10", "Organize the next client meeting (François)"),
                ("E9", "Validate the framework of the pilot (Travis/François)")]),
    R(id="A7", name="Travis Dayton", role="Owns the pilot tool and the framework validation; says what is "
      "feasible", evidence=[("E9", "Validate the framework of the pilot (Travis/François)"),
                            ("T:107", "on your side, you just tell me, okay, that's what's feasible")]),
]

# --------------------------------------------------- 2. business drivers
DRIVERS = [
    R(id="BD1", title="Dinner with the ten best clients in any city",
      evidence=[("T:20", "if I go to Hong Kong or Tokyo, I would like to have a dinner with my 10 best client")]),
    R(id="BD2", title="Know the next hundred and the next thousand, not only the top ten",
      evidence=[("T:23", "who are your next 100, you know, and who are your next thousand")]),
    R(id="BD3", title="Reach people who look like the best clients but drink another brand",
      evidence=[("T:24", "how do I contact people that look like this, but they don't consume me and they take another fancy brand"),
                ("T:65", "how do I convince somebody who drinks brand A to switch")]),
    R(id="BD4", title="The house holds no end buyer file; every UK sale goes through a distributor, club or hotel",
      evidence=[("D2", "Billecart Salmon ne détient aujourd'hui aucune liste d'acheteurs finaux.")]),
    R(id="BD5", title="Rarity and access, never one more mailing list",
      evidence=[("D2", "Une maison indépendante capte l'attention par la rareté et l'accès, pas par la diffusion large.")]),
    R(id="BD6", title="Heavy, discreet consumers are invisible today",
      evidence=[("T:32", "there are people who are actually consuming a lot and they are quite discreet about that")]),
    R(id="BD7", title="Bartholdi: replicate per country and per brand, keep the IP",
      evidence=[("T:102", "every six months we do a new country"), ("T:102", "we keep the IP"),
                ("T:77", "we could create a generic luxury brand platform"), ("T:78", "I think so.")]),
    R(id="BD8", title="A first tool in front of the client during September 2026",
      evidence=[("E8", "present them a first tool during the month of september")]),
]

# ------------------------------------------------------- 3. use cases
USE_CASES = [
    R(id="UC1", actor="A1", title="Map the UK accounts in one cockpit",
      evidence=[("E4", "map their customers and track their habits (data visualization)"),
                ("T:28", "a small cockpit of okay those are the places in London where you can potentially find my brand")]),
    R(id="UC2", actor="A1", title="Compare against matching brands with a toggle",
      evidence=[("E6", "comparison points with matching brands such as Bollinger, Pol Roger or Petrossian"),
                ("T:49", "you have an off switch and you say this is Ferrari")]),
    R(id="UC3", actor="A2", title="Host an event at an independent partner venue",
      evidence=[("D7", "Chaque événement se tient dans un lieu déjà existant. Ni bien immobilier, ni bail, ni coût fixe.")]),
    R(id="UC4", actor="A3", title="Be invited by a partner and register oneself",
      evidence=[("D8", "Un nom n'atteint Billecart qu'une fois la personne inscrite de son propre chef.")]),
    R(id="UC5", actor="A1", title="Target and deploy an exclusive action on a geography",
      evidence=[("E6", "visualize, understand, target and deploy exclusive actions on specific geographies")]),
    R(id="UC6", actor="A4", title="Ingest external sources and the client's own input",
      evidence=[("E4", "a Pilot tool capable of tracking the date from various external sources")]),
    R(id="UC7", actor="A1", title="Read the pilot at day 90",
      evidence=[("D11", "Volume d'inscriptions, présence et effet de parrainage évalués au regard de la base des neuf comptes.")]),
    R(id="UC8", actor="A4", title="Reconnaissance of known consumers on social networks (OPEN, see OQ2)",
      evidence=[("D10", "nous lancerons une reconnaissance complète sur le territoire des consommateurs “connus” de la marque (via Instagram, Linkedin, autres réseaux clés)")]),
]

# ------------------------------------------- 4. functional requirements
# acceptance: one testable criterion. status: stated | derived | open.
FUNCTIONAL = [
    # UC6 ingest
    R(id="FR1", uc="UC6", status="stated",
      statement="The tool shall ingest facts from more than one external source and from the client's own "
                "input into a single account store.",
      acceptance="At least two external connectors and one client input path write rows into the same "
                 "account table; each row names its source.",
      evidence=[("E4", "a Pilot tool capable of tracking the date from various external sources")]),
    R(id="FR2", uc="UC6", status="stated",
      statement="Every fact about an account shall carry how and when it was confirmed, and from where.",
      acceptance="100 percent of account rows have non-null verification_method, verified_at and source "
                 "locator; a row missing any of the three renders as unverified.",
      evidence=[("D6", "Chaque compte indique comment et quand la relation a été confirmée.")]),
    R(id="FR3", uc="UC6", status="stated",
      statement="The client's own account list is the day one input the cockpit reads.",
      acceptance="The nine accounts of the deck load from a client supplied file and appear on first "
                 "render, each marked with the client as source and 'to confirm' until a second source exists.",
      evidence=[("D5", "C'est la liste de départ que lit le tableau de bord du pilote dès le premier jour"),
                ("D5", "Neuf comptes, cartographiés et vérifiés")]),
    R(id="FR4", uc="UC6", status="stated",
      statement="External sources include partnerships the house has signed and the venues, sommeliers "
                "and merchants where the brand is sold.",
      acceptance="One connector per source class returns rows with url, fetched_at and a content hash.",
      evidence=[("T:40", "I can also look at the partnerships they sign and so on. Even if they are quite discrete, you can scrap that."),
                ("T:41", "Those are the commercial partnership or the Somelier or the small caves")]),
    R(id="FR5", uc="UC6", status="derived",
      statement="Ingestion shall be idempotent: re-running a source converges to the same rows.",
      derivation="FR1 plus FR2: a fact with a source and a timestamp has a natural key (source, locator, "
                 "account), so a re-run updates that key rather than adding a row. Required by the "
                 "architecture rules of this box.",
      acceptance="Running the same connector twice on the same input yields the same row count and zero "
                 "duplicate (source, locator, account) keys.",
      evidence=[("E4", "a Pilot tool capable of tracking the date from various external sources")]),
    # UC1 map
    R(id="FR6", uc="UC1", status="stated",
      statement="The unit of record and of display is the account: club, distributor, hotel, department "
                "store, auction house, network. No individual is named or tracked.",
      acceptance="The account schema has no person fields; a query for any person identifier against "
                 "the account store returns nothing because no such column exists.",
      evidence=[("D6", "Chaque carte est un club, un distributeur ou un hôtel. Aucun particulier n'est nommé ni suivi."),
                ("D10", "Le compte reste l'unité d'enregistrement tant qu'une personne ne s'est pas inscrite elle-même.")]),
    R(id="FR7", uc="UC1", status="stated",
      statement="Each account shows a verification status: verified, to confirm, or unverified.",
      acceptance="Every card renders one of the three states and the how and when behind it (FR2).",
      evidence=[("D6", "Chaque compte indique comment et quand la relation a été confirmée."),
                ("D5", "À CONFIRMER")]),
    R(id="FR8", uc="UC1", status="stated",
      statement="Each account carries a community potential rating on a four point scale, with its basis "
                "shown.",
      acceptance="community_potential is an integer 1 to 4 with a non-null basis text; the UI shows both.",
      evidence=[("D6", "Une notation simple en quatre points signale où un partenariat pourrait s'étendre à des événements.")]),
    R(id="FR9", uc="UC1", status="stated",
      statement="Accounts filter by type in one click: private club, distributor, hotel, auction house.",
      acceptance="Selecting a type reduces the visible set to that type only, without a page reload.",
      evidence=[("D6", "Clubs privés, distributeurs, hôtellerie et maisons de vente, filtrés en un clic.")]),
    R(id="FR10", uc="UC1", status="stated",
      statement="Accounts render on a map, current and potential, by geography.",
      acceptance="Every account with a resolvable address is a pin; the map is filterable by the same "
                 "filters as the list; London and the other key UK cities are visible at first render.",
      evidence=[("T:49", "it's a map of those are your potential current customers and potential customers"),
                ("T:40", "You have London, you have few other key cities where you might find those high networks people"),
                ("E6", "specific geographies")]),
    R(id="FR11", uc="UC1", status="open", decided_by="Travis, François",
      statement="The tool shall 'track their habits'. At account grain this has no agreed definition, "
                "and per person purchase history is banned by the deck.",
      derivation="E4 asks for habits; D8 forbids purchase history and inferred wealth as filters. What "
                 "'habit' means for an account (cuvées stocked, event cadence, channel) must be named.",
      acceptance="Blocked until a written definition of account level habit exists.",
      evidence=[("E4", "map their customers and track their habits"),
                ("D8", "L'identité individuelle, l'historique d'achat et le patrimoine déduit ne sont jamais disponibles comme filtres.")]),
    # UC2 compare
    R(id="FR12", uc="UC2", status="stated",
      statement="The cockpit overlays the presence of a matching brand on the same account map, toggled "
                "per brand: Bollinger, Pol Roger, Petrossian, and H. Moser & Cie from the deck benchmark.",
      acceptance="Toggling a brand adds or removes exactly that brand's layer; the layer uses the same "
                 "account grain and the same source rules as the house's own accounts.",
      evidence=[("E6", "comparison points with matching brands such as Bollinger, Pol Roger or Petrossian"),
                ("T:49", "you have an off switch and you say this is Ferrari"),
                ("D4", "H. Moser & Cie")]),
    R(id="FR13", uc="UC2", status="derived",
      statement="The comparison measure shall be a stated, mechanical derivation over sourced rows, "
                "never a judgement.",
      derivation="D10 makes the operator view identical to the compliance view, so a score that cannot "
                 "be explained to a reviewer is not allowed on screen. The measure for a benchmark "
                 "brand is therefore counts and overlaps over rows that carry a source (FR2).",
      acceptance="Every comparison figure on screen has a 'how computed' text and resolves to the rows "
                 "it was computed from.",
      evidence=[("D10", "Ce que le tableau de bord montre à un opérateur est exactement ce qu'une revue de conformité verrait.")]),
    # UC3 events
    R(id="FR14", uc="UC3", status="stated",
      statement="Events are hosted at existing partner venues; there is no dedicated venue, lease or "
                "fixed cost.",
      acceptance="An event cannot be saved without a host partner from the directory.",
      evidence=[("D7", "Chaque événement se tient dans un lieu déjà existant. Ni bien immobilier, ni bail, ni coût fixe."),
                ("D3", "Des lieux partenaires, aucun bien immobilier dédié")]),
    R(id="FR15", uc="UC3", status="stated",
      statement="A partner enters the directory only once its independence, family or member owned, is "
                "confirmed; conglomerate owned venues are excluded.",
      acceptance="Partner rows have independence_status in {confirmed, excluded, pending}; only "
                 "confirmed partners can host; the Wentworth Club and MDL marinas load as excluded.",
      evidence=[("D7", "Chaque partenaire est confirmé comme familial ou détenu par ses membres avant de rejoindre le répertoire."),
                ("D10", "Le Wentworth Club et les marinas opérées par MDL ont été examinés et écartés sur cette base.")]),
    R(id="FR16", uc="UC3", status="stated",
      statement="The partner directory spans categories: cigar merchants, golf clubs, yacht clubs, "
                "alongside the house itself.",
      acceptance="partner.category is an open enumeration seeded with cigars, golf, sailing, wine, club, "
                 "hotel; the directory lists all categories in one view.",
      evidence=[("D7", "Cavistes à cigares, clubs de golf et yacht clubs figurent dans le même répertoire que la maison elle-même.")]),
    R(id="FR17", uc="UC3", status="derived",
      statement="An event record carries date, host partner, capacity, status and the fact that the "
                "partner sends the invitations.",
      derivation="D11 names two partners confirming dates and sending their own invitations; D7 names "
                 "the venue rule. The fields follow from what the day 15 step needs to record.",
      acceptance="event has date, partner_id, capacity, status in {in_preparation, confirmed, held}, "
                 "invited_by = partner; none nullable.",
      evidence=[("D11", "Sautter of Mount Street et Swinley Forest confirment les dates, les partenaires envoient leurs propres invitations."),
                ("D7", "Une visite de cave à Mareuil sur Aÿ est le seul événement que Billecart organise sur son propre terrain.")]),
    # UC4 reach
    R(id="FR18", uc="UC4", status="stated",
      statement="The partner holds its list and invites through its own channel; no guest list is "
                "transmitted to the house.",
      acceptance="There is no upload path for a partner guest list; the invitation step stores only "
                 "the partner, the event and a count, never names.",
      evidence=[("D8", "Le club ou le commerçant invite depuis sa propre liste d'invités, via son propre canal.")]),
    R(id="FR19", uc="UC4", status="stated",
      statement="A person record exists only after the person registers of their own accord, and is "
                "bound to the event and to their consent.",
      acceptance="person rows cannot be inserted except by the registration endpoint, which requires "
                 "event_id and a consent timestamp; zero person rows without both.",
      evidence=[("D8", "Un nom n'atteint Billecart qu'une fois la personne inscrite de son propre chef."),
                ("D3", "Un nom n'arrive qu'une fois la personne inscrite de son propre chef.")]),
    R(id="FR20", uc="UC4", status="stated",
      statement="Growth is by referral only: a member may nominate one +1.",
      acceptance="A registration either comes from a partner event or from exactly one referring "
                 "member; a member's +1 count cannot exceed one.",
      evidence=[("D3", "croissance uniquement par parrainage"),
                ("D9", "Chaque membre peut désigner un “+1” faisant grandir la communauté par cooptation.")]),
    R(id="FR21", uc="UC4", status="stated",
      statement="The founding cohort is 150 to 300 members seeded from the nine accounts.",
      acceptance="The cockpit shows cohort size against the 150 to 300 band and the share that came "
                 "through each of the nine accounts.",
      evidence=[("D3", "150 à 300 membres fondateurs")]),
    # UC5 target
    R(id="FR22", uc="UC5", status="stated",
      statement="Targeting filters are limited to account type, region, partnership status and "
                "community potential.",
      acceptance="The filter set is exactly those four; adding a fifth requires a code change that "
                 "fails a test.",
      evidence=[("D8", "Les filtres portent sur le type de compte, la région et le statut du partenariat, jamais sur une personne nommée.")]),
    R(id="FR23", uc="UC5", status="stated",
      statement="Individual identity, purchase history and inferred wealth are never available as filters.",
      acceptance="No column of those kinds exists in the account or partner schema; a schema test "
                 "asserts their absence.",
      evidence=[("D8", "L'identité individuelle, l'historique d'achat et le patrimoine déduit ne sont jamais disponibles comme filtres.")]),
    R(id="FR24", uc="UC5", status="stated",
      statement="An operator can define an exclusive action and attach it to a geography and a set of "
                "accounts.",
      acceptance="action has geography, account_ids, partner_id, status; it appears on the map as the "
                 "set it targets.",
      evidence=[("E6", "visualize, understand, target and deploy exclusive actions on specific geographies")]),
    # UC7 read
    R(id="FR25", uc="UC7", status="stated",
      statement="At day 90 the cockpit reports registration volume, attendance and referral effect "
                "against the nine account base.",
      acceptance="Three figures with their derivation: registrations by account, attendance by event, "
                 "share of registrations that came through a +1.",
      evidence=[("D11", "Volume d'inscriptions, présence et effet de parrainage évalués au regard de la base des neuf comptes.")]),
    R(id="FR26", uc="UC7", status="stated",
      statement="Day 0 delivers two tools: the known customer analysis and the mapping platform.",
      acceptance="Both are reachable from one login by the client meeting date.",
      evidence=[("D11", "Lancement de l’outil d’analyse des clients connus."),
                ("D11", "Lancement de l’outil de plateforme pour évaluation de la cartographie.")]),
    # UC8 reconnaissance, open
    R(id="FR27", uc="UC8", status="open", decided_by="Travis, François, then the client",
      statement="Reconnaissance of known consumers on Instagram, LinkedIn and other networks to weigh "
                "known against unknown consumers.",
      derivation="D10 promises it on the same slide that promises no silent profiling and no "
                 "individual scoring; D6 says no individual is named or tracked. Storing named people "
                 "scraped from social networks for a marketing target list also needs a lawful basis "
                 "under GDPR and UK GDPR that no source names.",
      acceptance="Blocked. Off by default. Not built until a written decision names the lawful basis "
                 "and reconciles it with FR6 and FR23.",
      evidence=[("D10", "nous lancerons une reconnaissance complète sur le territoire des consommateurs “connus” de la marque (via Instagram, Linkedin, autres réseaux clés)"),
                ("D10", "Il n'y a aucun scoring d'individus en coulisses."),
                ("T:30", "on Instagram, we know who are our consumer because they post about us")]),
    # platform
    R(id="FR28", uc="UC1", status="stated",
      statement="The platform is private, behind a login, never exposed to search engines or social "
                "networks.",
      acceptance="Every route returns 401 unauthenticated; every response carries noindex; robots "
                 "disallows all.",
      evidence=[("D3", "Le pilote vit derrière une connexion, construit et hébergé par Bartholdi Labs, jamais exposé aux moteurs de recherche ou aux réseaux sociaux.")]),
    R(id="FR29", uc="UC1", status="stated",
      statement="What the operator sees is exactly what a compliance review would see; there is no "
                "hidden scoring.",
      acceptance="One render path for all roles; every score on screen shows its basis; a test diffs "
                 "the operator and reviewer views to zero.",
      evidence=[("D10", "Ce que le tableau de bord montre à un opérateur est exactement ce qu'une revue de conformité verrait."),
                ("D10", "Il n'y a aucun scoring d'individus en coulisses.")]),
    R(id="FR30", uc="UC6", status="open", decided_by="Travis, François",
      statement="The first market is the United Kingdom for the presentation; the call says Germany "
                "would be the pilot if the house signs.",
      derivation="E3 and D1 fix UK for the deck; T:69 says Germany. The tool must be market "
                 "parametric either way (FR31), but the first real data load needs one answer.",
      acceptance="Blocked for the data load only; the model is market parametric regardless.",
      evidence=[("E3", "we will use the United Kingdom, second market of champagne in volume"),
                ("T:69", "Germany will be the pilot if we sign with them")]),
    R(id="FR31", uc="UC6", status="stated",
      statement="A market is a parameter: a new country is added by configuration and connectors, "
                "not by changing the account model.",
      acceptance="Adding a market touches config and connector registration only; the account, partner, "
                 "event and registration schemas are unchanged, asserted by a test.",
      evidence=[("T:102", "every six months we do a new country"),
                ("T:95", "Can you imagine what we can do if we focus on your 10 key markets?")]),
    R(id="FR32", uc="UC6", status="stated",
      statement="A brand is a tenant: the platform serves other luxury houses later, and Bartholdi keeps "
                "the platform IP.",
      acceptance="Tenant id on every table; a cross tenant read returns zero rows in a test; the "
                 "benchmark brands of FR12 are data, not tenants.",
      evidence=[("T:77", "we could create a generic luxury brand platform"), ("T:78", "I think so."),
                ("T:102", "we keep the IP")]),
]

# ------------------------------------------------ 5. data requirements
DATA = [
    R(id="DR-S1", category="source", title="Client input: the house's own account list and relationship notes",
      evidence=[("D5", "C'est la liste de départ que lit le tableau de bord du pilote dès le premier jour"),
                ("E4", "their input")]),
    R(id="DR-S2", category="source", title="External: partnerships the house has signed, public announcements",
      evidence=[("T:40", "I can also look at the partnerships they sign and so on. Even if they are quite discrete, you can scrap that.")]),
    R(id="DR-S3", category="source", title="External: venues, sommeliers, restaurants and merchants that list the brand",
      evidence=[("T:41", "Those are the commercial partnership or the Somelier or the small caves"),
                ("T:16", "They are sold to Somelier or Star Restaurant.")]),
    R(id="DR-S4", category="source", title="External: the same listing classes for the benchmark brands",
      evidence=[("E6", "comparison points with matching brands such as Bollinger, Pol Roger or Petrossian")]),
    R(id="DR-S5", category="source", title="External: Instagram and LinkedIn (OPEN, gated by FR27)",
      evidence=[("T:29", "Instagram, LinkedIn."), ("D10", "via Instagram, Linkedin, autres réseaux clés")]),
    R(id="DR-T1", category="type", title="Account: name, type, region, channel, verification status and basis, "
      "community potential 1 to 4, partnership status, market, tenant",
      evidence=[("D6", "Chaque carte est un club, un distributeur ou un hôtel."),
                ("D8", "Les filtres portent sur le type de compte, la région et le statut du partenariat")]),
    R(id="DR-T2", category="type", title="Partner venue: category, city, independence status and how confirmed",
      evidence=[("D7", "Chaque partenaire est confirmé comme familial ou détenu par ses membres avant de rejoindre le répertoire.")]),
    R(id="DR-T3", category="type", title="Event: date, host partner, capacity, status, invited by the partner",
      evidence=[("D11", "les partenaires envoient leurs propres invitations")]),
    R(id="DR-T4", category="type", title="Registration: person, event or referring member, consent timestamp; "
      "created only by self registration",
      evidence=[("D8", "Un nom n'atteint Billecart qu'une fois la personne inscrite de son propre chef.")]),
    R(id="DR-T5", category="type", title="Brand presence: brand, account, source, fetched_at; the benchmark overlay",
      evidence=[("E6", "comparison points with matching brands")]),
    R(id="DR-T6", category="type", title="Action: geography, accounts, partner, status",
      evidence=[("E6", "deploy exclusive actions on specific geographies")]),
    R(id="DR-C1", category="constraint", title="No individual identity, purchase history or inferred wealth as a filter",
      evidence=[("D8", "L'identité individuelle, l'historique d'achat et le patrimoine déduit ne sont jamais disponibles comme filtres.")]),
    R(id="DR-C2", category="constraint", title="The house builds, buys or receives no list of individuals to launch the pilot",
      evidence=[("D10", "Billecart ne construit, n'achète ni ne reçoit de liste de particuliers pour lancer ce pilote.")]),
    R(id="DR-C3", category="constraint", title="Hosted on secure servers by Bartholdi Labs; the deck calls the data "
      "'completely anonymous' (OPEN, see OQ9)",
      evidence=[("D3", "Le projet est hébergé sur des serveurs sécurisé et la date est complètement anonyme.")]),
    R(id="DR-C4", category="constraint", title="Nothing is exposed to search engines or social networks",
      evidence=[("D3", "jamais exposé aux moteurs de recherche ou aux réseaux sociaux")]),
    R(id="DR-Q1", category="quality", title="A 'verified' account states how and when; without that it is unverified",
      evidence=[("D6", "Chaque compte indique comment et quand la relation a été confirmée.")]),
    R(id="DR-Q2", category="quality", title="Independence is confirmed before a partner is listed",
      evidence=[("D7", "Chaque partenaire est confirmé comme familial ou détenu par ses membres avant de rejoindre le répertoire.")]),
    R(id="DR-Q3", category="quality", title="Every external fact resolves to a source, a time and a locator; "
      "a fact whose source disappears is flagged stale, not deleted",
      evidence=[("T:40", "you can scrap that"), ("D6", "comment et quand la relation a été confirmée")]),
    R(id="DR-N1", category="information_need", title="Where in London and the other key UK cities the brand can be found",
      evidence=[("T:28", "those are the places in London where you can potentially find my brand")]),
    R(id="DR-N2", category="information_need", title="Which accounts and geographies to deploy an exclusive action on",
      evidence=[("E6", "visualize, understand, target and deploy exclusive actions on specific geographies")]),
    R(id="DR-N3", category="information_need", title="Registrations, attendance and referral effect at day 90",
      evidence=[("D11", "Volume d'inscriptions, présence et effet de parrainage")]),
    R(id="DR-N4", category="information_need", title="Where the benchmark brands are present and the house is not",
      evidence=[("T:24", "they don't consume me and they take another fancy brand")]),
    R(id="DR-N5", category="information_need", title="Weight of known against unknown consumers (OPEN, gated by FR27)",
      evidence=[("D10", "établir un poids clé des consommateurs connus (vs non connus)")]),
    R(id="DR-CN1", category="consumer", title="Maison operator, in the cockpit",
      evidence=[("D10", "Ce que le tableau de bord montre à un opérateur")]),
    R(id="DR-CN2", category="consumer", title="Compliance reviewer, same view",
      evidence=[("D10", "exactement ce qu'une revue de conformité verrait")]),
    R(id="DR-CN3", category="consumer", title="Bartholdi, analytics sold back and reused across brands",
      evidence=[("T:104", "we can sell back the analytics to the people who need"),
                ("T:102", "we start to sell that to other other brands")]),
    R(id="DR-CN4", category="consumer", title="Partner venue: whether it gets any view is not stated (OPEN)",
      evidence=[("D8", "Le club ou le commerçant invite depuis sa propre liste d'invités, via son propre canal.")]),
]

# --------------------------------------------------- 6. open questions
OPEN = [
    R(id="OQ1", title="UK or Germany as the first market for real data", decided_by="Travis, François",
      evidence=[("E3", "we will use the United Kingdom"), ("T:69", "Germany will be the pilot if we sign with them")]),
    R(id="OQ2", title="Social network reconnaissance of named consumers against the deck's own no profiling rule, "
      "and its lawful basis under GDPR and UK GDPR", decided_by="Travis, François, then the client",
      evidence=[("D10", "nous lancerons une reconnaissance complète"), ("D10", "Il n'y a aucun scoring d'individus en coulisses.")]),
    R(id="OQ3", title="What 'habits' means at account grain", decided_by="Travis, François",
      evidence=[("E4", "track their habits"), ("D8", "l'historique d'achat")]),
    R(id="OQ4", title="The value case: a 15 to 30 percent uplift was voiced and also called speculative on the same call",
      decided_by="François with the client",
      evidence=[("T:96", "Do an uplift of 15, 30% of your revenue"), ("T:58", "it's super speculative"),
                ("T:103", "I don't think we can really get to, we can increase your revenue by X percentage")]),
    R(id="OQ5", title="Budget: the house may not pay much; pricing model undecided (setup plus subscription "
      "was floated)", decided_by="François, Travis",
      evidence=[("T:95", "I'm not sure that this house can pay so much"),
                ("T:100", "like an implementation for a thousand euros and then a 200 euro a month follow up")]),
    R(id="OQ6", title="The nine accounts are marked verified in the deck with no evidence trail; who verified, how, when",
      decided_by="François",
      evidence=[("D5", "Neuf comptes, cartographiés et vérifiés"), ("D1", "Comptes UK déjà cartographiés et vérifiés")]),
    R(id="OQ7", title="Hosting entity and processing chain: 'hosted by Bartholdi Labs' against the group's "
      "licence free Labs posture and its EU sovereignty gap", decided_by="Travis",
      evidence=[("D3", "construit et hébergé par Bartholdi Labs"), ("D3", "hébergé sur des serveurs sécurisé")]),
    R(id="OQ8", title="What the comparison against Bollinger, Pol Roger and Petrossian measures", decided_by="Travis, François",
      evidence=[("E6", "comparison points with matching brands such as Bollinger, Pol Roger or Petrossian")]),
    R(id="OQ9", title="'Completely anonymous' data against a registration that creates a named record",
      decided_by="Travis, François",
      evidence=[("D3", "la date est complètement anonyme"), ("D8", "Un nom n'atteint Billecart")]),
    R(id="OQ10", title="Cost to host, the homework Travis took", decided_by="Travis",
      evidence=[("T:100", "i'll need to do homework on what is the cost to host")]),
    R(id="OQ11", title="Client data exit: Bartholdi keeps the IP; what the house keeps is not stated",
      decided_by="François, Travis",
      evidence=[("T:102", "we keep the IP")]),
]


# ------------------------------------------------------------ verification
def verify(rows: dict[str, str]) -> list[str]:
    problems = []
    seen = set()
    for group, items in (("actor", ACTORS), ("driver", DRIVERS), ("use_case", USE_CASES),
                         ("functional", FUNCTIONAL), ("data", DATA), ("open", OPEN)):
        for it in items:
            if it["id"] in seen:
                problems.append(f"{it['id']}: duplicate id")
            seen.add(it["id"])
            if not it.get("evidence"):
                problems.append(f"{it['id']}: no evidence")
            for uid, quote in it.get("evidence", []):
                row = rows.get(uid)
                if row is None:
                    problems.append(f"{it['id']}: {uid} is not in the artifact table")
                elif quote not in row:
                    problems.append(f"{it['id']}: {uid} does not contain {quote!r}")
            if group == "functional":
                if it["status"] not in ("stated", "derived", "open"):
                    problems.append(f"{it['id']}: bad status {it['status']}")
                if it["status"] in ("derived", "open") and not it.get("derivation"):
                    problems.append(f"{it['id']}: {it['status']} without a derivation")
                if it["status"] == "open" and not it.get("decided_by"):
                    problems.append(f"{it['id']}: open without decided_by")
                if not it.get("acceptance"):
                    problems.append(f"{it['id']}: no acceptance criterion")
    return problems


def embed(texts: list[str]) -> list[list[float]] | None:
    if not (pathlib.Path(EMBED_PYTHON).exists() and pathlib.Path(EMBEDDER).exists()):
        return None
    res = subprocess.run([EMBED_PYTHON, EMBEDDER, "--stdio"], input=json.dumps(texts).encode(),
                         capture_output=True, timeout=3600)
    if res.returncode != 0:
        print("embedder failed, writing without vectors:", res.stderr.decode("utf-8", "replace")[-300:])
        return None
    try:
        return json.loads(res.stdout.decode("utf-8"))
    except Exception:
        return None


def build_rows() -> list[dict]:
    out = []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def base(it, category, group):
        return {
            "requirement_id": it["id"], "capture_id": CAPTURE_ID, "capture_date": CAPTURE_DATE,
            "method": METHOD, "group": group, "category": category,
            "title": it.get("title") or it.get("name") or it.get("statement", "")[:120],
            "statement": it.get("statement") or it.get("role") or it.get("title") or "",
            "use_case_id": it.get("uc") or "", "actor_id": it.get("actor") or "",
            "status": it.get("status") or ("open" if group == "open_question" else "stated"),
            "derivation": it.get("derivation") or "", "acceptance_criterion": it.get("acceptance") or "",
            "decided_by": it.get("decided_by") or "",
            "evidence_unit_ids": [e[0] for e in it["evidence"]],
            "evidence_quotes": [e[1] for e in it["evidence"]],
            "evidence_checked": True, "source_table": "artifacts/billecart_artifacts.parquet",
            "authored_by": "Architect, acting for Bartholdi Labs; no client stakeholder present",
            "written_at": now,
        }
    for it in ACTORS:
        out.append(base(it, "actor", "stakeholder"))
    for it in DRIVERS:
        out.append(base(it, "business_driver", "driver"))
    for it in USE_CASES:
        out.append(base(it, "use_case", "use_case"))
    for it in FUNCTIONAL:
        out.append(base(it, "functional", "functional"))
    for it in DATA:
        out.append(base(it, it["category"], "data"))
    for it in OPEN:
        out.append(base(it, "open_question", "open_question"))
    return out


SCHEMA = pa.schema([
    ("requirement_id", pa.string()), ("capture_id", pa.string()), ("capture_date", pa.string()),
    ("method", pa.string()), ("group", pa.string()), ("category", pa.string()),
    ("title", pa.string()), ("statement", pa.string()), ("use_case_id", pa.string()),
    ("actor_id", pa.string()), ("status", pa.string()), ("derivation", pa.string()),
    ("acceptance_criterion", pa.string()), ("decided_by", pa.string()),
    ("evidence_unit_ids", pa.list_(pa.string())), ("evidence_quotes", pa.list_(pa.string())),
    ("evidence_checked", pa.bool_()), ("source_table", pa.string()), ("authored_by", pa.string()),
    ("written_at", pa.string()), ("vector", pa.list_(pa.float32())),
])


def write_report(rows: list[dict]) -> None:
    by = {}
    for r in rows:
        by.setdefault(r["group"], []).append(r)
    L = [f"# Requirements capture, Billecart Lovers pilot ({CAPTURE_ID})", "",
         f"Generated by tools/requirements.py on {CAPTURE_DATE} from "
         "artifacts/billecart_artifacts.parquet. Every quote below was checked verbatim against "
         "the row it cites before this file was written. No client stakeholder was present; the "
         "rows record what the record says and where it is silent.", "",
         f"Method: {METHOD}.", "",
         "| group | rows |", "| --- | --- |"]
    L += [f"| {g} | {len(v)} |" for g, v in by.items()]
    fr = by.get("functional", [])
    L += ["", f"Functional: {sum(1 for r in fr if r['status']=='stated')} stated, "
          f"{sum(1 for r in fr if r['status']=='derived')} derived, "
          f"{sum(1 for r in fr if r['status']=='open')} open (blocked until decided).", ""]
    for g, title in (("stakeholder", "1. Stakeholders and actors"), ("driver", "2. Business drivers"),
                     ("use_case", "3. Use cases"), ("functional", "4. Functional requirements"),
                     ("data", "5. Data requirements"), ("open_question", "6. Open questions")):
        L += [f"## {title}", ""]
        for r in by.get(g, []):
            head = f"**{r['requirement_id']}**"
            if r["use_case_id"]:
                head += f" ({r['use_case_id']}, {r['status']})"
            elif g == "data":
                head += f" ({r['category']})"
            elif r["decided_by"]:
                head += f" (decided by {r['decided_by']})"
            L.append(f"- {head} {r['statement'] if g == 'functional' else r['title']}")
            if r["derivation"]:
                L.append(f"  Derivation: {r['derivation']}")
            if r["acceptance_criterion"]:
                L.append(f"  Acceptance: {r['acceptance_criterion']}")
            if g == "functional" and r["decided_by"]:
                L.append(f"  Decided by: {r['decided_by']}")
            for uid, q in zip(r["evidence_unit_ids"], r["evidence_quotes"]):
                L.append(f"  {uid}: \"{q}\"")
        L.append("")
    (REPO / "documents").mkdir(exist_ok=True)
    (REPO / "documents" / f"REQUIREMENTS_{CAPTURE_DATE.replace('-', '')}.md").write_text("\n".join(L), "utf-8")


def main() -> int:
    rows = {r["unit_id"]: (r["text"] or "")
            for r in pq.read_table(PARQUET, columns=["unit_id", "text"]).to_pylist()}
    problems = verify(rows)
    out = build_rows()
    groups = {}
    for r in out:
        groups[r["group"]] = groups.get(r["group"], 0) + 1
    print(CAPTURE_ID, CAPTURE_DATE)
    print("  " + ", ".join(f"{g}={n}" for g, n in groups.items()))
    fr = [r for r in out if r["group"] == "functional"]
    print(f"  functional: {sum(1 for r in fr if r['status']=='stated')} stated, "
          f"{sum(1 for r in fr if r['status']=='derived')} derived, "
          f"{sum(1 for r in fr if r['status']=='open')} open")
    if problems:
        print("\nEVIDENCE DOES NOT MATCH THE ARTIFACT TABLE")
        for p in problems:
            print("  " + p)
        return 1
    print("  every quote present verbatim in the row it cites")
    write_report(out)
    print(f"  wrote documents/REQUIREMENTS_{CAPTURE_DATE.replace('-', '')}.md")
    if "--write" not in sys.argv:
        print("dry run. pass --write to store in the lakehouse")
        return 0

    import lancedb
    texts = [f"{r['requirement_id']}. {r['title']}. {r['statement']} {r['acceptance_criterion']}" for r in out]
    vecs = embed(texts)
    for i, r in enumerate(out):
        r["vector"] = [float(x) for x in vecs[i]] if vecs else []
    table = pa.Table.from_pylist(out, schema=SCHEMA)
    db = lancedb.connect(LAKEHOUSE)
    existing = set(db.list_tables().tables) if hasattr(db.list_tables(), "tables") else set(db.list_tables())
    name = "requirements"
    if name in existing:
        db.open_table(name).merge_insert("requirement_id").when_matched_update_all() \
            .when_not_matched_insert_all().execute(table)
        print(f"merged {len(out)} rows into Billecart.{name}")
    else:
        db.create_table(name, table)
        print(f"created Billecart.{name} with {len(out)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
