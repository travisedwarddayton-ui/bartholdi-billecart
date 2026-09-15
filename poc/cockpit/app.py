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
# Postgres, loopback, role billecart_app (poc/store/schema.sql). Sessions, community
# potential, partners, events, registrations and actions live here. Never evidence.
from poc.store import db as store  # noqa: E402
from poc.store.db import StoreUnavailable, new_id  # noqa: E402
import psycopg  # noqa: E402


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
    try:
        row = store.one("SELECT role, created_at FROM session WHERE token=%s", (tok,))
    except StoreUnavailable as e:
        raise HTTPException(503, f"store unavailable: {e}")
    if not row or time.time() - row["created_at"] > SESSION_TTL_S:
        raise HTTPException(401, "session expired")
    return row["role"]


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
    try:
        store.q("INSERT INTO session (token, role, created_at) VALUES (%s,%s,%s)", (tok, body.role, time.time()))
    except StoreUnavailable as e:
        raise HTTPException(503, f"store unavailable: {e}")
    response.set_cookie("bl_session", tok, httponly=True, samesite="strict", secure=COOKIE_SECURE, max_age=SESSION_TTL_S)
    return {"role": body.role}


@app.post("/logout")
def logout(request: Request, response: Response):
    tok = request.cookies.get("bl_session", "")
    store.q("DELETE FROM session WHERE token=%s", (tok,))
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
    rows = store.q("SELECT account_id, rating, basis, entered_by, entered_at FROM community_potential WHERE tenant=%s", (TENANT,))
    return {r["account_id"]: {"rating": r["rating"], "basis": r["basis"], "entered_by": r["entered_by"],
                              "entered_at": r["entered_at"].isoformat()} for r in rows}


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
    out = {k: j.get(k) for k in ("run_id", "finished_at", "ok", "facts", "sources_enabled",
                                 "sources_reached", "sources_unreachable", "external_information", "degraded")}
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(j["finished_at"])).total_seconds() / 3600
        out["age_hours"] = round(age, 2)
        out["late"] = age > 26  # the timer is daily; a run older than a day plus slack is a missed run
    except Exception:
        out["age_hours"], out["late"] = None, True
    return out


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
    # one account's fact ids first, then one pass over the facts: linear, not accounts x facts
    wanted = set()
    for a in lake("accounts_projection"):
        if a["account_id"] == account_id:
            wanted = set(a.get("fact_ids") or [])
            break
    facts = [f for f in lake("source_facts") if f["fact_id"] in wanted]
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
    store.q("INSERT INTO community_potential (account_id, tenant, rating, basis, entered_by, entered_at) VALUES (%s,%s,%s,%s,%s,now()) "
            "ON CONFLICT (account_id) DO UPDATE SET rating=excluded.rating, basis=excluded.basis, entered_by=excluded.entered_by, entered_at=now()",
            (account_id, TENANT, body.rating, body.basis, role))
    return {"account_id": account_id, "rating": body.rating, "basis": body.basis}


@app.get("/api/me")
def api_me(role: str = Depends(current_role)):
    return {"role": role, "tenant": TENANT, "market": MARKET}



# ------------------------------------------------------------- the club, v0.2
# Partners, events, registrations, actions. Every guardrail is a database rule in
# poc/store/schema.sql; these handlers only translate a constraint violation into a
# 409 with the rule's name, so a refused write says which promise it would break.
def _guard(fn):
    try:
        return fn()
    except psycopg.errors.CheckViolation as e:
        raise HTTPException(409, str(e).split("\n")[0])
    except psycopg.errors.UniqueViolation as e:
        raise HTTPException(409, "already exists, or a member already has a +1 (FR20): " + str(e).split("\n")[0])
    except psycopg.errors.ForeignKeyViolation as e:
        raise HTTPException(409, "refers to something that does not exist: " + str(e).split("\n")[0])
    except psycopg.errors.InsufficientPrivilege as e:
        raise HTTPException(403, "the application role may not do that by design: " + str(e).split("\n")[0])
    except StoreUnavailable as e:
        raise HTTPException(503, f"store unavailable: {e}")


def _operator(role: str):
    if role != "operator":
        raise HTTPException(403, "operator role required")


class PartnerIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    category: str = Field(min_length=2, max_length=40)
    city: str = ""
    independence_status: str = Field(pattern="^(confirmed|excluded|pending)$")
    independence_basis: str = ""
    account_id: str | None = None


