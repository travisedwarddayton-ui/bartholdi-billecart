"""The content of the four pages, as claims with evidence (design 5.3).

Every claim names its evidence: `artifacts:<unit>:0` for the email (E), deck (D) and call
(T) units, `conversations:<id>:<chunk>` for the mails, `mail_attachments:<id>:<chunk>` for
the two later decks, `public:<key>` for a public figure in external_sources.json, and
`metrics` for a measured figure. A statement carries the verbatim span it rests on; the
grounding gate checks the span and every number. Nothing here is a source: the sources
are the units. Written 2026-09-15 from documents/RESEARCH_cxo_2026-09-15.md.

Tags a reader sees: [call] the 3 September debrief, [deck] the house's deck of 4 and
13 September, [mail] the mails of 31 August and 13 September, [measured] figures from
the running pilot, [public] a public source named in external_sources.json,
[assumption] an input that is not yet on paper.
"""

PAGES = [
    {"page": "data", "title": "Data", "kicker": "What is held today, measured"},
    {"page": "information", "title": "Information", "kicker": "What the data says"},
    {"page": "business_case", "title": "Business case", "kicker": "What it costs and what breaks the number",
     "sensitivity_heading": "Sensitivity: the venues that join"},
    {"page": "value", "title": "Value", "kicker": "What the house gets, in its own words"},
    {"page": "mockup", "title": "The tool", "kicker": "The pilot as it runs today, captured, not drawn"},
]

T = "artifacts:T:{}:0"
D = "artifacts:D{}:0"
E = "artifacts:E{}:0"
MAIL13 = "conversations:email:f58ed9af8fd59c78043cda32:{}"
LUXE = "mail_attachments:att:c0f8c6cfd46b1a3e5cdaaffb:{}"

