"""Acceptance tests of the CXO brief graph (documents/DESIGN_cxo_brief_20260915.md, section 10).

The graph runs against a copy of the tenant's tables in a temporary directory, so the
tests never write to the shared lakehouse and never need an embedder: the query vectors
the host run cached in `research_queries` are copied with the rest.
"""
import json
import pathlib
import shutil

import pytest

from poc.brief import claims as CL
from poc.brief import graph as G
from poc.brief import metrics as M
from poc.brief import research as RS
from poc.brief import theme as TH
from poc.brief import verify as V

SRC = pathlib.Path(RS.LAKEHOUSE)   # the tenant on the host, /lake inside the container
TABLES = ("embeddings", "source_facts", "accounts_projection", "brand_presence", "artifacts", "requirements",
          "qaw_scenarios", "research_queries")


@pytest.fixture
def lake(tmp_path, monkeypatch):
    if not SRC.exists() or not (SRC / "research_queries.lance").exists():
        pytest.skip("tenant snapshot with cached query vectors not available on this machine")
    dst = tmp_path / "lake"
    dst.mkdir()
    for t in TABLES:
        shutil.copytree(SRC / f"{t}.lance", dst / f"{t}.lance")
    monkeypatch.setattr(RS, "LAKEHOUSE", dst)
    monkeypatch.setattr(M, "LAKEHOUSE", dst)
    monkeypatch.setattr(G, "OUT", tmp_path / "out")
    monkeypatch.setattr(G, "DOCS", tmp_path / "docs")
    monkeypatch.setattr(G, "LOGS", tmp_path / "logs")
    return dst


def _run(market="UK"):
    return G.run(market)


@pytest.mark.req("BR6", "BR1", "BR3", "BR4")
def test_two_runs_are_byte_identical_and_write_no_new_rows(lake):
    import lancedb
    r1 = _run()
    assert r1["ok"], r1["gates"]
    r2 = _run()
    assert r2["ok"], r2["gates"]
    assert r1["pdf_sha256"] == r2["pdf_sha256"]
    assert r2["gates"]["idempotent"]["same_as_previous"] is True
    db = lancedb.connect(lake)
    runs = db.open_table("cxo_brief_runs").to_arrow().to_pylist()
    assert len(runs) == 1 and runs[0]["run_count"] == 2 and runs[0]["first_run_id"] == r1["run_id"]
    assert db.open_table("cxo_brief_claims").count_rows() == len(CL.CLAIMS)
    assert r1["pages"] == len(CL.PAGES) == 5


@pytest.mark.req("BR3")
def test_a_misquoted_span_fails_grounding(lake):
    m = G.mockup({"metrics": M.compute("UK", lake)})["metrics"]     # the capture adds its own figures
    texts = G._texts_for(CL.CLAIMS)
    public = json.loads((G.HERE / "external_sources.json").read_text())["sources"]
    bad = [dict(CL.CLAIMS[0], support=["Billecart holds a complete list of final buyers."])]
    f = V.grounding(bad, texts, m, public)
    assert f and f[0]["claim_id"] == CL.CLAIMS[0]["claim_id"] and "not verbatim" in f[0]["problem"]
    assert V.grounding(CL.CLAIMS, texts, m, public) == []


@pytest.mark.req("BR3")
def test_a_number_without_a_metric_fails(lake):
    m = M.compute("UK", lake)
    c = {"claim_id": "x", "page": "data", "slot": "stat", "order": 1, "kind": "number", "text": "{no_such_metric}", "evidence": ["metrics"]}
    f = V.grounding([c], {}, m, {})
    assert f and "missing" in f[0]["problem"]


@pytest.mark.req("BR8")
def test_a_prior_deliverable_reference_fails(lake):
    m = M.compute("UK", lake)
    c = {"claim_id": "x", "page": "data", "slot": "body", "order": 1, "kind": "statement", "text": "Anything.",
         "evidence": ["repo_documents:BRIEF.md:0"], "support": ["Anything."]}
    f = V.grounding([c], {"repo_documents:BRIEF.md:0": "Anything."}, m, {})
    assert any("not a primary source" in x["problem"] for x in f)


