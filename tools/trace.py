#!/usr/bin/env python3
"""Traceability gate: every requirement, its engineering status, and the evidence.

For each functional requirement (tools/requirements.py), data requirement (same) and
quality attribute scenario (tools/qaw.py), this reports exactly one of:

    verified     a test marked with the id PASSED in the recorded run (logs/trace_results.json)
    failing      a marked test ran and did not pass
    blocked      the requirement is `open` in the capture and names who decides; nothing is
                 built, by rule, and the gate says so
    deferred     listed in DEFERRED below with a written reason and a target increment
    untraced     nothing above applies. The gate FAILS on any untraced requirement, because a
                 requirement nobody tested and nobody explained is the one that ships broken.

It writes documents/TRACEABILITY_<date>.md and exits non zero if any requirement is
failing or untraced. Run the tests first; this reads their outcome, it does not rerun them.

    ~/.venvs/billecart/bin/python -m pytest -q poc/tests && ~/.venvs/billecart/bin/python tools/trace.py
"""
from __future__ import annotations

import json
import pathlib
import sys
from datetime import date

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import requirements as R  # noqa: E402
import qaw as Q  # noqa: E402

RESULTS = REPO / "logs" / "trace_results.json"

# Requirements not verifiable by a test in this increment, each with the reason and where it goes.
DEFERRED = {
    "FR4": ("The retailer and venue source class is built and tested (FR1, FR2). The 'partnerships the house has "
            "signed' class has no working connector: billecart.fr refused the connection on 2026-09-04 and press "
            "sources are not in the registry. Needs the house's own partner list (OQ6) or a press connector.", "v0.3"),
    "DR-S2": ("Same as FR4: partnership announcements need the house's list or a press source.", "v0.3"),
    "FR21": ("The 150 to 300 band is shown on the club summary; the per account share of the cohort needs "
             "registrations linked to accounts through partners, which needs the house's partner list (OQ6).", "v0.3"),
    "FR24": ("Actions exist with geography, accounts and partner; drawing the targeted set on the map is UI "
             "work not yet done.", "v0.3"),
    "FR26": ("Both day 0 tools are reachable from one login (the cockpit and the club); the client meeting "
             "date that closes this is François's (E10).", "on the meeting date"),
    "DR-S5": ("Social sources are disabled by rule until the OQ2 decision.", "after OQ2"),
    "DR-N5": ("Known versus unknown weight depends on DR-S5.", "after OQ2"),
    "DR-CN4": ("Whether a partner venue gets a view is not stated anywhere in the record.", "after François answers"),
    "QAW-008": ("Processor chain and jurisdiction is a written deliverable, not a test; the container runs on "
                "this box and calls no model, but the document that names every processor is OQ7.", "after OQ7"),
    "QAW-013": ("Ten markets loaded is a load test on real connectors; the 1,000 account filter test covers the "
                "query side, the ingest side needs the sources of nine more markets.", "when a second market exists"),
    "QAW-014": ("Demonstrable by 2026-09-30 is a calendar fact; the tool is demonstrable today, the date is "
                "François's.", "2026-09-30"),
    "QAW-017": ("Measured in documents/COST_TO_HOST_20260904.md; not a test.", "done as a document"),
}


def main() -> int:
    res = json.loads(RESULTS.read_text("utf-8")) if RESULTS.exists() else {"results": {}, "recorded_at": None}
    results = res["results"]
    rows = []
    for it in R.FUNCTIONAL:
        rows.append(("functional", it["id"], it["statement"], it["status"], it.get("decided_by", "")))
    for it in R.DATA:
        rows.append(("data", it["id"], it["title"], "stated", ""))
    for sc in Q.SCENARIOS:
        rows.append(("quality", sc["id"], sc["title"], "stated", ""))

    report, counts = [], {"verified": 0, "failing": 0, "blocked": 0, "deferred": 0, "untraced": 0}
    for group, rid, text, status, decided_by in rows:
        tests = results.get(rid, [])
        passed = [t for t in tests if t["outcome"] == "passed"]
        failed = [t for t in tests if t["outcome"] != "passed"]
        if failed:
            state, evidence = "failing", "; ".join(f"{t['test']} {t['outcome']}" for t in failed)
        elif passed:
            state, evidence = "verified", "; ".join(t["test"].split("::")[-1] for t in passed)
        elif status == "open":
            state, evidence = "blocked", f"open in the capture; decided by {decided_by}"
        elif rid in DEFERRED:
            state, evidence = "deferred", f"{DEFERRED[rid][0]} Target: {DEFERRED[rid][1]}."
        else:
            state, evidence = "untraced", "no marked test, not open, not deferred"
        counts[state] += 1
        report.append((group, rid, state, text, evidence))

    today = date.today().isoformat()
    L = [f"# Traceability, {today}", "",
         f"Source of truth for the statuses: `logs/trace_results.json` recorded {res.get('recorded_at')} "
         f"({'inside the container' if res.get('container') else 'on the host'}), pytest exit status {res.get('exitstatus')}. "
         "A requirement is `verified` only if a test marked with its id passed in that run.", "",
         "| state | count |", "| --- | --- |"] + [f"| {k} | {v} |" for k, v in counts.items()] + [""]
    for group, title in (("functional", "Functional requirements"), ("data", "Data requirements"), ("quality", "Quality attribute scenarios")):
        L += [f"## {title}", "", "| id | state | requirement | evidence |", "| --- | --- | --- | --- |"]
        for g, rid, state, text, evidence in report:
            if g == group:
                L.append(f"| {rid} | {state} | {text[:110].replace('|', '/')} | {evidence[:220].replace('|', '/')} |")
        L.append("")
    (REPO / "documents" / f"TRACEABILITY_{today.replace('-', '')}.md").write_text("\n".join(L), "utf-8")
    print(" ".join(f"{k}={v}" for k, v in counts.items()))
    bad = [(rid, state) for _, rid, state, _, _ in report if state in ("failing", "untraced")]
    for rid, state in bad:
        print(f"  {state}: {rid}")
    print(f"wrote documents/TRACEABILITY_{today.replace('-', '')}.md")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
