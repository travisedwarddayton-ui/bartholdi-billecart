# Source probe, UK market, 2026-09-04

What each candidate source answered to a plain GET with a named User-Agent
(`BartholdiLabs-PilotResearch/0.1`), one request per source, on 2026-09-04
between 14:10 and 14:20 CEST. This is why `poc/registry/UK.json` enables what it
enables. Nothing was retried past one attempt and nothing bot protected was
worked around.

| host | probe | result | registry |
| --- | --- | --- | --- |
| hedonism.co.uk | `/search/suggest.json?q=Billecart-Salmon` | 200, Shopify JSON, 10 matching products; `/collections/billecart-salmon/products.json` lists 45 | enabled, `shopify_suggest` |
| honestgrapes.co.uk | same | 200, Shopify JSON, 10 matching | enabled |
| tanners-wines.co.uk | same | 200, Shopify JSON, 10 matching | enabled |
| philglas-swiggot.com | same | 200, Shopify JSON, 0 products for every brand | enabled; renders as a true negative |
| thefinestbubble.com | `/search?q=Billecart-Salmon` | 200, HTML, 55 product links carrying the brand slug | enabled, `html_brand_links` |
| bbr.com | `/search?q=...` | 200 but results are rendered by JavaScript; the page carries a default product list | disabled, needs a rendered connector |
| thewinesociety.com | `/search?q=`, `/search?query=`, `/product-search?q=` | 404 on all three | disabled, needs a rendered connector |
| harveynichols.com | `/search/?q=` | connection failed | disabled |
| selfridges.com | `/GB/en/search/...` | 403 | disabled, bot protected, not scraped |
| harrods.com | `/en-gb/search?searchTerm=` | 403 | disabled, bot protected |
| 67pallmall.com | `/`, `/cellar-guide/wine-list/` | 200 home, 404 list; the list is members only | disabled, verification must come from the club |
| corneyandbarrow.com, leaandsandeman.co.uk, majestic.co.uk, laywheeler.com, thewhiskyexchange.com | search | 403 | not in registry |
| justerinis.com, waitrosecellar.com, champagnedirect.co.uk, jeroboams.co.uk, bottleapostle.com, vagabondwines.co.uk, averys.com, frw.co.uk | search or suggest | 404 | not in registry |
| fortnumandmason.com | `/search?q=` | 200, no brand text (JavaScript search) | not in registry |
| billecart.fr | `/`, `/en/` | connection failed | not in registry; the house's own partner list should come from the house |
| petrossian.fr | `/` | 200, brand site, no UK stockist list found on the home page | not in registry |

Consequence for the cockpit on 2026-09-04: four merchants verified from
external facts, one merchant a true negative, the nine deck accounts "to confirm"
because no enabled source can see inside them. That is the honest state, and it
is the point of the verification model (QAW-004): a "verified" badge on the deck
that nobody can trace becomes "to confirm" on the tool until someone can.

Next connectors, in order of value: a rendered-DOM connector (Playwright) for
bbr.com and thewinesociety.com, both deck accounts; the house's own list of UK
partners and stockists as a second client input file; Bonhams' past lot search
for the auction house.
