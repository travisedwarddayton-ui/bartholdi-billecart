"""The club's guardrails are database rules. These tests try to break each one through
the API and expect the store, not the handler, to refuse (design section 8, QAW-001,
QAW-015, FR15, FR18, FR19, FR20)."""
import os, pathlib, uuid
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
from poc.store import db as store

RUN = uuid.uuid4().hex[:8]
PID_OK, PID_BAD, PID_PENDING = f"t-{RUN}-sautter", f"t-{RUN}-wentworth", f"t-{RUN}-pending"
EID, EID_PREP = f"t-{RUN}-ev1", f"t-{RUN}-ev2"
C1, C2, C3 = f"{RUN}.one@example.test", f"{RUN}.two@example.test", f"{RUN}.three@example.test"


@pytest.fixture(scope="module")
def op():
    c = TestClient(A.app)
    assert c.post("/login", json={"role": "operator", "password": os.environ["BILLECART_OPERATOR_PW"]}).status_code == 200
    yield c
    # cleanup: admin-only deletes go through the admin url if present, else leave test rows (tenant scoped ids)
    admin = os.environ.get("BILLECART_STORE_ADMIN_URL", "")
    envf = pathlib.Path.home().joinpath(".config/billecart-cockpit/env")
    if not admin and envf.exists():
        for line in envf.read_text().splitlines():
            if line.startswith("BILLECART_STORE_ADMIN_URL="):
                admin = line.split("=", 1)[1]
    if admin:
        import psycopg
        with psycopg.connect(admin) as conn:
            conn.execute("DELETE FROM registration WHERE registration_id IN (SELECT r.registration_id FROM registration r JOIN member m USING (member_id) WHERE m.contact LIKE %s)", (f"{RUN}.%",))
            conn.execute("DELETE FROM member WHERE contact LIKE %s", (f"{RUN}.%",))
            conn.execute("DELETE FROM event WHERE event_id LIKE %s", (f"t-{RUN}-%",))
            conn.execute("DELETE FROM action WHERE action_id LIKE %s", (f"t-{RUN}-%",))
            conn.execute("DELETE FROM partner WHERE partner_id LIKE %s", (f"t-{RUN}-%",))
            conn.commit()


@pytest.mark.req("FR15", "DR-Q2", "DR-T2")
def test_partner_confirmed_needs_basis(op):
    r = op.put(f"/api/partners/{PID_OK}", json={"name": f"Sautter {RUN}", "category": "cigars", "city": "London",
                                               "independence_status": "confirmed", "independence_basis": ""})
    assert r.status_code == 409, r.text
    r = op.put(f"/api/partners/{PID_OK}", json={"name": f"Sautter {RUN}", "category": "cigars", "city": "London",
                                               "independence_status": "confirmed", "independence_basis": "family owned since 1830, Companies House PSC"})
    assert r.status_code == 200, r.text
    assert op.put(f"/api/partners/{PID_BAD}", json={"name": f"Wentworth {RUN}", "category": "golf", "independence_status": "excluded",
                                                   "independence_basis": "conglomerate owned (deck slide 10)"}).status_code == 200
    assert op.put(f"/api/partners/{PID_PENDING}", json={"name": f"Pending {RUN}", "category": "sailing", "independence_status": "pending"}).status_code == 200


@pytest.mark.req("FR15", "FR14", "DR-T3")
def test_only_confirmed_partner_can_host(op):
    ev = {"title": "Soirée cigare", "event_date": "2026-10-14", "capacity": 24, "status": "confirmed"}
    r = op.put(f"/api/events/{EID}", json={**ev, "partner_id": PID_BAD})
    assert r.status_code == 409 and "FR15" in r.text, r.text
    r = op.put(f"/api/events/{EID}", json={**ev, "partner_id": PID_PENDING})
    assert r.status_code == 409 and "FR15" in r.text
    assert op.put(f"/api/events/{EID}", json={**ev, "partner_id": PID_OK}).status_code == 200
    assert op.put(f"/api/events/{EID_PREP}", json={**ev, "title": "Not yet", "status": "in_preparation", "partner_id": PID_OK}).status_code == 200


