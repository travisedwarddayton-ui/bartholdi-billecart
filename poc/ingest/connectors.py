"""Connectors and parsers for the ingest graph. Deterministic, no model.

A connector turns one SourceSpec and one brand into zero or more Facts. A fact
is what a third party's page said, verbatim, with the url, the time and the
content hash, so it can be re-resolved later (design section 4.2). A parser
never guesses: if it cannot find the brand, `matched` is False and the fact
still exists, because "we looked and found nothing" is evidence too.

Parsers, by name (registry `parser` field):

    client_input      the client's own account list, one fact per row
    shopify_suggest   Shopify's public /search/suggest.json, product titles
    html_brand_links  an HTML search page; product links whose slug carries the brand
    html_text_nodes   a server rendered search page; distinct text nodes naming the brand
    needs_render      disabled: the page needs a browser; recorded, never fetched
    blocked           disabled: bot protected or not public; recorded, never fetched
"""
from __future__ import annotations

import csv
import hashlib
import html as htmllib
import json
import pathlib
import re
import time
import unicodedata
from datetime import datetime, timezone
from urllib.parse import quote

import httpx

POC = pathlib.Path(__file__).resolve().parent.parent
PARSER_VERSION = "0.1.0"
USER_AGENT = "BartholdiLabs-PilotResearch/0.1 (+francois@bartholdi-advisory.com)"
BRANDS = json.loads((POC / "registry" / "brands.json").read_text("utf-8"))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fold(s: str) -> str:
    """Accent fold, lower, collapse whitespace and hyphens, so 'Billecart Salmon' == 'Billecart-Salmon'."""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[\s\-_]+", " ", s.lower()).strip()


def brand_matches(brand: str, text: str) -> bool:
    ft = fold(text)
    return any(fold(a) in ft for a in BRANDS["brands"][brand]["aliases"])


def sha(s: str | bytes) -> str:
    return hashlib.sha256(s if isinstance(s, bytes) else s.encode("utf-8")).hexdigest()


def fact_id(source_id: str, locator: str, brand: str, text_sha: str) -> str:
    return sha(f"{source_id}|{locator}|{brand}|{text_sha}")[:32]


def make_fact(spec: dict, brand: str, locator: str, body_sha: str, snippet: str, matched: bool,
              http_status: int, tenant: str, market: str, run_id: str, parser: str,
              account: dict | None = None, extra: dict | None = None) -> dict:
    hint = account or spec.get("account_hint") or {}
    f = {
        "fact_id": fact_id(spec["source_id"], locator, brand, sha(snippet)),
        "tenant": tenant, "market": market, "run_id": run_id,
        "source_id": spec["source_id"], "source_kind": spec["kind"], "brand": brand,
        "locator": locator, "fetched_at": now_iso(), "http_status": int(http_status),
        "content_sha256": body_sha, "snippet": snippet[:600], "matched": bool(matched),
        "account_name": hint.get("name", ""), "account_type": hint.get("account_type", ""),
        "city": hint.get("city", ""), "region": hint.get("region", ""),
        "address": hint.get("address", ""),
        "parser": parser, "parser_version": PARSER_VERSION,
        "extra": json.dumps(extra or {}, ensure_ascii=False),
    }
    return f


# ---------------------------------------------------------------- fetching
def fetch(url: str, timeout: float = 20.0) -> tuple[int, bytes]:
    """One GET with one retry. Returns (status, body). Never raises for HTTP errors."""
    last = (0, b"")
    for attempt in range(2):
        try:
            with httpx.Client(headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
                              follow_redirects=True, timeout=timeout) as c:
                r = c.get(url)
                return r.status_code, r.content
        except httpx.HTTPError as e:
            last = (0, str(e).encode())
            time.sleep(1.0 * (attempt + 1))
    return last


# ------------------------------------------------------------------ parsers
def parse_client_input(spec: dict, brand: str, ctx: dict) -> list[dict]:
    path = POC / "data" / f"client_input_{ctx['market']}.csv"
    if not path.exists():
        return [], [{"node": "fetch", "source_id": spec["source_id"], "problem": f"missing {path.name}"}]
    facts = []
    with path.open(encoding="utf-8") as fh:
        for n, row in enumerate(csv.DictReader(fh), start=1):
            snippet = f"{row['name']} | {row['client_note']} | {row['client_status']} (deck {row['source_unit']})"
            facts.append(make_fact(
                spec, brand, locator=f"{path.name} row {n}", body_sha=sha(path.read_bytes()),
                snippet=snippet, matched=True, http_status=200, tenant=ctx["tenant"], market=ctx["market"],
                run_id=ctx["run_id"], parser="client_input",
                account={"name": row["name"], "account_type": row["account_type"], "city": row["city"],
                         "region": row["region"], "address": row["address"]},
                extra={"client_status": row["client_status"], "source_unit": row["source_unit"]}))
    return facts, []


