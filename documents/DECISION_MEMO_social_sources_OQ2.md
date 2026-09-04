# Decision memo, OQ2: reconnaissance of known consumers on social networks

Status: OPEN. For Travis and François, then the client. Nothing in the tool reads a social
network today; the source class exists in the registry, disabled, and the ingest graph
refuses to enable it unless `documents/DECISION_social_sources.md` exists (FR27, QAW-016).
This memo is the input to that decision. It proposes; it does not decide.

## What the deck asks for

Slide 10, in the same breath as its guardrails: "nous lancerons une reconnaissance
complète sur le territoire des consommateurs 'connus' de la marque (via Instagram,
Linkedin, autres réseaux clés)" to "établir un poids clé des consommateurs connus (vs non
connus)". François on the call (T:30): "on Instagram, we know who are our consumer
because they post about us."

## Why it collides with the rest of the deck

* D6: "Aucun particulier n'est nommé ni suivi." D10: "Il n'y a aucun scoring
  d'individus en coulisses." D8: a name reaches the house only when the person registers.
  A list of named Instagram accounts that post about the brand is a list of named
  individuals the house did not receive from the person.
* D10 also promises that what the operator sees is what a compliance review would see.
  A reviewer would see a scraped list of people.

## The legal shape, stated plainly

Under the GDPR and the UK GDPR, a person's public post is still personal data. Collecting
it for the house's marketing needs a lawful basis (Article 6). Consent is not available
because the person was never asked. Legitimate interests (Article 6(1)(f)) needs a
balancing test, and a family owned house building a marketing file of people who did not
ask to be on it is the case the balancing test exists to catch. Article 14 then requires
telling each person, within a month, that the house holds their data and why. Article 21
gives them an absolute right to object to direct marketing. Systematic monitoring of
people at scale points at a data protection impact assessment (Article 35). For email
outreach in the UK, PECR regulation 22 requires prior consent for unsolicited marketing
to individuals. Separately, Instagram's and LinkedIn's terms forbid automated collection
of their users' data without permission, which is a contractual risk to the house and to
Bartholdi independent of data protection.

None of this is a legal opinion; it is the reason the source class is off by default.

## Options

**A. Do not build it (recommended).** Keep the deck's own rule. Delete the reconnaissance
paragraph from slide 10 before the client sees it again, so the deck does not promise
what the tool refuses. Cost: the "known versus unknown consumers" weight is not produced.

**B. Build the first party version.** The house already owns a channel to the people who
post about it: its own social accounts. Instead of scraping followers, the house posts
the invitation to the club and people self register through `/register`. The tool then
weighs "known" (registered through the house's own channel) against "unknown" (registered
through a partner venue) as two doors, both consented. This keeps the measure the deck
wanted, at account grain, with zero scraping. Cost: one more `door` value and one more
invitation channel; a day of work.

**C. Build the scraper.** Only with a written legitimate interests assessment, an Article
14 notice process, a DPIA, the client's signature on all three, and a platform terms
review. Not recommended, and not something Bartholdi Labs should host under its own name.

## What the tool does today

Registry entry `instagram`, `enabled: false`, `disabled_reason` recorded. `plan_sources`
refuses to enable any `kind: social` source without the decision file. `QAW-016` is the
test that keeps it that way.
