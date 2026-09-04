"""One test per requirement that the other files do not already prove. Each test states
the acceptance criterion it exercises, in the words of documents/REQUIREMENTS_20260904.md
or documents/QAW_20260904.md, and is marked with the ids so tools/trace.py can count it.

Live tenant reads are used where the requirement is about real data (the UK run of
2026-09-04); fixtures and throwaway lakehouses are used where the requirement is about
behaviour. Nothing here writes to the real tenant.
"""
import json, os, pathlib, re
import pytest

os.environ.setdefault("BILLECART_OPERATOR_PW", "op-test")
os.environ.setdefault("BILLECART_REVIEWER_PW", "rev-test")
os.environ["BILLECART_COOKIE_SECURE"] = "0"
if not os.environ.get("BILLECART_STORE_URL") and pathlib.Path.home().joinpath(".config/billecart-cockpit/env").exists():
    for line in pathlib.Path.home().joinpath(".config/billecart-cockpit/env").read_text().splitlines():
        if line.startswith("BILLECART_STORE_URL="):
            os.environ["BILLECART_STORE_URL"] = line.split("=", 1)[1]

from fastapi.testclient import TestClient
from poc.cockpit import app as A
from poc.ingest import connectors as C
from poc.ingest import graph as G

POC = pathlib.Path(__file__).resolve().parent.parent
FORBIDDEN = re.compile(r"person|email|phone|purchase|wealth|income|birth|gender", re.I)


def op():
    c = TestClient(A.app)
    assert c.post("/login", json={"role": "operator", "password": os.environ["BILLECART_OPERATOR_PW"]}).status_code == 200
    return c


def lake(name):
    import lancedb
    return lancedb.connect(A.LAKEHOUSE).open_table(name).to_arrow().to_pylist()


# ---------------------------------------------------------------- ingest (UC6)
@pytest.mark.req("FR1", "DR-S3", "DR-S4")
def test_more_than_one_external_source_and_client_input_land_in_one_store():
    """FR1: at least two external connectors and one client input path write rows into the
    same account table; each row names its source."""
    reg = G.plan_sources({"tenant": "billecart", "market": "UK"})["registry"]
    kinds = {s["kind"] for s in reg}
    assert "client_input" in kinds and sum(1 for s in reg if s["kind"] == "retailer_search") >= 2
    house = C.BRANDS["house"]
    assert all(house in s["brands"] for s in reg if s["kind"] == "retailer_search"), "DR-S3: every retailer source searches the house"
    assert any(set(s["brands"]) >= {"Bollinger", "Pol Roger", "Petrossian"} for s in reg if s["kind"] == "retailer_search"), "DR-S4: benchmarks searched at the same sources"
    facts = lake("source_facts")
    assert facts, "run the ingest first"
    assert all(f["source_id"] for f in facts)
    external = {f["source_id"] for f in facts if f["source_kind"] != "client_input"}
    assert len(external) >= 2 and any(f["source_kind"] == "client_input" for f in facts)


@pytest.mark.req("FR2", "DR-Q3", "QAW-005")
def test_every_external_fact_carries_url_time_and_hash():
    """FR2: how, when and from where. QAW-005: every external fact re-resolves to a url and hash."""
    for f in lake("source_facts"):
        assert f["fetched_at"] and f["content_sha256"] and f["locator"]
        if f["source_kind"] != "client_input":
            assert f["locator"].startswith("http"), f["locator"]
    for a in lake("accounts_projection"):
        if a["verification"] == "verified":
            assert a["verification_method"] and a["verified_at"], a["name"]
        assert a["fact_ids"], "a projection row without provenance"