@pytest.mark.req("FR29")
def test_reviewer_cannot_write(op):
    rev = TestClient(A.app)
    rev.post("/login", json={"role": "reviewer", "password": os.environ["BILLECART_REVIEWER_PW"]})
    assert rev.put(f"/api/partners/x-{RUN}", json={"name": "xx", "category": "xx", "independence_status": "pending"}).status_code == 403
    assert rev.get("/api/partners").status_code == 200


@pytest.mark.req("FR19", "FR20", "FR18", "QAW-001", "DR-T4", "DR-C2")
def test_person_enters_only_through_registration_with_consent(op):
    anon = TestClient(A.app)  # the person, no session
    # no consent
    r = anon.post("/api/register", json={"display_name": "A", "contact": C1, "consent_text": "", "event_id": EID})
    assert r.status_code == 422
    # no door
    r = anon.post("/api/register", json={"display_name": "A", "contact": C1, "consent_text": "I agree", "event_id": None, "referred_by": None})
    assert r.status_code == 409 and "FR18" in r.text, r.text
    # event not confirmed
    r = anon.post("/api/register", json={"display_name": "A", "contact": C1, "consent_text": "I agree", "event_id": EID_PREP})
    assert r.status_code == 409 and "FR17" in r.text, r.text
    # the right way
    r = anon.post("/api/register", json={"display_name": "A", "contact": C1, "consent_text": "I agree to join Billecart Lovers", "event_id": EID})
    assert r.status_code == 200, r.text
    m1 = r.json()["member_id"]
    # idempotent: same person, same event, same ids
    r2 = anon.post("/api/register", json={"display_name": "A", "contact": C1, "consent_text": "I agree", "event_id": EID})
    assert r2.json() == r.json()
    # the application role cannot insert a member directly
    with pytest.raises(Exception) as ei:
        store.q("INSERT INTO member (member_id, tenant, display_name, contact, consent_at, consent_text) VALUES ('x','billecart','x',%s,now(),'x')", (C3,))
    assert "permission denied" in str(ei.value)
    # +1: exactly one
    r = anon.post("/api/register", json={"display_name": "B", "contact": C2, "consent_text": "I agree", "referred_by": m1})
    assert r.status_code == 200, r.text
    r = anon.post("/api/register", json={"display_name": "C", "contact": C3, "consent_text": "I agree", "referred_by": m1})
    assert r.status_code == 409 and "FR20" in r.text, r.text


@pytest.mark.req("FR25", "DR-N3")
def test_club_summary_is_counts_only(op):
    s = op.get("/api/club/summary").json()
    assert s["members"] >= 2 and s["via_plus_one"] >= 1 and s["how"]
    for k in s:
        assert k not in ("contact", "display_name", "email")
    ev = op.get("/api/events").json()
    e = next(x for x in ev if x["event_id"] == EID)
    assert e["registrations"] == 1 and e["invited_by"] == "partner"


@pytest.mark.req("QAW-015")
def test_erasure_removes_person_and_registrations(op):
    before = store.one("SELECT count(*) AS n FROM registration r JOIN member m USING (member_id) WHERE m.contact=%s", (C1,))["n"]
    assert before == 1
    r = op.post("/api/erase", json={"contact": C1})
    assert r.status_code == 200, r.text
    assert r.json()["erased_members"] == 1
    assert store.one("SELECT count(*) AS n FROM member WHERE lower(contact)=lower(%s)", (C1,))["n"] == 0
    assert store.one("SELECT count(*) AS n FROM registration WHERE member_id NOT IN (SELECT member_id FROM member)")["n"] == 0
    # the +1 the erased member gave stays as a registration whose referrer is now null (the door is anonymous)
    assert store.one("SELECT count(*) AS n FROM registration r JOIN member m USING (member_id) WHERE m.contact=%s", (C2,))["n"] == 1


@pytest.mark.req("DR-T6", "DR-N2")
def test_action_targets_accounts_not_people(op):
    aid = f"t-{RUN}-act"
    r = op.put(f"/api/actions/{aid}", json={"title": "Masterclass Mayfair", "geography": "London W1", "account_ids": ["billecart|UK|hedonism-wines"],
                                            "partner_id": PID_OK, "status": "planned"})
    assert r.status_code == 200, r.text
    a = next(x for x in op.get("/api/actions").json() if x["action_id"] == aid)
    assert set(a) == {"action_id", "title", "geography", "account_ids", "partner_id", "status"}
