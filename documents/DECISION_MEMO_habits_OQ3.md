# Decision memo, OQ3: what "track their habits" means at account grain

Status: OPEN. For Travis and François. E4 asks for a tool "to map their customers and
track their habits". D8 forbids individual identity, purchase history and inferred wealth
as filters. So "habit" has to be a property of an account (a venue, a merchant, a club),
not of a person. This memo proposes definitions that the tool can already compute from
facts it holds, each with its derivation, so the choice is between measurable things.

## Candidate account level habits, all mechanical

| habit | definition | derived from | already in the store |
| --- | --- | --- | --- |
| range depth | number of distinct cuvées of the house listed by the account | Shopify titles and search page product names in `source_facts.extra.titles` / `nodes` | yes, 4 merchants today |
| price positioning | min, median and max listed price of the house's cuvées at the account, and the same for each benchmark | `source_facts.extra.prices` (Shopify sources carry prices) | yes, 3 merchants |
| assortment overlap | which benchmark brands the account lists alongside the house, and which it lists instead of the house | `brand_presence` | yes, all accounts |
| listing stability | whether the house stayed listed across runs, and when it appeared or disappeared | `source_facts` history plus `brand_presence.stale` | yes, grows daily |
| channel | online only, physical venue, both | registry `account_hint` plus address | yes |
| event cadence | events hosted per quarter, capacity, reported attendance | `event` in the operational store | yes, once events exist |
| referral yield | registrations per event and share that came through a +1, per partner | `registration.door` | yes |

Everything above is a count or a price read from a source row. None of it names a
person or infers anything about one.

## What would NOT qualify

Anything that requires a person: who bought, how often, what they earn, where they
live. D8 excludes these as filters and FR23 asserts their absence in the schema.

## Proposal

Adopt the first five for the September tool (they need no new data), add the last two as
events happen. Show each on the account card with its "how computed" text, the same way
the verification badge shows its basis. If François and the client want a different
notion of habit, the test is the same: can it be computed from a sourced row without a
person in it.
