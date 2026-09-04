"""Design section 9 items 9 and 10 plus the operations endpoints: health, export, the day 90
read, and the two scale properties (QAW-009 market parametric, QAW-012 filter speed)."""
import io, json, os, pathlib, tempfile, time, zipfile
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

POC = pathlib.Path(__file__).resolve().parent.parent


def op():
    c = TestClient(A.app)
    assert c.post("/login", json={"role": "operator", "password": os.environ["BILLECART_OPERATOR_PW"]}).status_code == 200
    return c


def test_healthz_is_public_and_says_nothing_about_content():
    r = TestClient(A.app).get("/healthz")
    assert r.status_code in (200, 503)
    j = r.json()
    assert set(j) == {"lakehouse", "store", "ingest"}
    assert "noindex" in r.headers["x-robots-tag"]


@pytest.mark.req("QAW-019", "DR-CN3")
def test_export_is_open_formats_without_members():
    r = op().get("/api/export")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/zip")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(z.namelist())
    assert {"accounts_projection.csv", "brand_presence.csv", "source_facts.csv", "partners.csv", "events.csv", "README.txt"} <= names
    assert not any("member" in n for n in names)
    facts = z.read("source_facts.csv").decode("utf-8")
    assert "content_sha256" in facts.splitlines()[0] and "fetched_at" in facts.splitlines()[0]
    rev = TestClient(A.app); rev.post("/login", json={"role": "reviewer", "password": os.environ["BILLECART_REVIEWER_PW"]})
    assert rev.get("/api/export").status_code == 403


@pytest.mark.req("FR25", "DR-N3")
def test_day_90_read_is_counts_with_derivations():
    j = op().get("/api/club/read").json()
    for k in ("registrations", "attendance", "referral_effect", "base"):
        assert "how" in j[k] and "value" in j[k] or k == "base"
    for p in j["by_partner"]:
        assert set(p) == {"partner_id", "partner", "account_id", "events", "registrations", "attended_reported"}


@pytest.mark.req("FR31", "QAW-009")
def test_market_is_a_parameter(tmp_path, monkeypatch):
    """QAW-009: a second market is a registry file, not a code change."""
    from poc.ingest import graph as G
    reg = json.loads((POC / "registry" / "UK.json").read_text("utf-8"))
    de = {"market": "DE", "sources": [dict(s, source_id=s["source_id"] + "_de") for s in reg["sources"] if s["kind"] == "client_input"]}
    d = tmp_path / "registry"; d.mkdir(); (d / "DE.json").write_text(json.dumps(de), "utf-8")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "client_input_DE.csv").write_text(
        "name,account_type,city,region,address,client_status,client_note,source_unit\n"
        "Beispiel Weinhandlung,merchant,Berlin,Berlin,Unter den Linden 1,À CONFIRMER,fixture,T\n", "utf-8")
    monkeypatch.setattr(G, "POC", tmp_path)
    from poc.ingest import connectors as C
    monkeypatch.setattr(C, "POC", tmp_path)
    st = {"tenant": "fixture", "market": "DE", "run_id": "t", "facts": [], "problems": []}
    st.update(G.plan_sources(st))
    assert [s["source_id"] for s in st["registry"]] == ["client_input_de"]
    facts = []
    for spec in st["registry"]:
        f, p = C.run_source(spec, {"tenant": "fixture", "market": "DE", "run_id": "t"}); facts += f
    st["facts"] = facts
    out = G.resolve_accounts(st)
    a = list(out["accounts"].values())[0]
    assert a["market"] == "DE" and a["verification"] == "to_confirm"
    assert set(a) == set(next(iter(G.resolve_accounts({"tenant": "fixture", "market": "DE", "run_id": "t", "facts": facts})["accounts"].values())))