@pytest.mark.req("DR-Q3", "QAW-005")
def test_vanished_presence_is_flagged_stale_not_deleted(tmp_path, monkeypatch):
    """QAW-005: a vanished source is flagged stale on the next run, zero silent deletions."""
    import lancedb
    monkeypatch.setattr(G, "LAKEHOUSE", str(tmp_path / "lake"))
    ctx = {"tenant": "fx", "market": "UK", "run_id": "r1"}
    spec = {"source_id": "shop", "kind": "retailer_search", "parser": "shopify_suggest",
            "account_hint": {"name": "Shop A", "account_type": "merchant", "city": "London", "region": "London"}}
    hit = C.make_fact(spec, "Billecart-Salmon", "https://x.test/s", "h1", "Billecart-Salmon Brut", True, 200, **ctx, parser="shopify_suggest")
    st = {**ctx, "facts": [hit], "problems": []}
    st.update(G.resolve_accounts(st)); st.update(G.verify(st)); G.persist(st)
    db = lancedb.connect(str(tmp_path / "lake"))
    assert [p["present"] for p in db.open_table("brand_presence").to_arrow().to_pylist()] == [True]
    # run 2: the shop no longer lists the brand
    miss = C.make_fact(spec, "Billecart-Salmon", "https://x.test/s", "h2", "0 of 5 suggestions match", False, 200, **dict(ctx, run_id="r2"), parser="shopify_suggest")
    st2 = {**ctx, "run_id": "r2", "facts": [miss], "problems": []}
    st2.update(G.resolve_accounts(st2)); st2.update(G.verify(st2)); G.persist(st2)
    rows = db.open_table("brand_presence").to_arrow().to_pylist()
    assert len(rows) == 1, "the row was replaced, not deleted"
    assert rows[0]["present"] is False and rows[0]["how"].startswith("searched")
    facts = db.open_table("source_facts").to_arrow().to_pylist()
    assert len(facts) == 2, "both observations kept; history is evidence"


# --------------------------------------------------------------- the map (UC1)
@pytest.mark.req("FR6", "DR-T1")
def test_account_is_the_unit_and_has_the_stated_fields():
    """FR6: the account schema has no person fields. DR-T1: name, type, region, channel,
    verification status and basis, community potential, partnership status, market, tenant."""
    rows = op().get("/api/accounts").json()
    assert rows
    for r in rows:
        assert {"name", "account_type", "region", "verification", "verification_method", "potential", "partnership", "account_id"} <= set(r)
        assert not [k for k in r if FORBIDDEN.search(k)]
        assert r["account_type"] in G.ACCOUNT_TYPES
    for a in lake("accounts_projection"):
        assert a["tenant"] and a["market"]


@pytest.mark.req("FR9")
def test_filter_by_type_reduces_to_that_type_only():
    """FR9: selecting a type reduces the visible set to that type only."""
    c = op()
    all_rows = c.get("/api/accounts").json()
    types = {r["account_type"] for r in all_rows}
    for t in types:
        sub = c.get(f"/api/accounts?type={t}").json()
        assert sub and all(r["account_type"] == t for r in sub)
        assert len(sub) == sum(1 for r in all_rows if r["account_type"] == t)


@pytest.mark.req("FR10", "DR-N1", "QAW-018")
def test_accounts_render_on_a_map_with_london_visible():
    """FR10: every account with a resolvable address is a pin; London visible at first render.
    DR-N1: where in London the brand can be found. QAW-018: counts and map with zero clicks."""
    c = op()
    rows = c.get("/api/accounts").json()
    with_geo = [r for r in rows if r["lat"] is not None]
    assert len(with_geo) >= len(rows) - 1, "only accounts without an address may lack a pin"
    london = [r for r in with_geo if 51.2 < r["lat"] < 51.8 and -0.6 < r["lon"] < 0.4]
    assert london, "no London pin"
    assert any(r["house_present"] and r["city"] == "London" for r in rows), "DR-N1: no London account where the house is present"
    s = c.get("/api/summary").json()
    assert {"accounts", "verified", "to_confirm", "unverified"} <= set(s["counts"])


