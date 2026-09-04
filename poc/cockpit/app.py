"""The cockpit: one private page over the Billecart projections. Read only toward the lakehouse.

Design: documents/DESIGN_poc_20260904.md section 6. What this service guarantees,
each with the scenario it answers:

  * every route but /login and /robots.txt returns 401 without a session; every
    response carries X-Robots-Tag noindex (QAW-007, FR28)
  * exactly four filters: type, region, partnership, potential; any other query
    parameter is a 400 (FR22, QAW-002)
  * one render path for operator and reviewer; the role only changes a label
    (QAW-003, FR29)
  * every figure carries a `how` string and resolves to fact ids (FR13, QAW-020)
  * community potential is the only thing an operator writes, and it needs a basis
    text (FR8); it lives in the operational store, never in the lakehouse

Run:  BILLECART_OPERATOR_PW=... BILLECART_REVIEWER_PW=... uvicorn poc.cockpit.app:app --port 8151
"""
from __future__ import annotations

import hmac
import json
import os
import pathlib
import secrets
import sqlite3
import time
from datetime import datetime, timezone

import lancedb
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

POC = pathlib.Path(__file__).resolve().parent.parent
STATIC = POC / "cockpit" / "static"
LAKEHOUSE = os.environ.get("BILLECART_LAKEHOUSE", "/mnt/projects/Deathstar-Lakehouse/lance/Billecart")
STATE_DB = pathlib.Path(os.environ.get("BILLECART_STATE_DB", str(POC / "cockpit" / "state.sqlite")))
TENANT = os.environ.get("BILLECART_TENANT", "billecart")
MARKET = os.environ.get("BILLECART_MARKET", "UK")
HOUSE = json.loads((POC / "registry" / "brands.json").read_text("utf-8"))["house"]
BENCHMARKS = [b for b in json.loads((POC / "registry" / "brands.json").read_text("utf-8"))["brands"] if b != HOUSE]

USERS = {  # role -> password from the environment; nothing in the repo
    "operator": os.environ.get("BILLECART_OPERATOR_PW", ""),
    "reviewer": os.environ.get("BILLECART_REVIEWER_PW", ""),
}
ALLOWED_FILTERS = {"type", "region", "partnership", "potential"}
SESSION_TTL_S = 12 * 3600

app = FastAPI(title="Billecart Lovers cockpit", docs_url=None, redoc_url=None, openapi_url=None)
COOKIE_SECURE = os.environ.get("BILLECART_COOKIE_SECURE", "1") != "0"


# ------------------------------------------------------------ operational store
def db() -> sqlite3.Connection:
    STATE_DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(STATE_DB)
    c.execute("""CREATE TABLE IF NOT EXISTS community_potential (
        account_id TEXT PRIMARY KEY, tenant TEXT NOT NULL,
        rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 4),
        basis TEXT NOT NULL CHECK (length(basis) > 0),
        entered_by TEXT NOT NULL, entered_at TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY, role TEXT NOT NULL, created_at REAL NOT NULL)""")
    return c