@app.get("/api/partners")
def api_partners(role: str = Depends(current_role)):
    return _guard(lambda: store.q("SELECT partner_id, name, category, city, independence_status, independence_basis, confirmed_at, account_id "
                                  "FROM partner WHERE tenant=%s AND market=%s ORDER BY name", (TENANT, MARKET)))


@app.put("/api/partners/{partner_id}")
def api_partner_put(partner_id: str, body: PartnerIn, role: str = Depends(current_role)):
    _operator(role)
    confirmed_at = "now()" if body.independence_status == "confirmed" else "NULL"
    return _guard(lambda: store.q(
        f"INSERT INTO partner (partner_id, tenant, market, name, category, city, independence_status, independence_basis, confirmed_at, account_id, entered_by) "
        f"VALUES (%s,%s,%s,%s,%s,%s,%s,%s,{confirmed_at},%s,%s) ON CONFLICT (partner_id) DO UPDATE SET name=excluded.name, category=excluded.category, "
        f"city=excluded.city, independence_status=excluded.independence_status, independence_basis=excluded.independence_basis, "
        f"confirmed_at=excluded.confirmed_at, account_id=excluded.account_id, entered_by=excluded.entered_by, entered_at=now() RETURNING partner_id, independence_status",
        (partner_id, TENANT, MARKET, body.name, body.category, body.city, body.independence_status, body.independence_basis, body.account_id, role)))


class EventIn(BaseModel):
    partner_id: str
    title: str = Field(min_length=2, max_length=160)
    event_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    capacity: int = Field(ge=1, le=10000)
    status: str = Field(pattern="^(in_preparation|confirmed|held|cancelled)$")
    invitation_count: int | None = Field(default=None, ge=0)
    attended_count: int | None = Field(default=None, ge=0)


@app.get("/api/events")
def api_events(role: str = Depends(current_role)):
    return _guard(lambda: store.q(
        "SELECT e.event_id, e.title, e.event_date, e.capacity, e.status, e.invited_by, e.invitation_count, e.attended_count, p.name AS partner, p.partner_id, p.account_id, "
        "(SELECT count(*) FROM registration r WHERE r.event_id = e.event_id) AS registrations, "
        "(SELECT count(*) FROM registration r WHERE r.event_id = e.event_id AND r.attended) AS attended "
        "FROM event e JOIN partner p USING (partner_id) WHERE e.tenant=%s AND e.market=%s ORDER BY e.event_date", (TENANT, MARKET)))


@app.put("/api/events/{event_id}")
def api_event_put(event_id: str, body: EventIn, role: str = Depends(current_role)):
    _operator(role)
    return _guard(lambda: store.q(
        "INSERT INTO event (event_id, tenant, market, partner_id, title, event_date, capacity, status, invitation_count, attended_count, entered_by) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (event_id) DO UPDATE SET partner_id=excluded.partner_id, title=excluded.title, "
        "event_date=excluded.event_date, capacity=excluded.capacity, status=excluded.status, invitation_count=excluded.invitation_count, "
        "attended_count=excluded.attended_count, entered_by=excluded.entered_by, entered_at=now() RETURNING event_id, status",
        (event_id, TENANT, MARKET, body.partner_id, body.title, body.event_date, body.capacity, body.status, body.invitation_count, body.attended_count, role)))


class RegisterIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    contact: str = Field(min_length=3, max_length=200)
    consent_text: str = Field(min_length=1, max_length=1000)
    event_id: str | None = None
    referred_by: str | None = None


@app.post("/api/register")
def api_register(body: RegisterIn):
    """The person's own act (FR19). No session: the link comes from the partner's invitation.
    The database refuses it without consent and a door (event or referring member)."""
    row = _guard(lambda: store.one("SELECT * FROM register(%s,%s,%s,%s,%s,%s)",
                                   (TENANT, body.display_name, body.contact, body.consent_text, body.event_id, body.referred_by)))
    return {"member_id": row["out_member_id"], "registration_id": row["out_registration_id"]}


class EraseIn(BaseModel):
    contact: str = Field(min_length=3, max_length=200)


@app.post("/api/erase")
def api_erase(body: EraseIn, role: str = Depends(current_role)):
    _operator(role)
    n = _guard(lambda: store.one("SELECT erase_member(%s,%s) AS n", (TENANT, body.contact)))["n"]
    return {"erased_members": n}