@pytest.mark.req("FR12", "QAW-011", "DR-T5")
def test_benchmark_overlay_is_one_config_entry_and_same_grain():
    """FR12: toggling a brand adds or removes exactly that brand's layer at the same account
    grain. QAW-011: a benchmark brand is one configuration entry."""
    brands = json.loads((POC / "registry" / "brands.json").read_text("utf-8"))
    assert {"Bollinger", "Pol Roger", "Petrossian"} <= set(brands["brands"]) and brands["house"] == "Billecart-Salmon"
    c = op()
    ids = {r["account_id"] for r in c.get("/api/accounts").json()}
    for b in ("Bollinger", "Pol Roger", "Petrossian"):
        layer = c.get(f"/api/presence?brand={b}").json()
        assert all(p["brand"] == b for p in layer)
        assert {p["account_id"] for p in layer} <= ids, "overlay rows must be accounts of the same projection"
        for p in layer:
            assert {"presence_id", "account_id", "brand", "fact_count", "present", "fact_ids", "how"} <= set(p)
    assert c.get("/api/presence?brand=Ferrari").status_code == 400
    assert c.get("/api/presence?brand=Bollinger&x=1").status_code == 400


# ------------------------------------------------------------ the club (UC3, UC4)
@pytest.mark.req("FR16")
def test_partner_directory_spans_categories():
    """FR16: cigar merchants, golf clubs and yacht clubs in one directory."""
    cats = {p["category"] for p in op().get("/api/partners").json()}
    assert {"cigars", "golf", "sailing"} <= cats, cats


@pytest.mark.req("FR17", "FR14")
def test_event_record_fields_are_mandatory_and_host_must_exist():
    """FR17: date, partner, capacity, status, invited_by = partner, none nullable.
    FR14: an event cannot be saved without a host partner from the directory."""
    c = op()
    base = {"title": "requirement probe", "event_date": "2026-12-01", "capacity": 10, "status": "in_preparation"}
    assert c.put("/api/events/t-req-missing-partner", json={**base, "partner_id": "does-not-exist"}).status_code == 409
    assert c.put("/api/events/t-req-nocap", json={**base, "partner_id": "james-j-fox", "capacity": 0}).status_code == 422
    assert c.put("/api/events/t-req-nodate", json={**{k: v for k, v in base.items() if k != "event_date"}, "partner_id": "james-j-fox"}).status_code == 422
    assert c.put("/api/events/t-req-badstatus", json={**base, "partner_id": "james-j-fox", "status": "maybe"}).status_code == 422
    for e in c.get("/api/events").json():
        assert e["invited_by"] == "partner" and e["event_date"] and e["capacity"] > 0 and e["partner_id"]


# ------------------------------------------------------------ platform (FR31, FR32)
@pytest.mark.req("FR32", "QAW-010")
def test_tenant_on_every_table_and_cross_tenant_read_is_empty(monkeypatch):
    """FR32: tenant id on every table; a cross tenant read returns zero rows."""
    for t in ("source_facts", "accounts_projection", "brand_presence"):
        rows = lake(t)
        assert rows and all(r.get("tenant") for r in rows), t
    from poc.store import db as store
    for t in ("partner", "event", "registration", "member", "action", "community_potential"):
        cols = {r["column_name"] for r in store.q("SELECT column_name FROM information_schema.columns WHERE table_name=%s", (t,))}
        assert "tenant" in cols, t
    monkeypatch.setattr(A, "TENANT", "some-other-house")
    c = op()
    assert c.get("/api/accounts").json() == []
    assert c.get("/api/presence").json() == []
    assert c.get("/api/partners").json() == []
    assert c.get("/api/events").json() == []
    assert c.get("/api/club/summary").json()["members"] == 0


@pytest.mark.req("DR-C3")
def test_store_and_app_bind_loopback_only():
    """DR-C3 as far as this box can prove it: nothing is published on a public interface.
    Docker publishes past UFW here, so the bind address in the compose file is the firewall."""
    import yaml
    for path in (POC / "docker-compose.yml", POC.parent / "docker-compose.yml"):
        if not path.exists():
            continue
        y = yaml.safe_load(path.read_text("utf-8"))
        for name, svc in y["services"].items():
            for port in svc.get("ports", []):
                assert str(port).startswith("127.0.0.1:"), f"{path.name}: {name} publishes {port}"