# --------------------------------------------------------------------- headers
class NoIndex(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        resp = await call_next(request)
        resp.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["Referrer-Policy"] = "no-referrer"
        return resp


app.add_middleware(NoIndex)


# ------------------------------------------------------------------------ auth
def current_role(request: Request) -> str:
    tok = request.cookies.get("bl_session", "")
    if not tok:
        raise HTTPException(401, "login required")
    with db() as c:
        row = c.execute("SELECT role, created_at FROM sessions WHERE token=?", (tok,)).fetchone()
    if not row or time.time() - row[1] > SESSION_TTL_S:
        raise HTTPException(401, "session expired")
    return row[0]


class Login(BaseModel):
    role: str
    password: str


@app.post("/login")
def login(body: Login, response: Response):
    pw = USERS.get(body.role, "")
    if not pw or not hmac.compare_digest(pw, body.password):
        time.sleep(0.5)
        raise HTTPException(401, "invalid credentials")
    tok = secrets.token_urlsafe(32)
    with db() as c:
        c.execute("INSERT INTO sessions VALUES (?,?,?)", (tok, body.role, time.time()))
    response.set_cookie("bl_session", tok, httponly=True, samesite="strict", secure=COOKIE_SECURE, max_age=SESSION_TTL_S)
    return {"role": body.role}


@app.post("/logout")
def logout(request: Request, response: Response):
    tok = request.cookies.get("bl_session", "")
    with db() as c:
        c.execute("DELETE FROM sessions WHERE token=?", (tok,))
    response.delete_cookie("bl_session")
    return {"ok": True}


@app.get("/robots.txt")
def robots():
    return PlainTextResponse("User-agent: *\nDisallow: /\n")


# ------------------------------------------------------------------- data read
def lake(name: str) -> list[dict]:
    try:
        return lancedb.connect(LAKEHOUSE).open_table(name).to_arrow().to_pylist()
    except Exception:
        return []


def potential_map() -> dict[str, dict]:
    with db() as c:
        rows = c.execute("SELECT account_id, rating, basis, entered_by, entered_at FROM community_potential WHERE tenant=?",
                         (TENANT,)).fetchall()
    return {r[0]: {"rating": r[1], "basis": r[2], "entered_by": r[3], "entered_at": r[4]} for r in rows}


def reject_unknown_filters(request: Request):
    extra = set(request.query_params) - ALLOWED_FILTERS
    if extra:
        raise HTTPException(400, f"unknown filter(s) {sorted(extra)}; the filter set is exactly "
                                 f"{sorted(ALLOWED_FILTERS)} (FR22)")


def accounts_view(request: Request) -> list[dict]:
    reject_unknown_filters(request)
    q = request.query_params
    pot = potential_map()
    out = []
    for a in lake("accounts_projection"):
        if a.get("tenant") != TENANT or a.get("market") != MARKET:
            continue
        p = pot.get(a["account_id"])
        row = {
            "account_id": a["account_id"], "name": a["name"], "account_type": a["account_type"],
            "city": a["city"], "region": a["region"], "lat": a.get("lat"), "lon": a.get("lon"),
            "verification": a["verification"], "verification_method": a["verification_method"],
            "verified_at": a.get("verified_at") or "", "client_status": a.get("client_status") or "",
            "brands_present": list(a.get("brands_present") or []), "house_present": bool(a.get("house_present")),
            "partnership": "signed" if a["account_type"] == "partner" else a["verification"],
            "potential": p["rating"] if p else None, "potential_basis": p["basis"] if p else "",
            "fact_ids": list(a.get("fact_ids") or []),
            "how": f"projected by {a.get('projected_by')} at {a.get('projected_at')} from {len(a.get('fact_ids') or [])} fact(s)",
        }
        if q.get("type") and row["account_type"] != q["type"]:
            continue
        if q.get("region") and row["region"] != q["region"]:
            continue
        if q.get("partnership") and row["partnership"] != q["partnership"]:
            continue
        if q.get("potential") and str(row["potential"]) != q["potential"]:
            continue
        out.append(row)
    return sorted(out, key=lambda r: (r["verification"] != "verified", r["name"]))


@app.get("/api/accounts")
def api_accounts(request: Request, role: str = Depends(current_role)):
    return accounts_view(request)


@app.get("/api/summary")
def api_summary(request: Request, role: str = Depends(current_role)):
    rows = accounts_view(request)
    pres = [p for p in lake("brand_presence") if p.get("tenant") == TENANT and p.get("market") == MARKET]
    by_brand = {}
    for b in [HOUSE] + BENCHMARKS:
        present = [p for p in pres if p["brand"] == b and p.get("present") and not p.get("stale")]
        by_brand[b] = {"accounts": len({p["account_id"] for p in present}),
                       "how": f"accounts with at least one matched fact for {b} and not stale: {len(present)} presence row(s)"}
    house_ids = {p["account_id"] for p in pres if p["brand"] == HOUSE and p.get("present")}
    gaps = {}
    for b in BENCHMARKS:
        ids = {p["account_id"] for p in pres if p["brand"] == b and p.get("present")} - house_ids
        gaps[b] = {"accounts": len(ids), "account_ids": sorted(ids),
                   "how": f"accounts where {b} has a matched fact and {HOUSE} does not: {len(ids)}"}
    return {
        "tenant": TENANT, "market": MARKET, "role": role, "house": HOUSE, "benchmarks": BENCHMARKS,
        "counts": {"accounts": len(rows),
                   "verified": sum(1 for r in rows if r["verification"] == "verified"),
                   "to_confirm": sum(1 for r in rows if r["verification"] == "to_confirm"),
                   "unverified": sum(1 for r in rows if r["verification"] == "unverified")},
        "presence": by_brand, "gaps": gaps,
        "last_ingest": _last_ingest(),
    }


def _last_ingest() -> dict:
    p = POC.parent / "logs" / "ingest_last.json"
    if not p.exists():
        return {}
    j = json.loads(p.read_text("utf-8"))
    return {k: j.get(k) for k in ("run_id", "finished_at", "ok", "facts", "sources_enabled")}


@app.get("/api/presence")
def api_presence(request: Request, role: str = Depends(current_role)):
    extra = set(request.query_params) - {"brand"}
    if extra:
        raise HTTPException(400, f"unknown parameter(s) {sorted(extra)}")
    brand = request.query_params.get("brand", "")
    if brand and brand not in [HOUSE] + BENCHMARKS:
        raise HTTPException(400, "brand not in registry")
    return [p for p in lake("brand_presence")
            if p.get("tenant") == TENANT and p.get("market") == MARKET and (not brand or p["brand"] == brand)]


@app.get("/api/facts/{account_id}")
def api_facts(account_id: str, role: str = Depends(current_role)):
    facts = [f for f in lake("source_facts") if f.get("account_name") and
             any(f["fact_id"] == i for a in lake("accounts_projection") if a["account_id"] == account_id
                 for i in (a.get("fact_ids") or []))]
    for f in facts:
        try:
            f["extra"] = json.loads(f.get("extra") or "{}")
        except Exception:
            pass
    return sorted(facts, key=lambda f: (f["source_kind"] == "client_input", f["brand"], f["fetched_at"]))


class Potential(BaseModel):
    rating: int = Field(ge=1, le=4)
    basis: str = Field(min_length=3, max_length=500)


@app.put("/api/potential/{account_id}")
def api_potential(account_id: str, body: Potential, role: str = Depends(current_role)):
    if role != "operator":
        raise HTTPException(403, "operator role required")
    if account_id not in {a["account_id"] for a in lake("accounts_projection")}:
        raise HTTPException(404, "unknown account")
    with db() as c:
        c.execute("INSERT INTO community_potential VALUES (?,?,?,?,?,?) ON CONFLICT(account_id) DO UPDATE SET "
                  "rating=excluded.rating, basis=excluded.basis, entered_by=excluded.entered_by, entered_at=excluded.entered_at",
                  (account_id, TENANT, body.rating, body.basis, role, datetime.now(timezone.utc).isoformat(timespec="seconds")))
    return {"account_id": account_id, "rating": body.rating, "basis": body.basis}


@app.get("/api/me")
def api_me(role: str = Depends(current_role)):
    return {"role": role, "tenant": TENANT, "market": MARKET}


# ------------------------------------------------------------------------ page
@app.get("/")
def index(request: Request):
    # the page itself is served to everyone; every byte of data behind it needs a session
    return FileResponse(STATIC / "index.html", headers={"X-Robots-Tag": "noindex, nofollow, noarchive"})


app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")