@pytest.mark.req("QAW-012", "FR9")
def test_filter_round_trip_under_one_second_on_1000_accounts(tmp_path, monkeypatch):
    """QAW-012, on a synthetic projection in a throwaway lakehouse, never in the real tenant."""
    import lancedb, pyarrow as pa
    rows = []
    for i in range(1000):
        rows.append({"account_id": f"fixture|UK|acc-{i}", "tenant": "billecart", "market": "UK", "name": f"Account {i}",
                     "account_type": ["club", "distributor", "hotel", "merchant"][i % 4], "city": "London", "region": ["London", "South East", "Solent"][i % 3],
                     "address": "", "lat": 51.5 + i / 10000, "lon": -0.1, "geocode_source": "fixture",
                     "verification": ["verified", "to_confirm", "unverified"][i % 3], "verification_method": "fixture", "verified_at": "",
                     "fact_ids": [f"f{i}"], "brands_present": ["Billecart-Salmon"] if i % 2 else [], "house_present": bool(i % 2),
                     "client_status": "", "projected_by": "fixture", "projected_at": "", "run_id": "fixture"})
    db = lancedb.connect(str(tmp_path / "lake"))
    db.create_table("accounts_projection", pa.Table.from_pylist(rows))
    db.create_table("brand_presence", pa.Table.from_pylist([{"presence_id": f"p{i}", "account_id": f"fixture|UK|acc-{i}", "brand": "Bollinger",
                    "tenant": "billecart", "market": "UK", "fact_count": 1, "present": True, "first_seen": "", "last_seen": "", "fact_ids": [], "stale": False,
                    "how": "fixture", "projected_by": "fixture", "projected_at": "", "run_id": "fixture"} for i in range(1000)]))
    monkeypatch.setattr(A, "LAKEHOUSE", str(tmp_path / "lake"))
    c = op()
    c.get("/api/accounts")  # warm
    t0 = time.perf_counter(); r = c.get("/api/accounts?type=merchant&region=London"); dt = time.perf_counter() - t0
    assert r.status_code == 200 and len(r.json()) > 0
    assert dt < 1.0, f"filter round trip {dt:.3f}s"
    t0 = time.perf_counter(); r = c.get("/api/summary?type=club"); dt2 = time.perf_counter() - t0
    assert r.status_code == 200 and dt2 < 1.0, f"summary {dt2:.3f}s"


@pytest.mark.req("FR3", "FR7", "QAW-004", "DR-Q1", "DR-S1")
def test_client_input_account_becomes_verified_on_external_fact():
    """Design section 9 item 3 (QAW-004), on fixture facts, no network."""
    from poc.ingest import graph as G
    from poc.ingest import connectors as C
    ctx = {"tenant": "fixture", "market": "UK", "run_id": "t"}
    spec_client = {"source_id": "client_input", "kind": "client_input", "parser": "client_input"}
    spec_ext = {"source_id": "shop", "kind": "retailer_search", "parser": "shopify_suggest",
                "account_hint": {"name": "Berry Bros & Rudd", "account_type": "distributor", "city": "London", "region": "London"}}
    client = C.make_fact(spec_client, "Billecart-Salmon", "client_input_UK.csv row 2", "abc", "Berry Bros & Rudd | deck", True, 200,
                         **ctx, parser="client_input", account={"name": "Berry Bros & Rudd", "account_type": "distributor", "city": "London", "region": "London", "address": ""},
                         extra={"client_status": "VÉRIFIÉ"})
    st = {**ctx, "facts": [client]}
    a = list(G.resolve_accounts(st)["accounts"].values())[0]
    assert a["verification"] == "to_confirm" and a["verification_method"] == "client input only" and a["verified_at"] == ""
    miss = C.make_fact(spec_ext, "Billecart-Salmon", "https://example.test/search?q=x", "def", "0 of 3 suggestions match", False, 200, **ctx, parser="shopify_suggest")
    a = list(G.resolve_accounts({**ctx, "facts": [client, miss]})["accounts"].values())[0]
    assert a["verification"] == "to_confirm", "a non matching external fact must not verify"
    hit = C.make_fact(spec_ext, "Billecart-Salmon", "https://example.test/search?q=x", "def", "Champagne Billecart-Salmon, Réserve", True, 200, **ctx, parser="shopify_suggest")
    a = list(G.resolve_accounts({**ctx, "facts": [client, miss, hit]})["accounts"].values())[0]
    assert a["verification"] == "verified" and a["verification_method"] == "external fact + client input" and a["verified_at"] == hit["fetched_at"]
    assert hit["fact_id"] in a["fact_ids"] and client["fact_id"] in a["fact_ids"]
    st2 = {**ctx, "facts": [client, miss, hit], "accounts": {a["account_id"]: a}, "presence": []}
    assert G.verify(st2)["report"]["ok"] is True