CLAIMS = [
    # ------------------------------------------------------------------ DATA
    {"claim_id": "data.lede", "page": "data", "slot": "lede", "order": 1, "kind": "statement",
     "text": "The house holds no list of final buyers. Every sale in the United Kingdom runs through a distributor, "
             "a club or a hotel that owns the relationship, so the pilot's data starts at the account, never at the person.",
     "evidence": [D.format(2)],
     "support": ["Billecart Salmon ne détient aujourd'hui aucune liste d'acheteurs finaux. Chaque vente au Royaume-Uni passe "
                 "par un distributeur, un club ou un hôtel qui possède la relation."]},
    {"claim_id": "data.stat.accounts", "page": "data", "slot": "stat", "order": 10, "kind": "number",
     "text": "{accounts_total}", "label": "UK accounts on the map, each a club, merchant, hotel, store, auction house or partner",
     "evidence": ["metrics"], "tag": "[measured]"},
    {"claim_id": "data.stat.verified", "page": "data", "slot": "stat", "order": 11, "kind": "number",
     "text": "{accounts_verified}", "label": "accounts confirmed from a source outside the house",
     "evidence": ["metrics"], "tag": "[measured]"},
    {"claim_id": "data.stat.sources", "page": "data", "slot": "stat", "order": 12, "kind": "number",
     "text": "{sources_reached_n}", "label": "public sources read on the data date, out of {sources_in_registry} listed",
     "evidence": ["metrics"], "tag": "[measured]"},
    {"claim_id": "data.stat.units", "page": "data", "slot": "stat", "order": 13, "kind": "number",
     "text": "{evidence_units}", "label": "cited passages behind the requirements, from the deck, the mail and the call",
     "evidence": ["metrics"], "tag": "[measured]"},
    {"claim_id": "data.deck", "page": "data", "slot": "body", "order": 20, "kind": "number", "tag": "[measured]",
     "text": "{deck_accounts} accounts came from the house's own list. {deck_accounts_verified_externally} of them are now "
             "confirmed independently from a public source; {deck_to_confirm} stay marked to confirm until the partner "
             "itself confirms.",
     "evidence": ["metrics"]},
    {"claim_id": "data.status", "page": "data", "slot": "body", "order": 21, "kind": "statement", "tag": "[deck]",
     "text": "Each account shows how and when its relationship was confirmed, and filters by type in one click: "
             "private club, distributor, hotel, auction house.",
     "evidence": [D.format(6)],
     "support": ["Chaque compte indique comment et quand la relation a été confirmée.",
                 "Clubs privés, distributeurs, hôtellerie et maisons de vente, filtrés en un clic."]},
    {"claim_id": "data.benchmarks", "page": "data", "slot": "body", "order": 22, "kind": "statement", "tag": "[mail]",
     "text": "The same sources are read for Bollinger, Pol Roger and Petrossian, the comparison points chosen for the pilot, "
             "so the map shows the house next to its benchmarks at every account.",
     "evidence": [E.format(6)],
     "support": ["comparison points with matching brands such as Bollinger, Pol Roger or Petrossian"]},
    {"claim_id": "data.sources", "page": "data", "slot": "body", "order": 23, "kind": "number", "tag": "[measured]",
     "text": "{sources_enabled} of {sources_in_registry} listed sources are read every morning; {sources_disabled_n} are "
             "switched off with the reason recorded, among them two department store sites that refuse automated reading "
             "and the social networks, which stay off until the house decides.",
     "evidence": ["metrics"]},
    {"claim_id": "data.notheld", "page": "data", "slot": "body", "order": 24, "kind": "statement", "tag": "[deck]",
     "text": "What is deliberately not held: individual identity, purchase history and inferred wealth are never "
             "available as filters, and what an operator sees is exactly what a compliance review would see.",
     "evidence": [D.format(8), D.format(10)],
     "support": ["L'identité individuelle, l'historique d'achat et le patrimoine déduit ne sont jamais disponibles comme filtres.",
                 "Ce que le tableau de bord montre à un opérateur est exactement ce qu'une revue de conformité verrait."]},
    {"claim_id": "data.uk", "page": "data", "slot": "aside", "order": 30, "kind": "statement", "tag": "[public]",
     "text": "Why the United Kingdom: it is Champagne's second largest export market in both volume and value, "
             "{public_uk_bottles_2025_m} million bottles in 2025 and {public_uk_share_pct} percent of exports, "
             "and the house already has a presence there.",
     "evidence": ["public:comite_champagne_uk_2025", E.format(3)],
     "support": ["The British market is Champagne's second-largest for exports in terms of both volume and value",
                 "grew by +1.9% in 2025 compared to 2024",
                 "second market of champagne in volume, where Billecart-Salmon already has a presence"]},
    {"claim_id": "data.foot", "page": "data", "slot": "foot", "order": 40, "kind": "number",
     "text": "Figures measured on {as_of_text} from the running pilot.", "evidence": ["metrics"]},

    # ----------------------------------------------------------- INFORMATION
    {"claim_id": "info.lede", "page": "information", "slot": "lede", "order": 1, "kind": "number",
     "text": "Where a public source can be read, the three champagne houses appear together: {merchants_all_three} of the "
             "{accounts_verified} confirmed accounts list Billecart-Salmon, Bollinger and Pol Roger side by side. "
             "Petrossian appears at {petrossian_accounts} of them.",
     "evidence": ["metrics"]},
    {"claim_id": "info.stat.three", "page": "information", "slot": "stat", "order": 10, "kind": "number",
     "text": "{merchants_all_three}", "label": "confirmed accounts listing all three champagne houses", "evidence": ["metrics"]},
    {"claim_id": "info.stat.houseonly", "page": "information", "slot": "stat", "order": 11, "kind": "number",
     "text": "{accounts_house_only}", "label": "account listing the house and neither benchmark: the signed partner", "evidence": ["metrics"]},
    {"claim_id": "info.stat.toconfirm", "page": "information", "slot": "stat", "order": 12, "kind": "number",
     "text": "{deck_to_confirm}", "label": "of the house's named accounts that no public source can see inside", "evidence": ["metrics"]},
    {"claim_id": "info.pattern", "page": "information", "slot": "body", "order": 20, "kind": "number", "tag": "[measured]",
     "text": "A merchant catalogue does not tell the houses apart: every confirmed merchant lists all three. The accounts "
             "the pilot most wants, the private club, the hotels and the department stores, cannot be read from outside, "
             "which is why {deck_to_confirm} of the house's {deck_accounts} named accounts stay to confirm.",
     "evidence": ["metrics"]},
    {"claim_id": "info.inbox", "page": "information", "slot": "body", "order": 21, "kind": "statement", "tag": "[deck]",
     "text": "Today none of the nine mapped accounts feeds a shared view. Each relationship lives in a separate inbox, "
             "and nobody at the house can see the pattern across them.",
     "evidence": [D.format(2)],
     "support": ["Aucun des neuf comptes (lieux) déjà cartographiés n'alimente aujourd'hui une vue partagée. Chaque relation "
                 "vit dans une boîte mail séparée, et personne à la maison ne peut voir le motif d'ensemble."]},
    {"claim_id": "info.partner", "page": "information", "slot": "body", "order": 22, "kind": "statement", "tag": "[deck]",
     "text": "The information the pilot is after lives with the partners: the club or the merchant invites from its own "
             "guest list, through its own channel, and a partner's confirmation is worth more than any public listing.",
     "evidence": [D.format(8)],
     "support": ["Le club ou le commerçant invite depuis sa propre liste d'invités, via son propre canal."]},
    {"claim_id": "info.discreet", "page": "information", "slot": "quote", "order": 30, "kind": "quote",
     "text": "there are people who are actually consuming a lot and they are quite discreet about that",
     "attribution": "François Hoehlinger, Bartholdi Labs, debriefing the meeting with the house, 3 September 2026",
     "evidence": [T.format(32)]},
    {"claim_id": "info.discreet2", "page": "information", "slot": "body_right", "order": 31, "kind": "statement", "tag": "[mail]",
     "text": "The house's own words to Bartholdi Labs on 31 August: the difficulty of knowing precisely who its buyers are "
             "across countries, and in particular the most discreet among them.",
     "evidence": [MAIL13.format(0), MAIL13.format(1)],
     "support": ["la difficulté à savoir précisément qui sont vos acheteurs à travers les pays, en particulier les plus discrets d'entre eux",
                 "Le 31 août 2026 à 14:26, François Hoehlinger"]},
    {"claim_id": "info.concept", "page": "information", "slot": "body_right", "order": 32, "kind": "statement", "tag": "[deck]",
     "label": "concept",
     "text": "A market map built from social networks and public signals was explored and set aside as a concept: every "
             "point stayed an estimate that could not be defended in front of the house, and the account first build "
             "answered the same brief without inferring a single person.",
     "evidence": [LUXE.format(12), LUXE.format(14)],
     "support": ["the estimate could not be defended in front of Billecart",
                 "answers the same brief without inferring a single person"]},
    {"claim_id": "info.foot", "page": "information", "slot": "foot", "order": 40, "kind": "number",
     "text": "Presence read on {as_of_text} from {sources_reached_n} public sources; a confirmed partner overrides any public reading.",
     "evidence": ["metrics"]},

    # --------------------------------------------------------- BUSINESS CASE
    {"claim_id": "bc.lede", "page": "business_case", "slot": "lede", "order": 1, "kind": "statement",
     "text": "The pilot is installed once and then subscribed to: the house registers to the product and it evolves every "
             "month, with events hosted at partner venues, so there is no property, no lease and no fixed cost on the house's side.",
     "evidence": [T.format(108), D.format(7)],
     "support": ["we install you the product, it doesn't cost you so much",
                 "you register to our product and every month we make it evolve for you",
                 "Ni bien immobilier, ni bail, ni coût fixe."]},
    {"claim_id": "bc.cost", "page": "business_case", "slot": "cost_basis", "order": 10, "kind": "number", "heading": "Cost basis",
     "tag": "[measured, public]",
     "text": "The whole running pilot measures {footprint_mb} MB of memory, which fits one small virtual machine at a French "
             "provider for {public_ovh_vps2_eur} EUR per month before tax, {hosting_year_eur} EUR per year. The people who "
             "run it are the open line: it is priced in the proposal, not here.",
     "evidence": ["metrics", "public:ovh_vps_2026-09-15"]},
    {"claim_id": "bc.model", "page": "business_case", "slot": "model", "order": 20, "kind": "statement", "heading": "Working model",
     "tag": "[call, not a quote]",
     "text": "As floated inside Bartholdi Labs in September, before any proposal: an implementation for {model_setup_eur} EUR, then {model_venue_month_eur} "
             "EUR per venue per month, multiplied by the venues that join. A country every six months after the United "
             "Kingdom, following the house's own roadmap.",
     "evidence": [T.format(100), T.format(102)],
     "support": ["an implementation for a thousand euros and then a 200 euro a month follow up",
                 "every six months we do a new country. We follow first your roadmap"]},
    {"claim_id": "bc.comparable", "page": "business_case", "slot": "comparable", "order": 30, "kind": "statement",
     "heading": "Comparable", "tag": "[call, deck]",
     "text": "The alternative named in Bartholdi Labs' debrief is a retail data specialist such as Nielsen or Kantar mapping the market by "
             "hand, a handmade way of doing things. The alternative the house runs today is nine relationships in nine "
             "separate inboxes, with no shared view.",
     "evidence": [T.format(82), T.format(84), D.format(2)],
     "support": ["Nilsen or Kantar, those are the data specialists for retail",
                 "that's still a handmade way of doing things",
                 "Aucun des neuf comptes (lieux) déjà cartographiés n'alimente aujourd'hui une vue partagée. Chaque relation vit dans une boîte mail séparée"]},
    {"claim_id": "bc.sens.5", "page": "business_case", "slot": "sensitivity", "order": 40, "kind": "computed",
     "text": "{model_month_5} EUR per month, {model_year_5} EUR per year at 5 venues [call]",
     "cells_template": ["5", "{model_month_5} EUR", "{model_year_5} EUR"], "evidence": ["metrics"]},
    {"claim_id": "bc.sens.10", "page": "business_case", "slot": "sensitivity", "order": 41, "kind": "computed",
     "text": "{model_month_10} EUR per month, {model_year_10} EUR per year at 10 venues [call]",
     "cells_template": ["10", "{model_month_10} EUR", "{model_year_10} EUR"], "evidence": ["metrics"]},
    {"claim_id": "bc.sens.25", "page": "business_case", "slot": "sensitivity", "order": 42, "kind": "computed",
     "text": "{model_month_25} EUR per month, {model_year_25} EUR per year at 25 venues [call]",
     "cells_template": ["25", "{model_month_25} EUR", "{model_year_25} EUR"], "evidence": ["metrics"]},
    {"claim_id": "bc.sens.50", "page": "business_case", "slot": "sensitivity", "order": 43, "kind": "computed",
     "text": "{model_month_50} EUR per month, {model_year_50} EUR per year at 50 venues [call]",
     "cells_template": ["50", "{model_month_50} EUR", "{model_year_50} EUR"], "evidence": ["metrics"]},
    {"claim_id": "bc.sens.note", "page": "business_case", "slot": "risk", "order": 50, "kind": "statement", "heading": "What breaks the number",
     "tag": "[call]",
     "text": "The number of venues that join is the least certain input, and the subscription scales with it while hosting "
             "does not. No revenue uplift is promised: the case rests on knowing the accounts and the cost of running the "
             "community, not on a percentage, because a percentage would be speculative.",
     "evidence": [T.format(103), T.format(58)],
     "support": ["I don't think we can really get to, we can increase your revenue by X percentage",
                 "it's super speculative"]},
    {"claim_id": "bc.timeline", "page": "business_case", "slot": "timeline", "order": 60, "kind": "statement", "heading": "Timeline",
     "tag": "[deck]",
     "text": "Day 0: the house confirms the founding cohort and the geography. Day 15: the first partners confirm dates and "
             "send their own invitations. Day 90: first reading of registrations, attendance and the referral effect "
             "against the base of nine accounts.",
     "evidence": [D.format(11)],
     "support": ["JOUR 0 Décision Confirmer la cible de cohorte fondatrice et la géographie.",
                 "JOUR 15 Premières invitations",
                 "les partenaires envoient leurs propres invitations",
                 "JOUR 90 Première lecture Volume d'inscriptions, présence et effet de parrainage évalués au regard de la base des neuf comptes."]},
    {"claim_id": "bc.afford", "page": "business_case", "slot": "risk", "order": 51, "kind": "statement", "tag": "[call]",
     "text": "Bartholdi Labs' own reading is that the house will not pay much for a tool, and that the value sits in the "
             "community and the accounts, so the pilot is sized to that: small, hosted, monthly.",
     "evidence": [T.format(95), T.format(119)],
     "support": ["I'm not sure that this house can pay so much",
                 "I think they are just focused on this community"]},
    {"claim_id": "bc.foot", "page": "business_case", "slot": "foot", "order": 70, "kind": "number",
     "text": "Footprint measured on {footprint_measured_text}; hosting price read on 15 September 2026. Commercial terms follow in the proposal.",
     "evidence": ["metrics"], "tag": "[measured, public]"},

    # ------------------------------------------------------------------ VALUE
    {"claim_id": "value.quote", "page": "value", "slot": "quote_top", "order": 1, "kind": "quote",
     "text": "if I go to Hong Kong or Tokyo, I would like to have a dinner with my 10 best client. And I don't really know how to do that.",
     "attribution": "The house's own goal, as relayed by François Hoehlinger on 3 September 2026",
     "evidence": [T.format(20)]},
    {"claim_id": "value.lede", "page": "value", "slot": "lede", "order": 2, "kind": "statement",
     "text": "Ten best clients, then the next 100 and the next thousand: the community gives the house a direct line to "
             "them, without ever assembling a client file of its own.",
     "evidence": [T.format(23), D.format(3)],
     "support": ["10 best clients, yes, but who are your next 100, you know, and who are your next thousand",
                 "Billecart n'assemble jamais seule une liste d'acheteurs."]},
    {"claim_id": "value.stat.members", "page": "value", "slot": "stat", "order": 10, "kind": "statement",
     "text": "150 to 300", "label": "founding members, seeded from the nine mapped accounts and grown only by referral",
     "evidence": [D.format(3)],
     "support": ["150 à 300 membres fondateurs Amorcé à partir des neuf comptes UK cartographiés, croissance uniquement par parrainage."]},
    {"claim_id": "value.stat.events", "page": "value", "slot": "stat", "order": 11, "kind": "statement",
     "text": "3", "label": "first events to confirm, each at an existing partner venue",
     "evidence": [D.format(11), D.format(7)],
     "support": ["Confirmer la cohorte fondatrice et les trois premiers événements",
                 "Chaque événement se tient dans un lieu déjà existant."]},
    {"claim_id": "value.stat.days", "page": "value", "slot": "stat", "order": 12, "kind": "statement",
     "text": "90", "label": "days to the first reading: registrations, attendance, referral effect",
     "evidence": [D.format(11)],
     "support": ["JOUR 90 Première lecture Volume d'inscriptions, présence et effet de parrainage"]},
    {"claim_id": "value.totem", "page": "value", "slot": "body", "order": 20, "kind": "statement", "tag": "[mail]",
     "text": "The model Bartholdi Labs brings is its watchmaker partner's network of totem venues, designed to know and "
             "engage collectors directly rather than depend on the classic distribution circuit.",
     "evidence": [MAIL13.format(1)],
     "support": ["leur réseau de lieux totems qui sont précisément pensés pour connaître et engager directement leurs "
                 "collectionneurs plutôt que de dépendre du circuit de distribution classique"]},
    {"claim_id": "value.optin", "page": "value", "slot": "body", "order": 21, "kind": "statement", "tag": "[deck]",
     "text": "The partner invites, the person opts in: a name reaches the house only once the person has registered of "
             "their own accord, so the relationship is the house's and the consent is the person's.",
     "evidence": [D.format(3), D.format(8)],
     "support": ["Le partenaire invite, la personne s'inscrit",
                 "Un nom n'atteint Billecart qu'une fois la personne inscrite de son propre chef."]},
    {"claim_id": "value.switch", "page": "value", "slot": "body", "order": 22, "kind": "statement", "tag": "[call]",
     "text": "The second step is reaching the people who look like the house's clients but drink another brand, which is "
             "where the benchmarks on the map earn their place.",
     "evidence": [T.format(24)],
     "support": ["how do I contact people that look like this, but they don't consume me and they take another fancy brand"]},
    {"claim_id": "value.replicate", "page": "value", "slot": "body_right", "order": 30, "kind": "statement", "tag": "[call]",
     "text": "The United Kingdom is the presentation market; Germany is the market the house watches most, and the same "
             "build carries to a new country every six months.",
     "evidence": [T.format(69), T.format(102)],
     "support": ["They have a huge focus on Germany", "every six months we do a new country"]},
    {"claim_id": "value.reading", "page": "value", "slot": "body_right", "order": 31, "kind": "statement", "tag": "[deck]",
     "text": "The house measures the community, not the tool: by day 90 it reads registrations, attendance and the "
             "referral effect against the base of nine accounts, and decides the next geography on that reading.",
     "evidence": [D.format(11)],
     "support": ["JOUR 90 Première lecture",
                 "Volume d'inscriptions, présence et effet de parrainage évalués au regard de la base des neuf comptes."]},
    {"claim_id": "value.guard.file", "page": "value", "slot": "guard", "order": 40, "kind": "statement", "label": "No buyer file",
     "text": "The house neither builds, buys nor receives a list of private individuals.",
     "evidence": [D.format(10)],
     "support": ["Billecart ne construit, n'achète ni ne reçoit de liste de particuliers pour lancer ce pilote."]},
    {"claim_id": "value.guard.venue", "page": "value", "slot": "guard", "order": 41, "kind": "statement", "label": "No dedicated venue",
     "text": "Partner venues are borrowed; nothing is leased or built.",
     "evidence": [D.format(10)],
     "support": ["le pilote emprunte des lieux partenaires plutôt que de louer ou construire sa propre adresse"]},
    {"claim_id": "value.guard.profiling", "page": "value", "slot": "guard", "order": 42, "kind": "statement", "label": "No silent profiling",
     "text": "No scoring of individuals behind the scenes.",
     "evidence": [D.format(10)],
     "support": ["Il n'y a aucun scoring d'individus en coulisses."]},
    {"claim_id": "value.guard.scale", "page": "value", "slot": "guard", "order": 43, "kind": "statement", "label": "No borrowed scale",
     "text": "Every partner on the roster is independently owned.",
     "evidence": [D.format(10)],
     "support": ["Chaque partenaire du répertoire est détenu de façon indépendante."]},
    {"claim_id": "value.foot", "page": "value", "slot": "foot", "order": 50, "kind": "statement",
     "text": "Next decision for the house: confirm the founding cohort and the geography.",
     "evidence": [D.format(11)],
     "support": ["Confirmer la cible de cohorte fondatrice et la géographie."]},

    # ------------------------------------------------------------------ THE TOOL
    {"claim_id": "tool.lede", "page": "mockup", "slot": "lede", "order": 1, "kind": "number",
     "text": "The account cockpit as captured on {capture_text} from the running pilot, in the reviewer's view: "
             "{accounts_total} accounts on the map, {accounts_verified} confirmed from outside the house, the benchmarks "
             "toggled per brand, and the club panel reading zero until the first partner is confirmed.",
     "evidence": ["metrics"]},
    {"claim_id": "tool.hero", "page": "mockup", "slot": "shot_hero", "order": 10, "kind": "number",
     "text": "The cockpit: map, filters and account cards, {cards_on_screen} cards on screen. [measured]",
     "image": "cockpit_UK.png", "evidence": ["metrics"], "tag": "[measured]"},
    {"claim_id": "tool.cards", "page": "mockup", "slot": "shot_side", "order": 20, "kind": "statement",
     "text": "The account cards: type, city and verification status, with the facts behind each status one click away.",
     "image": "cards_UK.png", "evidence": [D.format(6)], "tag": "[deck]",
     "support": ["Chaque compte indique comment et quand la relation a été confirmée."]},
    {"claim_id": "tool.cap.account", "page": "mockup", "slot": "caption", "order": 30, "kind": "statement", "tag": "[deck]",
     "heading": "Account, not individual",
     "text": "Every card is a club, a distributor or a hotel; no private person is named or tracked.",
     "evidence": [D.format(6)],
     "support": ["Chaque carte est un club, un distributeur ou un hôtel. Aucun particulier n'est nommé ni suivi."]},
    {"claim_id": "tool.cap.status", "page": "mockup", "slot": "caption", "order": 31, "kind": "statement", "tag": "[deck]",
     "heading": "Verification on every card",
     "text": "Each account shows how and when the relationship was confirmed, and the facts behind its status are one click away.",
     "evidence": [D.format(6)],
     "support": ["Chaque compte indique comment et quand la relation a été confirmée."]},
    {"claim_id": "tool.cap.filters", "page": "mockup", "slot": "caption", "order": 32, "kind": "statement", "tag": "[deck, mail]",
     "heading": "Filters and benchmarks",
     "text": "Private clubs, distributors, hospitality and auction houses filter in one click; Bollinger, Pol Roger and "
             "Petrossian overlay the same map as comparison points.",
     "evidence": [D.format(6), E.format(6)],
     "support": ["Clubs privés, distributeurs, hôtellerie et maisons de vente, filtrés en un clic.",
                 "comparison points with matching brands such as Bollinger, Pol Roger or Petrossian"]},
    {"claim_id": "tool.cap.partner", "page": "mockup", "slot": "caption", "order": 33, "kind": "statement", "tag": "[deck]",
     "heading": "Partners before events",
     "text": "A partner hosts only once its independence, family or member owned, is confirmed with a written basis; "
             "the roster shows each one as confirmed, to confirm or excluded.",
     "evidence": [D.format(7)],
     "support": ["Chaque partenaire est confirmé comme familial ou détenu par ses membres avant de rejoindre le répertoire."]},
    {"claim_id": "tool.foot", "page": "mockup", "slot": "foot", "order": 50, "kind": "statement",
     "text": "The pilot lives behind a login, built and hosted by Bartholdi Labs, never exposed to search engines or social networks.",
     "evidence": [D.format(3)],
     "support": ["Le pilote vit derrière une connexion, construit et hébergé par Bartholdi Labs, jamais exposé aux moteurs de recherche ou aux réseaux sociaux."]},
]