def parse_shopify_suggest(spec: dict, brand: str, ctx: dict) -> tuple[list[dict], list[dict]]:
    url = spec["url_template"].format(brand=quote(brand))
    status, body = fetch(url)
    body_sha = sha(body)
    if status != 200:
        return ([make_fact(spec, brand, url, body_sha, f"HTTP {status}", False, status, ctx["tenant"], ctx["market"],
                           ctx["run_id"], "shopify_suggest")],
                [{"node": "fetch", "source_id": spec["source_id"], "brand": brand, "problem": f"HTTP {status} {url}"}])
    try:
        products = json.loads(body.decode("utf-8"))["resources"]["results"]["products"]
    except Exception as e:
        return ([make_fact(spec, brand, url, body_sha, f"unparseable: {e}", False, status, ctx["tenant"], ctx["market"],
                           ctx["run_id"], "shopify_suggest")],
                [{"node": "extract", "source_id": spec["source_id"], "brand": brand, "problem": f"not Shopify JSON: {e}"}])
    hits = [p for p in products if brand_matches(brand, f"{p.get('title','')} {p.get('vendor','')}")]
    titles = [p.get("title", "") for p in hits]
    snippet = "; ".join(titles) if titles else f"0 of {len(products)} suggestions match {brand}"
    return ([make_fact(spec, brand, url, body_sha, snippet, bool(hits), status, ctx["tenant"], ctx["market"],
                       ctx["run_id"], "shopify_suggest",
                       extra={"n_suggestions": len(products), "n_matched": len(hits), "titles": titles[:10],
                              "prices": [p.get("price") for p in hits[:10]]})], [])


def parse_html_brand_links(spec: dict, brand: str, ctx: dict) -> tuple[list[dict], list[dict]]:
    url = spec["url_template"].format(brand=quote(brand))
    status, body = fetch(url, timeout=45.0)
    body_sha = sha(body)
    if status != 200:
        return ([make_fact(spec, brand, url, body_sha, f"HTTP {status}", False, status, ctx["tenant"], ctx["market"],
                           ctx["run_id"], "html_brand_links")],
                [{"node": "fetch", "source_id": spec["source_id"], "brand": brand, "problem": f"HTTP {status} {url}"}])
    text = body.decode("utf-8", "replace")
    slug = BRANDS["brands"][brand]["slug"]
    links = sorted({htmllib.unescape(h) for h in re.findall(r'href="(/[^"]*)"', text) if slug in h.lower()})
    snippet = "; ".join(links[:12]) if links else f"no product link carries the slug {slug}"
    return ([make_fact(spec, brand, url, body_sha, snippet, bool(links), status, ctx["tenant"], ctx["market"],
                       ctx["run_id"], "html_brand_links",
                       extra={"n_links": len(links), "links": links[:40]})], [])


NOT_A_PRODUCT = re.compile(r"results for|results found|^search:|you searched for|can.t find|no results|sorry|did you mean|search for|showing \\d+", re.I)


def parse_html_text_nodes(spec: dict, brand: str, ctx: dict) -> tuple[list[dict], list[dict]]:
    """Server rendered search pages (Berry Bros & Rudd `search?query=`, The Wine Society
    `search-results/?q=`, both found by rendering the page once and reading the route the
    site itself navigates to). The evidence is the set of distinct text nodes that name
    the brand, minus facet links, so the snippet reads as the product names the page shows."""
    url = spec["url_template"].format(brand=quote(brand))
    status, body = fetch(url, timeout=40.0)
    body_sha = sha(body)
    if status != 200:
        return ([make_fact(spec, brand, url, body_sha, f"HTTP {status}", False, status, ctx["tenant"], ctx["market"],
                           ctx["run_id"], "html_text_nodes")],
                [{"node": "fetch", "source_id": spec["source_id"], "brand": brand, "problem": f"HTTP {status} {url}"}])
    text = body.decode("utf-8", "replace")
    text = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
    nodes = []
    for m in re.finditer(r">([^<>]{3,200})<", text):
        t = htmllib.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
        if not brand_matches(brand, t) or "searchterm=" in t or ("&" in t and "=" in t):
            continue
        if fold(t) in (fold(a) for a in BRANDS["brands"][brand]["aliases"]):
            continue  # the bare brand name is a facet or heading, not a product
        if NOT_A_PRODUCT.search(t) or re.fullmatch(r".{2,40}\(\d+\)", t):
            continue  # "All results for X", "can't find any results for X", facet counts "X (7)"
        if t not in nodes:
            nodes.append(t)
    slug = BRANDS["brands"][brand]["slug"]
    links = sorted({htmllib.unescape(h.split("?")[0]) for h in re.findall(r'href="([^"]*)"', text)
                    if slug in h.lower() or fold(brand).replace(" ", "-") in h.lower()})
    results_line = re.search(r"All results for[^<]{0,80}", text)
    snippet = "; ".join(nodes[:12]) if nodes else (f"page says: {htmllib.unescape(results_line.group(0))}" if results_line else f"no text node names {brand}")
    if nodes and links:
        snippet = (snippet + " | links: " + "; ".join(links[:6]))[:600]
    return ([make_fact(spec, brand, url, body_sha, snippet, bool(nodes), status, ctx["tenant"], ctx["market"],
                       ctx["run_id"], "html_text_nodes",
                       extra={"n_nodes": len(nodes), "nodes": nodes[:40], "links": links[:40]})], [])


PARSERS = {
    "client_input": parse_client_input,
    "shopify_suggest": parse_shopify_suggest,
    "html_brand_links": parse_html_brand_links,
    "html_text_nodes": parse_html_text_nodes,
}


def run_source(spec: dict, ctx: dict) -> tuple[list[dict], list[dict]]:
    """Every brand of a source, rate limited, never raising past this function."""
    facts, problems = [], []
    parser = PARSERS.get(spec["parser"])
    if parser is None:
        return [], [{"node": "fetch", "source_id": spec["source_id"], "problem": f"no parser {spec['parser']}"}]
    for i, brand in enumerate(spec["brands"]):
        if i and spec.get("rate_limit_s"):
            time.sleep(float(spec["rate_limit_s"]))
        try:
            f, p = parser(spec, brand, ctx)
            facts += f
            problems += p
        except Exception as e:  # a connector bug is a problem row, not a dead run
            problems.append({"node": "fetch", "source_id": spec["source_id"], "brand": brand,
                             "problem": f"{type(e).__name__}: {e}"})
    return facts, problems
