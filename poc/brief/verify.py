"""The gates of the brief (design 5.3 to 5.5, 5.8). Pure functions returning findings.

A finding is {"claim_id": ..., "problem": ...}; an empty list means the gate passes.
"""
from __future__ import annotations

import re
import unicodedata

PRIMARY_TABLES = ("artifacts", "mail_attachments", "conversations", "source_facts")
CONCEPT_PAGES = {("mail_attachments", "att:c0f8c6cfd46b1a3e5cdaaffb"): range(11, 15)}   # chunk_ix 11..14 = pages 12..15
TAGS = ("[call]", "[deck]", "[measured]", "[public]", "[assumption]", "[mail]")
TAG_RE = re.compile(r"\[(call|deck|measured|public|assumption|mail)\b")
INTERNALS = ("embedding", "vector", "index", "pipeline", "gpu", "lakehouse", "langgraph", "database",
             "table", "schema", "container", "server", "api", "json", "docker", "ingest", "parser")
NUMBER_WORDS = {"a thousand": "1000", "one thousand": "1000", "thousand": "1000", "a hundred": "100", "hundred": "100",
                "ten": "10", "nine": "9", "three": "3", "four": "4", "five": "5", "six": "6", "twelve": "12", "ninety": "90",
                "mille": "1000", "cent": "100", "quatre-vingt-dix": "90", "quinze": "15", "dix": "10", "neuf": "9", "huit": "8",
                "sept": "7", "six": "6", "cinq": "5", "quatre": "4", "trois": "3", "deux": "2"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("\xa0", " ")
    s = s.replace("—", " ").replace("–", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def numbers(s: str) -> set[str]:
    t = norm(s)
    for w, d in NUMBER_WORDS.items():
        t = re.sub(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", d, t)
    t = re.sub(r"(?<=\d)[,  ](?=\d{3}\b)", "", t)
    return {n.lstrip("0") or "0" for n in re.findall(r"\d+(?:\.\d+)?", t)}


def _ref_table(ref: str) -> str:
    return ref.split(":", 1)[0]


def _concept_ref(ref: str) -> bool:
    parts = ref.split(":")
    if parts[0] != "mail_attachments" or len(parts) < 4:
        return False
    key = (parts[0], ":".join(parts[1:3]))
    try:
        return int(parts[3]) in CONCEPT_PAGES.get(key, range(0))
    except ValueError:
        return False


def grounding(claims: list[dict], texts: dict[str, str], metrics: dict, public: dict) -> list[dict]:
    out = []
    for c in claims:
        cid = c["claim_id"]
        refs = list(c.get("evidence") or [])
        supports = c.get("support") or []
        if isinstance(supports, str):
            supports = [supports]
        kind = c["kind"]
        for r in refs:
            if r.startswith("public:"):
                if r[7:] not in public:
                    out.append({"claim_id": cid, "problem": f"unknown public source {r}"})
            elif r == "metrics":
                continue
            elif _ref_table(r) not in PRIMARY_TABLES:
                out.append({"claim_id": cid, "problem": f"reference {r} is not a primary source"})
            elif r not in texts:
                out.append({"claim_id": cid, "problem": f"reference {r} not found in the evidence store"})
        pool = " ".join(norm(texts.get(r, "")) for r in refs if r in texts)
        for r in refs:
            if r.startswith("public:") and r[7:] in public:
                src = public[r[7:]]
                pool += " " + " ".join(norm(q) for q in ([src.get("quote", "")] + list(src.get("quotes", []))))
        if kind == "quote":
            if not refs or norm(c["text"]) not in pool:
                out.append({"claim_id": cid, "problem": "quote is not a verbatim span of its evidence"})
        elif kind == "number":
            keys = re.findall(r"\{(\w+)\}", c["text"])
            if not keys:
                out.append({"claim_id": cid, "problem": "number claim has no {metric} placeholder"})
            for k in keys:
                if k not in metrics or metrics[k] in (None, ""):
                    out.append({"claim_id": cid, "problem": f"metric {k} missing"})
        elif kind == "computed":
            keys = re.findall(r"\{(\w+)\}", c["text"])
            for k in keys:
                if k not in metrics:
                    out.append({"claim_id": cid, "problem": f"metric {k} missing"})
        elif kind == "statement":
            if not refs:
                out.append({"claim_id": cid, "problem": "statement without evidence"})
            if not supports:
                out.append({"claim_id": cid, "problem": "statement without a verbatim support span"})
            for sp in supports:
                if norm(sp) not in pool:
                    out.append({"claim_id": cid, "problem": f"support span not verbatim in evidence: {sp[:60]!r}"})
            allowed = set()
            for sp in supports:
                allowed |= numbers(sp)
            for k in re.findall(r"\{(\w+)\}", c["text"]):
                if k in metrics:
                    allowed |= numbers(str(metrics[k]))
                else:
                    out.append({"claim_id": cid, "problem": f"metric {k} missing"})
            text_wo_placeholders = re.sub(r"\{\w+\}", "", c["text"])
            stray = numbers(text_wo_placeholders) - allowed
            if stray:
                out.append({"claim_id": cid, "problem": f"number(s) {sorted(stray)} not in the support span"})
        else:
            out.append({"claim_id": cid, "problem": f"unknown kind {kind}"})
        if any(_concept_ref(r) for r in refs):
            if c.get("label") != "concept" or not re.search(r"\b(concept|explored)\b", c["text"], re.I):
                out.append({"claim_id": cid, "problem": "cites the 'explored, not built' note without the concept label and wording"})
    return out


def copy_rules(rendered: list[dict]) -> list[dict]:
    """rendered: [{claim_id, kind, text}] after placeholders are filled; plus headings as claim_id 'static:*'."""
    out = []
    for r in rendered:
        t = r["text"]
        if "—" in t or "–" in t:
            out.append({"claim_id": r["claim_id"], "problem": "em or en dash in rendered text"})
        if "|" in t:
            out.append({"claim_id": r["claim_id"], "problem": "vertical bar in rendered text"})
        if r.get("kind") == "quote":
            continue
        low = " " + re.sub(r"[^a-z0-9 ]", " ", t.lower()) + " "
        hits = [w for w in INTERNALS if f" {w} " in low or f" {w}s " in low]
        if hits:
            out.append({"claim_id": r["claim_id"], "problem": f"internals vocabulary {hits}"})
    return out


def business_case(rendered: list[dict], required_slots=("lede", "cost_basis", "model", "comparable", "sensitivity", "timeline", "risk")) -> list[dict]:
    out = []
    page = [r for r in rendered if r.get("page") == "business_case"]
    slots = {r.get("slot") for r in page}
    for s in required_slots:
        if s not in slots:
            out.append({"claim_id": "page:business_case", "problem": f"missing block {s}"})
    for r in page:
        if re.search(r"\d", r["text"]) and not TAG_RE.search(r["text"]) and r.get("kind") != "quote":
            out.append({"claim_id": r["claim_id"], "problem": "a figure on the business case page carries no source tag"})
    return out


def theme_gate(theme: dict, css: str) -> list[dict]:
    out = []
    used = {("#" + h.lower() if len(h) == 6 else "#" + "".join(ch * 2 for ch in h.lower()))
            for h in re.findall(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", css)}
    allowed = set(theme["palette"].values())
    for h in sorted(used - allowed):
        out.append({"claim_id": "theme", "problem": f"colour {h} in the render css is not in the house palette"})
    for role, f in theme["fonts"].items():
        if not f.get("files"):
            out.append({"claim_id": "theme", "problem": f"no font files on disk for the {role} family {f.get('family')!r}"})
    return out


def fonts_gate(theme: dict, embedded: list[str]) -> list[dict]:
    """Every family the theme names must be among the fonts embedded in the PDF."""
    def key(s: str) -> str:
        return re.sub(r"[^a-z0-9]", "", s.lower())
    have = [key(e) for e in embedded]
    out = []
    for role, f in theme["fonts"].items():
        fam = key(f.get("family", ""))
        if not fam or not any(h.startswith(fam) for h in have):
            out.append({"claim_id": "fonts", "problem": f"{role} family {f.get('family')!r} is not embedded; the PDF carries {embedded}"})
    return out
