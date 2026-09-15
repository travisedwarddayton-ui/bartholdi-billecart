"""An outage is not evidence of absence (design 12, DESIGN_cxo_brief_20260915.md).

On 14 and 15 Sep 2026 the box lost its Ethernet link during the 06:40 ingest; every
external fetch came back http 0 and the projection was rewritten to zero verified. The
graph now treats a fact that did not reach its source as carrying no information and
keeps the last good projection for that account and brand.
"""
import json
import pytest

from poc.ingest import connectors as C
from poc.ingest import graph as G


def _spec(source_id, kind):
    return {"source_id": source_id, "kind": kind, "account_hint": {"name": "Berry Bros & Rudd", "account_type": "distributor",
                                                                   "city": "London", "region": "London", "address": ""}}


def _facts(run_id, status, matched):
    client_spec = _spec("client_input", "client_input")
    ext_spec = _spec("bbr", "retailer_search")
    fs = [C.make_fact(client_spec, "Billecart-Salmon", "client_input_UK.csv row 2", "x", "Berry Bros & Rudd | deck | VÉRIFIÉ",
                      True, 200, "billecart", "UK", run_id, "client_input", extra={"client_status": "VÉRIFIÉ"})]
    for brand in ("Billecart-Salmon", "Bollinger"):
        fs.append(C.make_fact(ext_spec, brand, "https://www.bbr.com/search?query=" + brand, "y",
                              "Champagne " + brand if matched else f"HTTP {status}", matched, status,
                              "billecart", "UK", run_id, "html_brand_links"))
    return fs


def _project_and_persist(state):
    state = {**state, **G.resolve_accounts(state)}
    state = {**state, **G.verify(state)}
    state = {**state, **G.persist(state)}
    return state


@pytest.fixture(autouse=True)
def _isolated_logs(tmp_path, monkeypatch):
    # G.report writes logs/ingest_last.json, which the running cockpit reads for its freshness
    # line; a test must never write the real one (it did once, on 2026-09-15).
    monkeypatch.setattr(G, "REPO", tmp_path)


@pytest.mark.req("FR7", "QAW-004")
def test_unreachable_sources_keep_the_last_good_projection(tmp_path, monkeypatch):
    import lancedb
    monkeypatch.setattr(G, "LAKEHOUSE", str(tmp_path / "lake"))
    base = {"tenant": "billecart", "market": "UK", "registry": [], "problems": []}
    good = _project_and_persist({**base, "run_id": "r1", "facts": _facts("r1", 200, True)})
    assert good["report"]["ok"]
    db = lancedb.connect(str(tmp_path / "lake"))
    acc = db.open_table("accounts_projection").to_arrow().to_pylist()
    assert acc[0]["verification"] == "verified" and acc[0]["run_id"] == "r1"
    pres = {p["brand"]: p for p in db.open_table("brand_presence").to_arrow().to_pylist()}
    assert pres["Billecart-Salmon"]["present"] and pres["Bollinger"]["present"]

    # the outage run: every external fetch returns 0
    bad = _project_and_persist({**base, "run_id": "r2", "facts": _facts("r2", 0, False)})
    assert bad["unreachable_accounts"] == [acc[0]["account_id"]]
    assert len(bad["unreachable_pairs"]) == 2
    a = bad["accounts"][acc[0]["account_id"]]
    assert a["verification"] == "to_confirm" and "unreachable" in a["verification_method"]
    assert bad["report"]["kept_last_good"] == {"accounts": 1, "brand_presence": 2}
    acc2 = db.open_table("accounts_projection").to_arrow().to_pylist()
    assert len(acc2) == 1 and acc2[0]["verification"] == "verified" and acc2[0]["run_id"] == "r1"
    pres2 = {p["brand"]: p for p in db.open_table("brand_presence").to_arrow().to_pylist()}
    assert pres2["Billecart-Salmon"]["present"] and not pres2["Billecart-Salmon"]["stale"]
    assert pres2["Bollinger"]["present"] and pres2["Bollinger"]["run_id"] == "r1"

    # the report says what happened
    rep = G.report({**bad, "registry": [{"source_id": "bbr"}]})["report"]
    assert rep["external_information"] is False and rep["degraded"] is True
    assert rep["sources_unreachable"] == {"bbr": ["0"]} and rep["sources_reached"] == []


@pytest.mark.req("FR7")
def test_a_reached_source_with_no_match_still_reads_as_no_match(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "LAKEHOUSE", str(tmp_path / "lake"))
    base = {"tenant": "billecart", "market": "UK", "registry": [], "problems": []}
    st = _project_and_persist({**base, "run_id": "r1", "facts": _facts("r1", 200, False)})
    a = next(iter(st["accounts"].values()))
    assert a["verification"] == "to_confirm" and a["verification_method"] == "client input; external sources searched, no match"
    assert st["unreachable_accounts"] == [] and st["unreachable_pairs"] == []
    rep = G.report(st)["report"]
    assert rep["external_information"] is True and rep["degraded"] is False


@pytest.mark.req("FR7")
def test_a_partial_outage_is_degraded_not_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "LAKEHOUSE", str(tmp_path / "lake"))
    base = {"tenant": "billecart", "market": "UK", "registry": [], "problems": []}
    fs = _facts("r1", 200, True)
    fs[-1]["http_status"] = 429; fs[-1]["matched"] = False   # Bollinger throttled, Billecart reached
    st = _project_and_persist({**base, "run_id": "r1", "facts": fs})
    a = next(iter(st["accounts"].values()))
    assert a["verification"] == "verified"
    assert len(st["unreachable_pairs"]) == 1 and st["unreachable_accounts"] == []
    rep = G.report(st)["report"]
    assert rep["external_information"] is True and rep["degraded"] is True and rep["sources_unreachable"] == {"bbr": ["429"]}