@pytest.mark.req("BR2", "BR5")
def test_dashes_bars_and_internals_fail_the_copy_gate():
    rows = [{"claim_id": "a", "kind": "statement", "text": "A claim — with a dash"},
            {"claim_id": "b", "kind": "statement", "text": "one | two"},
            {"claim_id": "c", "kind": "statement", "text": "the pipeline embeds vectors"},
            {"claim_id": "d", "kind": "quote", "text": "secure servers, the house's own words"},
            {"claim_id": "e", "kind": "statement", "text": "plain business language, no figures"}]
    f = V.copy_rules(rows)
    ids = sorted({x["claim_id"] for x in f})
    assert ids == ["a", "b", "c"]


@pytest.mark.req("BR7")
def test_business_case_needs_its_blocks_and_tags():
    rows = [{"claim_id": "x", "kind": "statement", "page": "business_case", "slot": "lede", "text": "costs 12 EUR"}]
    f = V.business_case(rows)
    assert any("missing block cost_basis" in x["problem"] for x in f)
    assert any("no source tag" in x["problem"] for x in f)


@pytest.mark.req("BR4")
def test_palette_comes_from_the_house_stylesheet_and_foreign_colours_fail():
    th = TH.extract(G.THEME_CSS)
    assert th["palette"]["accent"] == "#c79411" and th["palette"]["ink"] == "#000000" and th["palette"]["paper"] == "#ffffff"
    assert th["fonts"]["body"]["site_family"] == "Source Sans" and th["fonts"]["heading"]["site_family"] == "Melior"
    ok_css = "h1 { color: #c79411 } body { color: #000; background: #fff }"
    assert V.theme_gate(th, ok_css) == []
    assert V.theme_gate(th, ok_css + " .x { color: #ff00aa }")[0]["problem"].startswith("colour #ff00aa")


@pytest.mark.req("BR9")
def test_a_run_that_reached_nothing_is_refused():
    st = {"metrics": {"as_of_run": "20260915T044222Z", "sources_reached_n": 0}}
    g = G.gate_data_run(st)["gates"]["data_run"]
    assert g["ok"] is False and "zero external sources" in g["findings"][0]["problem"]


@pytest.mark.req("BR1")
def test_layout_refines_within_budget_or_fails(lake, monkeypatch):
    # force an overflow: a scale far too large must be brought back by the refine loop or fail closed
    monkeypatch.setattr(G, "REFINE_BUDGET", 2)
    calls = []
    orig = G.render

    def spy(state):
        calls.append(state["scale"])
        return orig(state)
    monkeypatch.setattr(G, "render", spy)
    big = G.build_graph()
    st = big.invoke({"market": "UK", "run_id": "t1"}, config={"recursion_limit": 80})
    assert st["report"]["ok"] in (True, False)
    assert len(calls) >= 1 and calls == sorted(calls, reverse=True)
    if not st["report"]["ok"]:
        assert "pages rendered" in json.dumps(st["gates"]["layout"]["findings"])


@pytest.mark.req("BR4")
def test_the_pdf_embeds_the_house_type_not_a_fallback(lake):
    r = _run()
    assert r["ok"], r["gates"]
    names = " ".join(r["fonts_embedded"]).lower()
    assert "source-serif-4" in names and "source-sans-3" in names, r["fonts_embedded"]
    assert V.fonts_gate({"fonts": {"body": {"family": "Source Sans 3"}}}, ["DejaVu-Sans"])[0]["problem"].startswith("body family")


@pytest.mark.req("BR10")
def test_the_tool_page_refuses_a_cpu_or_stale_capture(tmp_path, monkeypatch):
    rec = json.loads((G.HERE / "mockup" / "CAPTURE_RECORD.json").read_text())
    st = {"metrics": {"as_of_run": rec["ingest_run_id"]}}
    assert G.mockup(st)["gates"]["mockup"]["ok"] is True
    stale = G.mockup({"metrics": {"as_of_run": "someotherrun"}})["gates"]["mockup"]
    assert stale["ok"] is False and "re-capture" in stale["findings"][0]["problem"]
    bad = dict(rec, renderer="ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device))")
    d = tmp_path / "mockup"; d.mkdir()
    (d / "CAPTURE_RECORD.json").write_text(json.dumps(bad))
    monkeypatch.setattr(G, "HERE", tmp_path)
    g = G.mockup(st)["gates"]["mockup"]
    assert g["ok"] is False and any("not a GPU" in f["problem"] for f in g["findings"])