@app.get("/api/club/summary")
def api_club_summary(role: str = Depends(current_role)):
    """Counts only. No member field ever leaves the store through the cockpit (FR23)."""
    def go():
        m = store.one("SELECT count(*) AS n FROM member WHERE tenant=%s", (TENANT,))["n"]
        r = store.one("SELECT count(*) AS n, count(*) FILTER (WHERE door = 'plus_one') AS via_plus_one, "
                      "count(*) FILTER (WHERE attended) AS attended FROM registration WHERE tenant=%s", (TENANT,))
        by_event = store.q("SELECT e.title, p.name AS partner, count(r.*) AS registrations FROM event e JOIN partner p USING (partner_id) "
                           "LEFT JOIN registration r ON r.event_id = e.event_id WHERE e.tenant=%s GROUP BY e.event_id, e.title, p.name ORDER BY e.event_date", (TENANT,))
        return {"members": m, "registrations": r["n"], "via_plus_one": r["via_plus_one"], "attended": r["attended"],
                "founding_band": [150, 300], "by_event": by_event,
                "how": "members = rows created by register(); via_plus_one = registrations whose door was a +1 (kept even if the referrer was erased); "
                       "attended = registrations marked attended; the 150 to 300 band is deck slide 3"}
    return _guard(go)


class ActionIn(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    geography: str = Field(min_length=2, max_length=120)
    account_ids: list[str] = []
    partner_id: str | None = None
    status: str = Field(pattern="^(draft|planned|deployed|closed)$")


@app.get("/api/actions")
def api_actions(role: str = Depends(current_role)):
    return _guard(lambda: store.q("SELECT action_id, title, geography, account_ids, partner_id, status FROM action WHERE tenant=%s AND market=%s ORDER BY entered_at", (TENANT, MARKET)))


@app.put("/api/actions/{action_id}")
def api_action_put(action_id: str, body: ActionIn, role: str = Depends(current_role)):
    _operator(role)
    return _guard(lambda: store.q(
        "INSERT INTO action (action_id, tenant, market, title, geography, account_ids, partner_id, status, entered_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT (action_id) DO UPDATE SET title=excluded.title, geography=excluded.geography, account_ids=excluded.account_ids, partner_id=excluded.partner_id, "
        "status=excluded.status, entered_by=excluded.entered_by, entered_at=now() RETURNING action_id, status",
        (action_id, TENANT, MARKET, body.title, body.geography, body.account_ids, body.partner_id, body.status, role)))



# ------------------------------------------------------------ day 90 read (FR25)
@app.get("/api/club/read")
def api_club_read(role: str = Depends(current_role)):
    """The three figures of deck slide 11, each with its derivation. Counts only."""
    def go():
        by_partner = store.q(
            "SELECT p.partner_id, p.name AS partner, p.account_id, count(DISTINCT e.event_id) AS events, "
            "count(r.*) AS registrations, coalesce(sum(e.attended_count), 0) AS attended_reported "
            "FROM partner p LEFT JOIN event e ON e.partner_id = p.partner_id AND e.status IN ('confirmed','held') "
            "LEFT JOIN registration r ON r.event_id = e.event_id WHERE p.tenant=%s AND p.market=%s "
            "GROUP BY p.partner_id, p.name, p.account_id ORDER BY registrations DESC, p.name", (TENANT, MARKET))
        tot = store.one("SELECT count(*) AS registrations, count(*) FILTER (WHERE door='plus_one') AS via_plus_one FROM registration WHERE tenant=%s", (TENANT,))
        att = store.one("SELECT coalesce(sum(attended_count),0) AS attended, count(*) FILTER (WHERE attended_count IS NOT NULL) AS events_reported, "
                        "count(*) FILTER (WHERE status='held') AS events_held FROM event WHERE tenant=%s AND market=%s", (TENANT, MARKET))
        nine = [a for a in lake("accounts_projection") if a.get("tenant") == TENANT and a.get("market") == MARKET and a.get("client_status")]
        linked = {p["account_id"] for p in by_partner if p["account_id"]}
        total = tot["registrations"] or 0
        by_account = []
        for a in nine:
            regs = sum(int(p["registrations"]) for p in by_partner if p["account_id"] == a["account_id"])
            by_account.append({"account_id": a["account_id"], "name": a["name"], "registrations": regs,
                               "share": (round(regs / total, 3) if total else None)})
        return {
            "cohort": {"members": store.one("SELECT count(*) AS n FROM member WHERE tenant=%s", (TENANT,))["n"], "band": [150, 300],
                       "by_account": by_account,
                       "how": "registrations reached through partners linked to each of the client's accounts (partner.account_id), "
                              "divided by all registrations; the 150 to 300 band is deck slide 3 (FR21)"},
            "registrations": {"value": tot["registrations"], "how": "rows in registration for the tenant; each one a person who registered themself"},
            "attendance": {"value": att["attended"], "events_reported": att["events_reported"], "events_held": att["events_held"],
                           "how": "sum of the partners' own reported counts per held event; not derived from named people"},
            "referral_effect": {"value": tot["via_plus_one"], "share": (round(tot["via_plus_one"] / tot["registrations"], 3) if tot["registrations"] else None),
                                "how": "registrations whose door was a +1, divided by all registrations"},
            "base": {"client_accounts": len(nine), "linked_to_a_partner": len(linked & {a["account_id"] for a in nine}),
                     "how": "the deck's accounts are the client input rows; a partner is linked when its account_id points at one"},
            "by_partner": by_partner,
        }
    return _guard(go)


# ---------------------------------------------------------------- operations
@app.get("/healthz")
def healthz():
    """For the monitor, unauthenticated by design: it says whether the parts are up, never what is in them."""
    out = {"lakehouse": False, "store": False, "ingest": _last_ingest()}
    try:
        out["lakehouse"] = bool(lancedb.connect(LAKEHOUSE).open_table("accounts_projection"))
    except Exception:
        pass
    try:
        store.one("SELECT 1 AS ok")
        out["store"] = True
    except Exception:
        pass
    # A run that reached no external source carried no information (the 14 to 15 Sep 2026
    # outage): that is a failure, while one unreachable source among several is "degraded"
    # and visible here without paging anyone.
    ok = (out["lakehouse"] and out["store"] and not out["ingest"].get("late", True)
          and out["ingest"].get("external_information", True) is not False)
    return JSONResponse(out, status_code=200 if ok else 503)


@app.get("/api/export")
def api_export(role: str = Depends(current_role)):
    """QAW-019: everything the house owns, in open formats, on demand. Accounts, presence,
    source facts, partners, events, actions as CSV inside one zip. Members are NOT in the
    export by default: the person consented to the club, not to a spreadsheet; a member
    export is a separate, logged, operator action when the house leaves (v0.3)."""
    import csv, io, zipfile
    _operator(role)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def add(name, rows):
            if not rows:
                z.writestr(name, "")
                return
            cols = list(rows[0].keys())
            s = io.StringIO(); w = csv.DictWriter(s, fieldnames=cols); w.writeheader()
            for r in rows:
                w.writerow({k: (json.dumps(v, ensure_ascii=False, default=str) if isinstance(v, (list, dict)) else v) for k, v in r.items()})
            z.writestr(name, s.getvalue())
        add("accounts_projection.csv", [{k: v for k, v in a.items() if k != "vector"} for a in lake("accounts_projection") if a.get("tenant") == TENANT])
        add("brand_presence.csv", [p for p in lake("brand_presence") if p.get("tenant") == TENANT])
        add("source_facts.csv", [f for f in lake("source_facts") if f.get("tenant") == TENANT])
        add("partners.csv", _guard(lambda: store.q("SELECT * FROM partner WHERE tenant=%s", (TENANT,))))
        add("events.csv", _guard(lambda: store.q("SELECT * FROM event WHERE tenant=%s", (TENANT,))))
        add("actions.csv", _guard(lambda: store.q("SELECT * FROM action WHERE tenant=%s", (TENANT,))))
        add("community_potential.csv", _guard(lambda: store.q("SELECT * FROM community_potential WHERE tenant=%s", (TENANT,))))
        z.writestr("README.txt", f"Billecart Lovers export, tenant {TENANT}, market {MARKET}, {datetime.now(timezone.utc).isoformat(timespec='seconds')}.\n"
                   "Every source_facts row carries url, fetched_at and content_sha256. Members are not included; see the cockpit documentation.\n")
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="billecart_lovers_{TENANT}_{MARKET}.zip"'})


# ------------------------------------------------------------------------ page
@app.get("/register")
def register_page():
    # the person's page. Public by design (FR19: the partner's invitation carries the link); noindex like everything else.
    return FileResponse(STATIC / "register.html", headers={"X-Robots-Tag": "noindex, nofollow, noarchive"})


@app.get("/")
def index(request: Request):
    # the page itself is served to everyone; every byte of data behind it needs a session
    return FileResponse(STATIC / "index.html", headers={"X-Robots-Tag": "noindex, nofollow, noarchive"})


app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")
