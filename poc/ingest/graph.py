"""The ingest graph: sources to evidence to projections, as a LangGraph.

    plan_sources -> fetch (Send fan-out, one per enabled source) -> normalise
        -> resolve_accounts -> geocode -> verify -> persist -> report

Design: documents/DESIGN_poc_20260904.md section 4. Every node reads and writes
the keys its contract names and nothing else. A problem is a row in
`problems`, never an exception, so one dead source does not kill the run and
the report says exactly what did not work.

Idempotent by construction: facts key on content, accounts on a name slug,
presence on (account, brand). Two runs on the same inputs converge.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import time
from datetime import datetime, timezone
from operator import add
from typing import Annotated, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from . import connectors as C

POC = pathlib.Path(__file__).resolve().parent.parent
REPO = POC.parent
GRAPH_VERSION = "0.2.0"
LAKEHOUSE = os.environ.get("BILLECART_LAKEHOUSE", "/mnt/projects/Deathstar-Lakehouse/lance/Billecart")
DECISION_SOCIAL = REPO / "documents" / "DECISION_social_sources.md"
GEOCODE_CACHE = POC / "data" / "geocode_cache.json"

ACCOUNT_TYPES = {"club", "distributor", "hotel", "department_store", "auction", "network", "merchant", "partner"}


def merge_by_key(a: list[dict], b: list[dict]) -> list[dict]:
    out = {f["fact_id"]: f for f in (a or [])}
    for f in (b or []):
        out[f["fact_id"]] = f
    return list(out.values())


class IngestState(TypedDict, total=False):
    tenant: str
    market: str
    run_id: str
    registry: list[dict]
    facts: Annotated[list[dict], merge_by_key]
    accounts: dict[str, dict]
    presence: list[dict]
    unreachable_accounts: list[str]   # account_ids whose external facts all failed to reach their source
    unreachable_pairs: list[str]      # presence_ids (account, brand) with no reached fact this run
    problems: Annotated[list[dict], add]
    report: dict


def _ctx(state: IngestState) -> dict:
    return {"tenant": state["tenant"], "market": state["market"], "run_id": state["run_id"]}


# ------------------------------------------------------------------- nodes
def plan_sources(state: IngestState) -> dict:
    path = POC / "registry" / f"{state['market']}.json"
    if not path.exists():
        return {"registry": [], "problems": [{"node": "plan_sources", "problem": f"no registry {path.name}"}]}
    reg = json.loads(path.read_text("utf-8"))
    enabled, problems = [], []
    for s in reg["sources"]:
        if s["kind"] == "social" and s.get("enabled") and not DECISION_SOCIAL.exists():
            problems.append({"node": "plan_sources", "source_id": s["source_id"],
                             "problem": "social source enabled without documents/DECISION_social_sources.md; refused"})
            continue
        if s.get("enabled"):
            enabled.append(s)
        else:
            problems.append({"node": "plan_sources", "source_id": s["source_id"], "severity": "info",
                             "problem": f"disabled: {s.get('disabled_reason', '')}"})
    return {"registry": enabled, "problems": problems}


def fan_out(state: IngestState):
    return [Send("fetch", {**state, "_spec": spec}) for spec in state.get("registry", [])]


def fetch(state: dict) -> dict:
    spec = state["_spec"]
    facts, problems = C.run_source(spec, _ctx(state))
    return {"facts": facts, "problems": problems}


def normalise(state: IngestState) -> dict:
    facts, problems = [], []
    for f in state.get("facts", []):
        g = dict(f)
        g["account_name"] = re.sub(r"\s+", " ", g["account_name"]).strip()
        if g["account_type"] and g["account_type"] not in ACCOUNT_TYPES:
            problems.append({"node": "normalise", "fact_id": g["fact_id"],
                             "problem": f"unknown account_type {g['account_type']!r}, kept raw"})
        facts.append(g)
    return {"facts": facts, "problems": problems}


def account_id(tenant: str, market: str, name: str) -> str:
    return f"{tenant}|{market}|" + re.sub(r"[^a-z0-9]+", "-", C.fold(name)).strip("-")


def resolve_accounts(state: IngestState) -> dict:
    house = C.BRANDS["house"]
    groups: dict[str, list[dict]] = {}
    for f in state.get("facts", []):
        if not f["account_name"]:
            continue
        groups.setdefault(account_id(state["tenant"], state["market"], f["account_name"]), []).append(f)
    accounts, presence, unreachable_accounts, unreachable_pairs = {}, [], [], []
    for aid, fs in groups.items():
        external = [f for f in fs if f["source_kind"] != "client_input"]
        # A fact whose fetch did not return 200 never saw the source (connection refused,
        # timeout, 429, 403): it carries no information and must not read as "no match".
        # On 14 and 15 Sep 2026 an Ethernet outage turned every source into http 0 and
        # the projection was rewritten to zero verified. Reached facts only, from here on.
        reached = [f for f in external if f.get("http_status") == 200]
        all_unreached = bool(external) and not reached
        ext_matched = [f for f in reached if f["matched"]]
        client = [f for f in fs if f["source_kind"] == "client_input"]
        if ext_matched:
            ver, method = "verified", ("external fact" + (" + client input" if client else ""))
        elif client and reached:
            ver, method = "to_confirm", "client input; external sources searched, no match"
        elif client and all_unreached:
            ver, method = "to_confirm", "client input; external sources unreachable this run"
        elif client:
            ver, method = "to_confirm", "client input only"
        elif reached:
            ver, method = "unverified", "external sources returned no match"
        elif all_unreached:
            ver, method = "unverified", "external sources unreachable this run"
        else:
            ver, method = "unverified", ""
        if all_unreached:
            unreachable_accounts.append(aid)
        first = client[0] if client else fs[0]
        brands = sorted({f["brand"] for f in ext_matched})
        accounts[aid] = {
            "account_id": aid, "tenant": state["tenant"], "market": state["market"],
            "name": first["account_name"], "account_type": first["account_type"],
            "city": first["city"], "region": first["region"], "address": first.get("address", ""),
            "lat": None, "lon": None, "geocode_source": "",
            "verification": ver, "verification_method": method,
            "verified_at": max((f["fetched_at"] for f in ext_matched), default=""),
            "fact_ids": sorted(f["fact_id"] for f in fs),
            "brands_present": brands, "house_present": house in brands,
            "client_status": json.loads(first.get("extra") or "{}").get("client_status", "") if client else "",
            "projected_by": f"poc/ingest/graph.py@{GRAPH_VERSION}", "projected_at": C.now_iso(), "run_id": state["run_id"],
        }
        for b in sorted({f["brand"] for f in external}):
            bfa = [f for f in external if f["brand"] == b]
            b_reached = [f for f in bfa if f.get("http_status") == 200]
            bf = [f for f in b_reached if f["matched"]]
            pid = C.sha(f"{aid}|{b}")[:32]
            if bfa and not b_reached:
                unreachable_pairs.append(pid)
            presence.append({
                "presence_id": pid, "account_id": aid, "brand": b,
                "tenant": state["tenant"], "market": state["market"],
                "fact_count": len(bf), "present": bool(bf),
                "first_seen": min((f["fetched_at"] for f in bf), default=""),
                "last_seen": max((f["fetched_at"] for f in bf), default=""),
                "fact_ids": sorted(f["fact_id"] for f in bf), "stale": False,
                "how": (f"{len(bf)} matched fact(s) for {b} at {first['account_name']} from "
                        f"{', '.join(sorted({f['source_id'] for f in bf}))}" if bf else
                        (f"source(s) {', '.join(sorted({f['source_id'] for f in bfa}))} unreachable this run "
                         f"(HTTP {', '.join(sorted({str(f.get('http_status')) for f in bfa}))}), no information"
                         if bfa and not b_reached else
                         f"searched {', '.join(sorted({f['source_id'] for f in b_reached}))}, no match for {b}")),
                "projected_by": f"poc/ingest/graph.py@{GRAPH_VERSION}", "projected_at": C.now_iso(), "run_id": state["run_id"],
            })
    return {"accounts": accounts, "presence": presence,
            "unreachable_accounts": unreachable_accounts, "unreachable_pairs": unreachable_pairs}


def geocode(state: IngestState) -> dict:
    cache = json.loads(GEOCODE_CACHE.read_text("utf-8")) if GEOCODE_CACHE.exists() else {}
    accounts, problems, calls = dict(state.get("accounts", {})), [], 0
    for aid, a in accounts.items():
        q = ", ".join(x for x in (a.get("address") or a["name"], a["city"], "United Kingdom") if x)
        if q in cache:
            hit = cache[q]
        else:
            if calls:
                time.sleep(1.1)  # Nominatim: one request per second, named User-Agent
            calls += 1
            try:
                r = httpx.get("https://nominatim.openstreetmap.org/search",
                              params={"q": q, "format": "json", "limit": 1, "countrycodes": "gb"},
                              headers={"User-Agent": C.USER_AGENT}, timeout=20)
                js = r.json() if r.status_code == 200 else []
                hit = {"lat": float(js[0]["lat"]), "lon": float(js[0]["lon"]), "display": js[0]["display_name"]} if js else None
            except Exception as e:
                hit = None
                problems.append({"node": "geocode", "account_id": aid, "problem": f"{type(e).__name__}: {e}"})
            cache[q] = hit
        if hit:
            a.update(lat=hit["lat"], lon=hit["lon"], geocode_source=f"nominatim: {hit['display'][:120]}")
        else:
            problems.append({"node": "geocode", "account_id": aid, "severity": "info", "problem": f"no geocode for {q!r}"})
    GEOCODE_CACHE.write_text(json.dumps(cache, indent=1, ensure_ascii=False), "utf-8")
    return {"accounts": accounts, "problems": problems}


FORBIDDEN = re.compile(r"person|email|phone|purchase|wealth|income|birth|gender", re.I)


def verify(state: IngestState) -> dict:
    problems = []
    facts = {f["fact_id"]: f for f in state.get("facts", [])}
    for a in state.get("accounts", {}).values():
        if a["verification"] == "verified":
            ok = any(facts[i]["locator"].startswith("http") and facts[i]["content_sha256"]
                     for i in a["fact_ids"] if i in facts and facts[i]["matched"] and facts[i]["source_kind"] != "client_input")
            if not ok:
                problems.append({"node": "verify", "account_id": a["account_id"], "severity": "error",
                                 "problem": "verified without an external fact carrying url and hash"})
        bad = [k for k in a if FORBIDDEN.search(k)]
        if bad:
            problems.append({"node": "verify", "account_id": a["account_id"], "severity": "error",
                             "problem": f"forbidden field(s) on account: {bad}"})
        unknown = set(a["brands_present"]) - set(C.BRANDS["brands"])
        if unknown:
            problems.append({"node": "verify", "account_id": a["account_id"], "severity": "error",
                             "problem": f"brand not in registry: {sorted(unknown)}"})
    errors = [p for p in problems if p.get("severity") == "error"]
    return {"problems": problems, "report": {"ok": not errors}}


def persist(state: IngestState) -> dict:
    import lancedb
    import pyarrow as pa
    db = lancedb.connect(LAKEHOUSE)
    lt = db.list_tables()
    existing = set(lt.tables) if hasattr(lt, "tables") else set(lt)

    def upsert(name: str, rows: list[dict], key: str):
        if not rows:
            return 0
        table = pa.Table.from_pylist(rows)
        if name in existing:
            db.open_table(name).merge_insert(key).when_matched_update_all().when_not_matched_insert_all().execute(table)
        else:
            db.create_table(name, table)
        return len(rows)

    n_facts = upsert("source_facts", state.get("facts", []), "fact_id")
    n_acc = n_pres = kept_acc = kept_pres = 0
    if state.get("report", {}).get("ok"):
        # Rows whose sources were not reached this run keep their last good projection:
        # an outage is not evidence of absence.
        accounts = list(state.get("accounts", {}).values())
        keep = set(state.get("unreachable_accounts", []))
        if keep and "accounts_projection" in existing:
            have = {r["account_id"] for r in db.open_table("accounts_projection").search()
                    .select(["account_id"]).limit(100000).to_list()}
            kept_acc = sum(1 for a in accounts if a["account_id"] in keep and a["account_id"] in have)
            accounts = [a for a in accounts if not (a["account_id"] in keep and a["account_id"] in have)]
        n_acc = upsert("accounts_projection", accounts, "account_id")
        pres = list(state.get("presence", []))
        keep_p = set(state.get("unreachable_pairs", []))
        if "brand_presence" in existing:
            old_rows = db.open_table("brand_presence").to_arrow().to_pylist()
            old_by_id = {o["presence_id"]: o for o in old_rows}
            kept_pres = sum(1 for p in pres if p["presence_id"] in keep_p and p["presence_id"] in old_by_id)
            pres = [old_by_id[p["presence_id"]] if (p["presence_id"] in keep_p and p["presence_id"] in old_by_id) else p
                    for p in pres]
            seen = {p["presence_id"] for p in pres}
            for old in old_rows:
                if old["presence_id"] not in seen and old.get("market") == state["market"] and old.get("present"):
                    old["stale"] = True
                    pres.append(old)
        n_pres = upsert("brand_presence", pres, "presence_id")
    return {"report": {**state.get("report", {}), "persisted": {"source_facts": n_facts, "accounts_projection": n_acc,
                                                                 "brand_presence": n_pres},
                       "kept_last_good": {"accounts": kept_acc, "brand_presence": kept_pres}}}


def report(state: IngestState) -> dict:
    facts = state.get("facts", [])
    by_source = {}
    for f in facts:
        d = by_source.setdefault(f["source_id"], {"facts": 0, "matched": 0})
        d["facts"] += 1
        d["matched"] += int(f["matched"])
    accs = state.get("accounts", {}).values()
    external = [f for f in facts if f["source_kind"] != "client_input"]
    unreachable: dict[str, set] = {}
    for f in external:
        if f.get("http_status") != 200:
            unreachable.setdefault(f["source_id"], set()).add(str(f.get("http_status")))
    sources_reached = sorted({f["source_id"] for f in external if f.get("http_status") == 200})
    rep = {**state.get("report", {}), "run_id": state["run_id"], "tenant": state["tenant"], "market": state["market"],
           "graph_version": GRAPH_VERSION, "sources_enabled": len(state.get("registry", [])),
           "facts": len(facts), "by_source": by_source,
           "sources_reached": sources_reached,
           "sources_unreachable": {k: sorted(v) for k, v in sorted(unreachable.items())},
           "external_information": bool(sources_reached),
           "degraded": bool(unreachable),
           "accounts": {v: sum(1 for a in accs if a["verification"] == v) for v in ("verified", "to_confirm", "unverified")},
           "geocoded": sum(1 for a in accs if a.get("lat") is not None),
           "problems": state.get("problems", []), "finished_at": C.now_iso()}
    logs = REPO / "logs"
    logs.mkdir(exist_ok=True)
    (logs / f"ingest_{state['run_id'].replace(':', '')}.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False), "utf-8")
    (logs / "ingest_last.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False), "utf-8")
    return {"report": rep}


def build_graph():
    g = StateGraph(IngestState)
    for name, fn in (("plan_sources", plan_sources), ("fetch", fetch), ("normalise", normalise),
                     ("resolve_accounts", resolve_accounts), ("geocode", geocode), ("verify", verify),
                     ("persist", persist), ("report", report)):
        g.add_node(name, fn)
    g.add_edge(START, "plan_sources")
    g.add_conditional_edges("plan_sources", fan_out, ["fetch"])
    g.add_edge("fetch", "normalise")
    g.add_edge("normalise", "resolve_accounts")
    g.add_edge("resolve_accounts", "geocode")
    g.add_edge("geocode", "verify")
    g.add_edge("verify", "persist")
    g.add_edge("persist", "report")
    g.add_edge("report", END)
    return g.compile()


def run(tenant: str = "billecart", market: str = "UK") -> dict:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return build_graph().invoke({"tenant": tenant, "market": market, "run_id": run_id,
                                 "facts": [], "problems": []}, {"recursion_limit": 100})["report"]
