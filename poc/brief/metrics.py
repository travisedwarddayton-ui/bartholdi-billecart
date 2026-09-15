"""Measured figures for the Data and Information pages (design 5.2).

A pure function of the tenant tables, the registry, the footprint file and the public
sources record. Nothing here is typed by hand; the claims reference these keys and the
grounding gate refuses a number that is not one of them.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib

import lancedb

POC = pathlib.Path(__file__).resolve().parent.parent
LAKEHOUSE = pathlib.Path(os.environ.get("BILLECART_LAKEHOUSE", "/mnt/projects/Deathstar-Lakehouse/lance/Billecart"))
HOUSE = "Billecart-Salmon"
BENCH_CHAMPAGNE = ("Bollinger", "Pol Roger")
CAVIAR = "Petrossian"


def _rows(db, name, cols=None):
    t = db.open_table(name)
    q = t.search().limit(1_000_000)
    if cols:
        q = q.select(cols)
    return q.to_list()


def _count(db, name) -> int:
    return db.open_table(name).count_rows()


def compute(market: str = "UK", lakehouse: pathlib.Path = LAKEHOUSE, poc: pathlib.Path = POC) -> dict:
    db = lancedb.connect(lakehouse)
    facts = _rows(db, "source_facts", ["fact_id", "run_id", "source_id", "source_kind", "brand", "matched",
                                       "http_status", "market", "fetched_at"])
    facts = [f for f in facts if f["market"] == market]
    external = [f for f in facts if f["source_kind"] != "client_input"]
    runs = sorted({f["run_id"] for f in facts})
    good = [r for r in runs if any(f["run_id"] == r and f["http_status"] == 200 for f in external)]
    as_of_run = good[-1] if good else ""
    run_ext = [f for f in external if f["run_id"] == as_of_run]
    reached = sorted({f["source_id"] for f in run_ext if f["http_status"] == 200})
    touched = sorted({f["source_id"] for f in run_ext})
    unreachable = [s for s in touched if s not in reached]

    registry = json.loads((poc / "registry" / f"{market}.json").read_text("utf-8"))
    raw = registry.get("sources", registry) if isinstance(registry, dict) else registry
    specs = raw if isinstance(raw, dict) else {s["source_id"]: s for s in raw}
    specs = {k: v for k, v in specs.items() if isinstance(v, dict) and "enabled" in v}
    enabled = sorted(k for k, v in specs.items() if v.get("enabled"))
    disabled = {k: (v.get("disabled_reason") or v.get("reason") or v.get("note") or "").strip()
                for k, v in specs.items() if not v.get("enabled")}

    accounts = [a for a in _rows(db, "accounts_projection") if a["market"] == market]
    by_ver = {v: sum(1 for a in accounts if a["verification"] == v) for v in ("verified", "to_confirm", "unverified")}
    deck = [a for a in accounts if (a.get("client_status") or "").strip()]
    presence = [p for p in _rows(db, "brand_presence") if p["market"] == market and not p.get("stale")]
    present = {}
    for p in presence:
        if p["present"]:
            present.setdefault(p["account_id"], set()).add(p["brand"])
    brands = sorted({p["brand"] for p in presence})
    accounts_present = {b: sum(1 for s in present.values() if b in s) for b in brands}
    all_three = sum(1 for s in present.values() if HOUSE in s and all(b in s for b in BENCH_CHAMPAGNE))
    house_only = sum(1 for s in present.values() if HOUSE in s and not any(b in s for b in BENCH_CHAMPAGNE))

    footprint = {}
    fp = poc / "data" / "footprint.json"
    if fp.exists():
        footprint = json.loads(fp.read_text("utf-8"))
    public = json.loads((poc / "brief" / "external_sources.json").read_text("utf-8"))["sources"]

    def long_date(iso: str) -> str:
        import datetime as _dt
        try:
            d = _dt.date.fromisoformat(iso[:10])
        except ValueError:
            return iso
        return f"{d.day} {d.strftime('%B %Y')}"

    as_of_date = f"{as_of_run[0:4]}-{as_of_run[4:6]}-{as_of_run[6:8]}" if as_of_run else ""
    m = {
        "market": market,
        "as_of_run": as_of_run,
        "as_of_date": as_of_date,
        "as_of_text": long_date(as_of_date),
        "footprint_measured_text": long_date(footprint.get("measured_at", "")),
        "sources_in_registry": len(specs),
        "sources_enabled": len(enabled),
        "sources_disabled_n": len(disabled),
        "sources_disabled": disabled,
        "sources_reached": reached,
        "sources_reached_n": len(reached),
        "sources_unreachable": unreachable,
        "facts_external": len(run_ext),
        "facts_external_matched": sum(1 for f in run_ext if f["matched"]),
        "accounts_total": len(accounts),
        "accounts_verified": by_ver["verified"],
        "accounts_to_confirm": by_ver["to_confirm"],
        "accounts_unverified": by_ver["unverified"],
        "deck_accounts": len(deck),
        "deck_accounts_verified_externally": sum(1 for a in deck if a["verification"] == "verified"),
        "deck_to_confirm": sum(1 for a in deck if a["verification"] == "to_confirm"),
        "accounts_house_present": accounts_present.get(HOUSE, 0),
        "accounts_present": accounts_present,
        "merchants_all_three": all_three,
        "accounts_house_only": house_only,
        "petrossian_accounts": accounts_present.get(CAVIAR, 0),
        "geocoded": sum(1 for a in accounts if a.get("lat") is not None),
        "evidence_units": _count(db, "artifacts"),
        "requirements": _count(db, "requirements"),
        "qaw_scenarios": _count(db, "qaw_scenarios"),
        "footprint_mb": footprint.get("total_mb"),
        "footprint_measured_at": footprint.get("measured_at", ""),
        "public_ovh_vps2_eur": public["ovh_vps_2026-09-15"]["value_eur_ht_month"],
        "public_uk_bottles_2025_m": public["comite_champagne_uk_2025"]["figures"]["uk_bottles_2025_millions"],
        "public_uk_share_pct": public["comite_champagne_uk_2025"]["figures"]["uk_share_of_exports_pct"],
        # the working commercial model as floated on the call (T:100), inputs for the sensitivity table
        "model_setup_eur": 1000,
        "model_venue_month_eur": 200,
    }
    for n in (5, 10, 25, 50):
        m[f"model_month_{n}"] = n * m["model_venue_month_eur"]
        m[f"model_year_{n}"] = 12 * n * m["model_venue_month_eur"]
    m["hosting_year_eur"] = round(12 * m["public_ovh_vps2_eur"], 2)
    m["metrics_sha"] = hashlib.sha256(json.dumps({k: v for k, v in m.items() if k != "metrics_sha"}, sort_keys=True,
                                                 default=str).encode()).hexdigest()
    return m
