"""Seed the club store from deck slides 7, 10 and 11, through the operator API.

Everything here is what the deck SHOWS, entered as the deck's claim: partners load as
`pending` (the deck's "Vérifié" badge has no evidence trail, OQ6) except the two the
deck explicitly excludes, which load as `excluded` with the deck's reason. Events are
attempted as `in_preparation` and, on 2026-09-04, every one was REFUSED by the store
with "partner is not confirmed independent (FR15)", because no deck partner has a
confirmed independence basis yet. That refusal is the intended behaviour: the deck's
"Confirmé" events cannot exist in the tool until an operator confirms the host with a
basis. Run again after confirming partners and the events land.

    BILLECART_OPERATOR_PW=... python -m poc.store.seed_deck_UK [--base http://127.0.0.1:8162]
"""
import argparse, os, sys
import httpx

PARTNERS = [  # deck slide 7 partner directory, slide 10 exclusions
    ("sautter-mount-street", "Sautter of Mount Street", "cigars", "London", "pending", "deck slide 7: 'Cigares, St James's, Vérifié'; no trail"),
    ("james-j-fox", "James J. Fox", "cigars", "London", "pending", "deck slide 7: 'Cigares, depuis 1787, Vérifié'; no trail"),
    ("swinley-forest", "Swinley Forest Golf Club", "golf", "Ascot", "pending", "deck slide 7: 'Golf, Ascot, Vérifié'; no trail"),
    ("queenwood", "Queenwood", "golf", "Surrey", "pending", "deck slide 7: 'Golf, Surrey, Vérifié'; no trail"),
    ("royal-thames-yacht-club", "Royal Thames Yacht Club", "sailing", "London", "pending", "deck slide 7: 'Voile, Knightsbridge, Vérifié'; no trail"),
    ("royal-yacht-squadron", "Royal Yacht Squadron", "sailing", "Cowes", "pending", "deck slide 7: 'Voile, Cowes, Vérifié'; no trail"),
    ("maison-billecart-salmon", "Maison Billecart-Salmon", "house", "Mareuil-sur-Aÿ", "pending", "deck slide 7: the cellar visit is the one event on the house's own ground"),
    ("wentworth-club", "The Wentworth Club", "golf", "Virginia Water", "excluded", "deck slide 10: examined and set aside as conglomerate owned"),
    ("mdl-marinas", "MDL Marinas", "sailing", "", "excluded", "deck slide 10: examined and set aside as conglomerate owned"),
]
EVENTS = [  # deck slide 7 mockup and slide 11
    ("ev-2026-10-14-sautter", "sautter-mount-street", "Billecart Lovers x Sautter of Mount Street", "2026-10-14", 24),
    ("ev-2026-11-02-swinley", "swinley-forest", "Billecart Lovers à Swinley Forest", "2026-11-02", 16),
    ("ev-2026-11-19-rtyc", "royal-thames-yacht-club", "Billecart Lovers au Royal Thames Yacht Club", "2026-11-19", 30),
    ("ev-2027-q1-mareuil", "maison-billecart-salmon", "Visite des membres fondateurs à Mareuil-sur-Aÿ", "2027-03-01", 12),
]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--base", default="https://deathstar.tail944d3b.ts.net:8447", help="HTTPS: the session cookie is Secure and is dropped over plain http"); a = ap.parse_args()
    c = httpx.Client(base_url=a.base, timeout=20)
    r = c.post("/login", json={"role": "operator", "password": os.environ["BILLECART_OPERATOR_PW"]}); r.raise_for_status()
    for pid, name, cat, city, status, basis in PARTNERS:
        r = c.put(f"/api/partners/{pid}", json={"name": name, "category": cat, "city": city, "independence_status": status, "independence_basis": basis})
        print("partner", pid, r.status_code, r.text[:80] if r.status_code != 200 else "")
    for eid, pid, title, date, cap in EVENTS:
        r = c.put(f"/api/events/{eid}", json={"partner_id": pid, "title": title, "event_date": date, "capacity": cap, "status": "in_preparation"})
        print("event", eid, r.status_code, ("refused by the store: " + r.json().get("detail", "")[:100]) if r.status_code == 409 else (r.text[:120] if r.status_code != 200 else "landed"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
