"""The CXO brief graph (documents/DESIGN_cxo_brief_20260915.md).

START -> load_inputs -> metrics -> gate_data_run -> plan_research -> research_one x N
      -> research_pack -> compose_claims -> gate_grounding -> gate_copy -> gate_business_case
      -> theme -> gate_theme -> render -> gate_layout (refine loop, budget 5)
      -> gate_idempotent -> persist -> report -> END

Every gate fails closed: the run ends with report.ok = false and exit code 2, and the
manifest is not updated. Same inputs and same measured figures give a byte identical PDF
and write no new rows.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib
import re
from operator import add
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from . import claims as CL
from . import metrics as M
from . import questions as Q
from . import render as R
from . import research as RS
from . import theme as TH
from . import verify as V

GRAPH_VERSION = "0.1.0"
HERE = pathlib.Path(__file__).resolve().parent
POC = HERE.parent
REPO = POC.parent
OUT = pathlib.Path(os.environ.get("BILLECART_BRIEF_OUT", REPO / "out"))
DOCS = pathlib.Path(os.environ.get("BILLECART_BRIEF_DOCS", REPO / "documents"))
LOGS = pathlib.Path(os.environ.get("BILLECART_BRIEF_LOGS", REPO / "logs"))
THEME_CSS = pathlib.Path(os.environ.get("BILLECART_THEME_CSS", REPO / "theme" / "source" / "champagne-billecart.fr_style.css"))
REFINE_BUDGET = 5
TOP_K = 12


def _merge_dict(a: dict, b: dict) -> dict:
    return {**(a or {}), **(b or {})}


def _merge_evidence(a: list[dict], b: list[dict]) -> list[dict]:
    out = {e["evidence_id"]: e for e in (a or [])}
    for e in (b or []):
        out[e["evidence_id"]] = e
    return list(out.values())


class BriefState(TypedDict, total=False):
    market: str
    run_id: str
    as_of: str
    inputs_sha: str
    metrics: dict
    metrics_sha: str
    questions: list[dict]
    evidence: Annotated[list[dict], _merge_evidence]
    embed_info: Annotated[dict, _merge_dict]
    claims: list[dict]
    theme: dict
    css: str
    scale: float
    refine_left: int
    html: str
    pdf_path: str
    pdf_sha256: str
    pages: int
    anchors: dict
    fonts_embedded: list[str]
    gates: Annotated[dict, _merge_dict]
    problems: Annotated[list[dict], add]
    report: dict


def _sha_files(paths: list[pathlib.Path]) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


# ---------------------------------------------------------------- nodes

def renderer_fingerprint() -> str:
    """WeasyPrint and Pango versions: the same inputs render byte identical only inside one
    renderer, so the fingerprint is part of inputs_sha and a different environment gets its
    own manifest key instead of a false idempotency failure."""
    import weasyprint
    try:
        from weasyprint.text.ffi import pango
        v = int(pango.pango_version())            # encoded major * 10000 + minor * 100 + micro
        pv = f"{v // 10000}.{(v // 100) % 100}.{v % 100}"
    except Exception:
        pv = "unknown"
    return f"weasyprint {weasyprint.__version__}; pango {pv}"


def load_inputs(state: BriefState) -> dict:
    files = [HERE / "claims.py", HERE / "questions.py", HERE / "render.py", HERE / "verify.py", HERE / "theme.py",
             HERE / "external_sources.json", HERE / "templates" / "brief.css", THEME_CSS] + sorted((HERE / "fonts").glob("*.ttf")) \
        + sorted((HERE / "mockup").glob("*.png")) + [HERE / "mockup" / "CAPTURE_RECORD.json"]
    h = hashlib.sha256((GRAPH_VERSION + renderer_fingerprint() + _sha_files(files)).encode()).hexdigest()
    return {"inputs_sha": h, "questions": Q.QUESTIONS, "scale": 1.0, "refine_left": REFINE_BUDGET, "gates": {}, "problems": []}


def metrics(state: BriefState) -> dict:
    m = M.compute(state["market"])
    return {"metrics": m, "metrics_sha": m["metrics_sha"], "as_of": m["as_of_date"]}


def gate_data_run(state: BriefState) -> dict:
    m = state["metrics"]
    findings = []
    if not m["as_of_run"]:
        findings.append({"claim_id": "metrics", "problem": "no ingest run reached an external source; refusing to render from nothing"})
    if m["sources_reached_n"] == 0:
        findings.append({"claim_id": "metrics", "problem": "the data run reached zero external sources"})
    return {"gates": {"data_run": {"ok": not findings, "findings": findings}}}


def plan_research(state: BriefState):
    vecs, info = RS.query_vectors(state["questions"], Q.INSTRUCTION)
    return [Send("research_one", {"question": q, "vector": vecs[q["question_id"]].tolist(), "as_of": state["as_of"],
                                   "run_id": state["run_id"], "embed_info": info}) for q in state["questions"]]


def research_one(payload: dict) -> dict:
    import numpy as np
    q = payload["question"]
    hits = RS.search(np.asarray(payload["vector"], np.float32), TOP_K)
    rows = []
    for h in hits:
        rows.append({"evidence_id": hashlib.sha256(f"{q['question_id']}|{h['embed_id']}".encode()).hexdigest()[:32],
                     "question_id": q["question_id"], "page": q["page"], "rank": h["rank"], "score": h["score"],
                     "embed_id": h["embed_id"], "source_table": h["source_table"], "source_id": h["source_id"],
                     "locator": h["locator"], "occurred_at": h["occurred_at"], "text": h["text"],
                     "text_sha256": h["text_sha256"], "as_of": payload["as_of"], "run_id": payload["run_id"]})
    return {"evidence": rows, "embed_info": payload["embed_info"]}


def research_pack(state: BriefState) -> dict:
    ev = sorted(state["evidence"], key=lambda e: (e["question_id"], e["rank"]))
    by_q = {}
    for e in ev:
        by_q.setdefault(e["question_id"], []).append(e)
    L = [f"# Research pack, CXO brief, data date {state['as_of']}", "",
         f"{len(state['questions'])} questions, {len(ev)} evidence rows, top {TOP_K} by cosine over the primary sources only "
         f"(the three artifacts, the two later decks, the client mails, the merchant facts). Prior documents of this repo are "
         f"excluded by construction. Query vectors: {json.dumps(state.get('embed_info', {}))}.", ""]
    for q in state["questions"]:
        L += [f"## {q['question_id']} ({q['page']}): {q['question']}", f"Purpose: {q['purpose']}", ""]
        for e in by_q.get(q["question_id"], []):
            snippet = re.sub(r"\s+", " ", e["text"])[:300]
            L.append(f"- {e['score']:.3f}  `{e['embed_id']}`  {e['locator']}  {snippet}")
        L.append("")
    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / f"RESEARCH_cxo_{state['as_of']}.md").write_text("\n".join(L), "utf-8")
    return {"evidence": ev}


def _fill(text: str, m: dict) -> str:
    def fmt(k):
        v = m.get(k)
        if isinstance(v, float):
            return f"{v:,.2f}".rstrip("0").rstrip(".") if v != int(v) else f"{int(v):,}"
        if isinstance(v, int):
            return f"{v:,}"
        return str(v)
    return re.sub(r"\{(\w+)\}", lambda mm: fmt(mm.group(1)), text)


def compose_claims(state: BriefState) -> dict:
    m = state["metrics"]
    out = []
    for c in CL.CLAIMS:
        d = dict(c)
        d["text_rendered"] = _fill(c["text"], m) if c["kind"] != "quote" else c["text"]
        if c.get("label"):
            d["label"] = _fill(c["label"], m)
        if c.get("cells_template"):
            d["cells"] = [_fill(x, m) for x in c["cells_template"]]
        out.append(d)
    return {"claims": out}


def _texts_for(claims: list[dict]) -> dict[str, str]:
    import lancedb
    ids = sorted({r for c in claims for r in (c.get("evidence") or []) if ":" in r and not r.startswith("public:")})
    if not ids:
        return {}
    t = lancedb.connect(RS.LAKEHOUSE).open_table("embeddings")
    rows = t.search().select(["embed_id", "text"]).where("embed_id IN (" + ",".join(f"'{i}'" for i in ids) + ")").limit(len(ids) + 5).to_list()
    return {r["embed_id"]: r["text"] for r in rows}


def gate_grounding(state: BriefState) -> dict:
    public = json.loads((HERE / "external_sources.json").read_text("utf-8"))["sources"]
    findings = V.grounding(state["claims"], _texts_for(state["claims"]), state["metrics"], public)
    return {"gates": {"grounding": {"ok": not findings, "findings": findings}}}


def _rendered_texts(state: BriefState) -> list[dict]:
    rows = [{"claim_id": c["claim_id"], "kind": c["kind"], "page": c["page"], "slot": c.get("slot"),
             "text": c["text_rendered"] + " " + (c.get("label") or "") + " " + (c.get("tag") or "")} for c in state["claims"]]
    for p in CL.PAGES:
        rows.append({"claim_id": f"static:{p['page']}", "kind": "static", "page": p["page"], "text": p["title"] + " " + p["kicker"]})
    return rows


def gate_copy(state: BriefState) -> dict:
    findings = V.copy_rules(_rendered_texts(state))
    order = [p["page"] for p in CL.PAGES]
    if order != ["data", "information", "business_case", "value", "mockup"]:
        findings.append({"claim_id": "pages", "problem": f"page order is {order}"})
    return {"gates": {"copy": {"ok": not findings, "findings": findings}}}


def gate_business_case(state: BriefState) -> dict:
    findings = V.business_case(_rendered_texts(state))
    return {"gates": {"business_case": {"ok": not findings, "findings": findings}}}


def mockup(state: BriefState) -> dict:
    """The tool page's screenshots: a pinned capture of the running pilot (poc/brief/capture.py on
    the host, on the iGPU). The graph never draws a mock-up; it refuses a missing, altered, CPU
    rendered or stale capture."""
    rec_path = HERE / "mockup" / "CAPTURE_RECORD.json"
    findings = []
    if not rec_path.exists():
        return {"gates": {"mockup": {"ok": False, "findings": [{"claim_id": "mockup", "problem": "no capture record; run poc/brief/capture.py on the host"}]}}}
    rec = json.loads(rec_path.read_text("utf-8"))
    for name, digest in rec.get("files", {}).items():
        f = HERE / "mockup" / name
        if not f.exists():
            findings.append({"claim_id": "mockup", "problem": f"capture file {name} missing"})
        elif hashlib.sha256(f.read_bytes()).hexdigest() != digest:
            findings.append({"claim_id": "mockup", "problem": f"capture file {name} does not match its record"})
    if "SwiftShader" in rec.get("renderer", "") or not rec.get("renderer"):
        findings.append({"claim_id": "mockup", "problem": f"capture rendered on {rec.get('renderer')!r}, not a GPU"})
    if not rec.get("url", "").startswith("https://") or "8447" not in rec.get("url", ""):
        findings.append({"claim_id": "mockup", "problem": f"capture url {rec.get('url')!r} is not the pilot"})
    if rec.get("ingest_run_id") != state["metrics"]["as_of_run"]:
        findings.append({"claim_id": "mockup", "problem": f"capture shows ingest run {rec.get('ingest_run_id')!r}, the data date is {state['metrics']['as_of_run']!r}: re-capture"})
    cap = rec.get("captured_at", "")
    try:
        d = dt.date.fromisoformat(cap[:10])
        cap_text = f"{d.day} {d.strftime('%B %Y')}"
    except ValueError:
        cap_text = cap
    m = {**state["metrics"], "capture_text": cap_text, "capture_renderer": rec.get("renderer", ""),
         "cards_on_screen": rec.get("cards_on_screen", 0)}
    return {"metrics": m, "gates": {"mockup": {"ok": not findings, "findings": findings, "renderer": rec.get("renderer")}}}


def theme(state: BriefState) -> dict:
    th = TH.extract(THEME_CSS)
    return {"theme": th, "css": R.css_text(th, state["scale"])}


def gate_theme(state: BriefState) -> dict:
    findings = V.theme_gate(state["theme"], state["css"])
    return {"gates": {"theme": {"ok": not findings, "findings": findings}}}


def render(state: BriefState) -> dict:
    css = R.css_text(state["theme"], state["scale"])
    footer = "Sources: the house's deck and mails, Bartholdi Labs' debrief call of 3 September 2026, public figures named on the page."
    html = R.build_html(CL.PAGES, state["claims"], state["theme"], state["scale"], state["as_of"], footer)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"brief_{state['market']}.pdf"
    pdf, pages, anchors, embedded = R.to_pdf(html, css, path)
    (OUT / f"brief_{state['market']}.html").write_text(html.replace("</head>", f"<style>{css}</style></head>"), "utf-8")
    return {"css": css, "html": html, "pdf_path": str(path), "pdf_sha256": R.sha(pdf), "pages": pages, "anchors": anchors,
            "fonts_embedded": embedded}


def gate_layout(state: BriefState) -> dict:
    findings = []
    n = len(CL.PAGES)
    if state["pages"] != n:
        findings.append({"claim_id": "layout", "problem": f"{state['pages']} pages rendered, {n} required (scale {state['scale']:.3f})"})
    for i, p in enumerate(CL.PAGES, start=1):
        if state["anchors"].get(f"sec-{p['page']}") != i:
            findings.append({"claim_id": "layout", "problem": f"section {p['page']} starts on page {state['anchors'].get('sec-' + p['page'])}, expected {i}"})
    findings += V.fonts_gate(state["theme"], state.get("fonts_embedded", []))
    return {"gates": {"layout": {"ok": not findings, "findings": findings, "fonts_embedded": state.get("fonts_embedded", [])}}}


def refine_layout(state: BriefState) -> dict:
    return {"scale": round(state["scale"] * 0.96, 4), "refine_left": state["refine_left"] - 1,
            "problems": [{"node": "refine_layout", "problem": f"overflow at scale {state['scale']:.3f}; retrying at {state['scale'] * 0.96:.3f}"}]}


def _manifest_path(market: str) -> pathlib.Path:
    return OUT / f"brief_{market}.manifest.json"


def gate_idempotent(state: BriefState) -> dict:
    findings = []
    mp = _manifest_path(state["market"])
    prev = json.loads(mp.read_text("utf-8")) if mp.exists() else None
    same_inputs = bool(prev and prev.get("inputs_sha") == state["inputs_sha"] and prev.get("metrics_sha") == state["metrics_sha"])
    if same_inputs and prev.get("pdf_sha256") != state["pdf_sha256"]:
        findings.append({"claim_id": "idempotent", "problem": "same inputs and figures, different PDF bytes: something non deterministic entered the render"})
    return {"gates": {"idempotent": {"ok": not findings, "findings": findings, "same_as_previous": same_inputs}}}


def persist(state: BriefState) -> dict:
    import lancedb
    import pyarrow as pa
    db = lancedb.connect(RS.LAKEHOUSE)
    names = db.list_tables()
    names = set(names.tables) if hasattr(names, "tables") else set(names)
    stamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()

    def upsert(name, rows, key):
        if not rows:
            return 0
        tbl = pa.Table.from_pylist(rows)
        if name in names:
            db.open_table(name).merge_insert(key).when_matched_update_all().when_not_matched_insert_all().execute(tbl)
        else:
            db.create_table(name, tbl)
        return len(rows)

    ev_rows = [{k: e[k] for k in ("evidence_id", "question_id", "page", "rank", "score", "embed_id", "source_table",
                                  "source_id", "locator", "text_sha256", "as_of", "run_id")} for e in state["evidence"]]
    cl_rows = [{"claim_id": c["claim_id"], "page": c["page"], "slot": c.get("slot") or "", "order": int(c["order"]),
                "kind": c["kind"], "text_rendered": c["text_rendered"], "evidence": json.dumps(c.get("evidence") or []),
                "support": json.dumps(c.get("support") or []), "tag": c.get("tag") or "", "label": c.get("label") or "",
                "verified": True, "as_of": state["as_of"], "inputs_sha": state["inputs_sha"], "run_id": state["run_id"]}
               for c in state["claims"]]
    key = hashlib.sha256(f"{state['inputs_sha']}|{state['metrics_sha']}".encode()).hexdigest()
    prev = None
    if "cxo_brief_runs" in names:
        rows = db.open_table("cxo_brief_runs").search().select(["brief_key", "first_run_id", "run_count"]).where(f"brief_key = '{key}'").limit(1).to_list()
        prev = rows[0] if rows else None
    run_row = {"brief_key": key, "market": state["market"], "as_of": state["as_of"], "inputs_sha": state["inputs_sha"],
               "metrics_sha": state["metrics_sha"], "pdf_sha256": state["pdf_sha256"], "pdf_path": state["pdf_path"],
               "pages": int(state["pages"]), "scale": float(state["scale"]), "gates": json.dumps(state["gates"]),
               "graph_version": GRAPH_VERSION, "first_run_id": prev["first_run_id"] if prev else state["run_id"],
               "last_run_id": state["run_id"], "run_count": int(prev["run_count"]) + 1 if prev else 1, "written_at": stamp}
    n_ev = upsert("research_evidence", ev_rows, "evidence_id")
    n_cl = upsert("cxo_brief_claims", cl_rows, "claim_id")
    upsert("cxo_brief_runs", [run_row], "brief_key")
    manifest = {k: run_row[k] for k in ("brief_key", "market", "as_of", "inputs_sha", "metrics_sha", "pdf_sha256", "pdf_path",
                                        "pages", "scale", "graph_version", "first_run_id", "last_run_id", "run_count")}
    manifest["theme"] = {"palette": state["theme"]["palette"], "fonts": {k: {kk: v[kk] for kk in ("family", "substitute_for")}
                                                                          for k, v in state["theme"]["fonts"].items()},
                         "source_sha256": state["theme"]["source_sha256"]}
    _manifest_path(state["market"]).write_text(json.dumps(manifest, indent=2), "utf-8")
    (OUT / f"brief_{state['market']}.theme.json").write_text(json.dumps(state["theme"], indent=2), "utf-8")
    return {"report": {"persisted": {"research_evidence": n_ev, "cxo_brief_claims": n_cl, "cxo_brief_runs": 1},
                       "run_count": run_row["run_count"], "brief_key": key}}


def report(state: BriefState) -> dict:
    ok = all(g.get("ok") for g in state["gates"].values()) and bool(state.get("pdf_sha256"))
    rep = {**state.get("report", {}), "ok": ok, "run_id": state["run_id"], "market": state["market"], "as_of": state.get("as_of"),
           "graph_version": GRAPH_VERSION, "renderer": renderer_fingerprint(), "inputs_sha": state.get("inputs_sha"), "metrics_sha": state.get("metrics_sha"),
           "pdf_path": state.get("pdf_path"), "pdf_sha256": state.get("pdf_sha256"), "pages": state.get("pages"),
           "fonts_embedded": state.get("fonts_embedded"),
           "scale": state.get("scale"), "gates": state["gates"], "embed_info": state.get("embed_info"),
           "evidence_rows": len(state.get("evidence", [])), "claims": len(state.get("claims", [])),
           "problems": state.get("problems", []), "finished_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()}
    LOGS.mkdir(parents=True, exist_ok=True)
    (LOGS / f"brief_{state['run_id']}.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False), "utf-8")
    return {"report": rep}


# ---------------------------------------------------------------- topology

def _after(gate: str, nxt: str):
    def route(state: BriefState) -> str:
        return nxt if state["gates"].get(gate, {}).get("ok") else "report"
    return route


def _after_layout(state: BriefState) -> str:
    if state["gates"]["layout"]["ok"]:
        return "gate_idempotent"
    if state["refine_left"] > 0:
        return "refine_layout"
    return "report"


def build_graph():
    g = StateGraph(BriefState)
    for name, fn in (("load_inputs", load_inputs), ("metrics", metrics), ("mockup", mockup), ("gate_data_run", gate_data_run),
                     ("research_one", research_one), ("research_pack", research_pack), ("compose_claims", compose_claims),
                     ("gate_grounding", gate_grounding), ("gate_copy", gate_copy), ("gate_business_case", gate_business_case),
                     ("theme", theme), ("gate_theme", gate_theme), ("render", render), ("gate_layout", gate_layout),
                     ("refine_layout", refine_layout), ("gate_idempotent", gate_idempotent), ("persist", persist),
                     ("report", report)):
        g.add_node(name, fn)
    g.add_edge(START, "load_inputs")
    g.add_edge("load_inputs", "metrics")
    g.add_edge("metrics", "mockup")
    g.add_conditional_edges("mockup", _after("mockup", "gate_data_run"), {"gate_data_run": "gate_data_run", "report": "report"})
    # the fan-out: plan_research returns one Send per question, or the report node on a failed gate
    g.add_conditional_edges("gate_data_run", lambda s: plan_research(s) if s["gates"]["data_run"]["ok"] else "report", ["research_one", "report"])
    g.add_edge("research_one", "research_pack")
    g.add_edge("research_pack", "compose_claims")
    g.add_edge("compose_claims", "gate_grounding")
    g.add_conditional_edges("gate_grounding", _after("grounding", "gate_copy"), {"gate_copy": "gate_copy", "report": "report"})
    g.add_conditional_edges("gate_copy", _after("copy", "gate_business_case"), {"gate_business_case": "gate_business_case", "report": "report"})
    g.add_conditional_edges("gate_business_case", _after("business_case", "theme"), {"theme": "theme", "report": "report"})
    g.add_edge("theme", "gate_theme")
    g.add_conditional_edges("gate_theme", _after("theme", "render"), {"render": "render", "report": "report"})
    g.add_edge("render", "gate_layout")
    g.add_conditional_edges("gate_layout", _after_layout, {"gate_idempotent": "gate_idempotent", "refine_layout": "refine_layout", "report": "report"})
    g.add_edge("refine_layout", "render")
    g.add_conditional_edges("gate_idempotent", _after("idempotent", "persist"), {"persist": "persist", "report": "report"})
    g.add_edge("persist", "report")
    g.add_edge("report", END)
    return g.compile()


def run(market: str = "UK") -> dict:
    run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    final = build_graph().invoke({"market": market, "run_id": run_id}, config={"recursion_limit": 80})
    return final["report"]
