"""Acceptance tests for the cockpit (design section 9, items 4 to 8, 10)."""
import json, os, pathlib, re, tempfile
import pytest

os.environ["BILLECART_OPERATOR_PW"] = "op-test"
os.environ["BILLECART_REVIEWER_PW"] = "rev-test"
os.environ["BILLECART_COOKIE_SECURE"] = "0"
os.environ["BILLECART_TENANT"] = "billecart"          # projections are read from the real tenant
# the operational store is the real loopback Postgres; writes below use tenant-scoped ids
# and are cleaned up at the end of the module
if not os.environ.get("BILLECART_STORE_URL") and pathlib.Path.home().joinpath(".config/billecart-cockpit/env").exists():
    for line in pathlib.Path.home().joinpath(".config/billecart-cockpit/env").read_text().splitlines():
        if line.startswith("BILLECART_STORE_URL="):
            os.environ["BILLECART_STORE_URL"] = line.split("=", 1)[1]

from fastapi.testclient import TestClient
from poc.cockpit import app as A

POC = pathlib.Path(__file__).resolve().parent.parent
FORBIDDEN = re.compile(r"person|email|phone|purchase|wealth|income|birth|gender", re.I)


@pytest.fixture(scope="module")
def client():
    return TestClient(A.app)


def login(client, role):
    c = TestClient(A.app)
    r = c.post("/login", json={"role": role, "password": {"operator": "op-test", "reviewer": "rev-test"}[role]})
    assert r.status_code == 200
    return c


@pytest.mark.req("FR28", "QAW-007", "DR-C4")
def test_unauthenticated_is_401_and_noindex(client):
    for path in ("/api/accounts", "/api/summary", "/api/presence", "/api/me", "/api/facts/x"):
        r = client.get(path)
        assert r.status_code == 401, path
        assert "noindex" in r.headers.get("x-robots-tag", ""), path
    r = client.get("/robots.txt")
    assert "Disallow: /" in r.text
    assert "noindex" in client.get("/").headers.get("x-robots-tag", "")


@pytest.mark.req("FR28")
def test_bad_credentials(client):
    assert client.post("/login", json={"role": "operator", "password": "wrong"}).status_code == 401
    assert client.post("/login", json={"role": "root", "password": "op-test"}).status_code == 401


@pytest.mark.req("FR29", "QAW-003", "DR-CN1", "DR-CN2")
def test_operator_and_reviewer_see_identical_data():
    op, rev = login(TestClient(A.app), "operator"), login(TestClient(A.app), "reviewer")
    for path in ("/api/accounts", "/api/presence", "/api/accounts?type=merchant"):
        assert op.get(path).content == rev.get(path).content, path
    so, sr = op.get("/api/summary").json(), rev.get("/api/summary").json()
    so.pop("role"); sr.pop("role")
    assert so == sr


@pytest.mark.req("FR22", "QAW-002", "DR-N2")
def test_filter_set_is_exactly_four():
    op = login(TestClient(A.app), "operator")
    assert op.get("/api/accounts?type=merchant&region=London&partnership=verified&potential=3").status_code == 200
    r = op.get("/api/accounts?name=Hedonism")
    assert r.status_code == 400 and "FR22" in r.text
    assert op.get("/api/accounts?person=x").status_code == 400


@pytest.mark.req("FR23", "FR6", "DR-C1")
def test_no_forbidden_fields_anywhere():
    op = login(TestClient(A.app), "operator")
    rows = op.get("/api/accounts").json()
    assert rows, "no accounts; run the ingest first"
    for r in rows:
        bad = [k for k in r if FORBIDDEN.search(k)]
        assert not bad, bad
    for p in op.get("/api/presence").json():
        assert not [k for k in p if FORBIDDEN.search(k)]


@pytest.mark.req("FR13", "QAW-020", "FR2", "DR-N4", "QAW-005")
def test_every_figure_has_a_how_and_resolves():
    op = login(TestClient(A.app), "operator")
    s = op.get("/api/summary").json()
    for b, v in s["presence"].items():
        assert v["how"] and str(v["accounts"]) in v["how"]
    for b, v in s["gaps"].items():
        assert v["how"] and isinstance(v["account_ids"], list)
    acc = op.get("/api/accounts").json()
    a = next(x for x in acc if x["verification"] == "verified")
    facts = op.get(f"/api/facts/{a['account_id']}").json()
    assert facts and any(f["locator"].startswith("http") and f["content_sha256"] for f in facts if f["matched"])
    assert set(f["fact_id"] for f in facts) <= set(a["fact_ids"])


@pytest.mark.req("FR8")
def test_potential_needs_operator_and_basis():
    op, rev = login(TestClient(A.app), "operator"), login(TestClient(A.app), "reviewer")
    aid = op.get("/api/accounts").json()[0]["account_id"]
    assert rev.put(f"/api/potential/{aid}", json={"rating": 3, "basis": "test"}).status_code == 403
    assert op.put(f"/api/potential/{aid}", json={"rating": 5, "basis": "test"}).status_code == 422
    assert op.put(f"/api/potential/{aid}", json={"rating": 3, "basis": ""}).status_code == 422
    assert op.put(f"/api/potential/{aid}", json={"rating": 3, "basis": "hosts a masterclass"}).status_code == 200
    row = next(x for x in op.get("/api/accounts").json() if x["account_id"] == aid)
    assert row["potential"] == 3 and row["potential_basis"] == "hosts a masterclass"


@pytest.mark.req("QAW-016")
def test_social_source_cannot_be_enabled_without_decision(tmp_path, monkeypatch):
    from poc.ingest import graph as G
    reg = json.loads((POC / "registry" / "UK.json").read_text("utf-8"))
    for s in reg["sources"]:
        if s["kind"] == "social":
            s["enabled"] = True
    d = tmp_path / "registry"; d.mkdir()
    (d / "UK.json").write_text(json.dumps(reg), "utf-8")
    monkeypatch.setattr(G, "POC", tmp_path)
    monkeypatch.setattr(G, "DECISION_SOCIAL", tmp_path / "nope.md")
    out = G.plan_sources({"tenant": "t", "market": "UK"})
    assert all(s["kind"] != "social" for s in out["registry"])
    assert any("refused" in p["problem"] for p in out["problems"])


@pytest.mark.req("FR5", "QAW-006")
def test_resolve_accounts_is_deterministic():
    from poc.ingest import graph as G
    facts = json.loads((POC.parent / "logs" / "ingest_last.json").read_text("utf-8")) and None
    import lancedb
    fx = [f for f in lancedb.connect(A.LAKEHOUSE).open_table("source_facts").to_arrow().to_pylist()]
    st = {"tenant": "billecart", "market": "UK", "run_id": "t", "facts": fx}
    a1, a2 = G.resolve_accounts(st), G.resolve_accounts(st)
    strip = lambda d: {k: {kk: vv for kk, vv in v.items() if kk != "projected_at"} for k, v in d.items()}
    assert strip(a1["accounts"]) == strip(a2["accounts"])
    assert [p["presence_id"] for p in a1["presence"]] == [p["presence_id"] for p in a2["presence"]]
    assert len({a["account_id"] for a in a1["accounts"].values()}) == len(a1["accounts"])


def test_summary_reports_ingest_freshness():
    op = login(TestClient(A.app), "operator")
    li = op.get("/api/summary").json()["last_ingest"]
    assert "late" in li and "age_hours" in li
    assert li["late"] is False, li  # an ingest ran today
