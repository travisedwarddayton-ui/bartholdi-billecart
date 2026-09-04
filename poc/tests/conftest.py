"""Requirement traceability for the test suite.

Mark a test with the requirement ids it verifies:

    @pytest.mark.req("FR6", "QAW-002")
    def test_...

`pytest_runtest_makereport` records the outcome of every marked test per requirement id
into logs/trace_results.json. tools/trace.py reads that file next to the requirement
tables and refuses to report a requirement as verified unless a marked test actually
passed in the recorded run. Marks are claims; the outcome file is the evidence.
"""
import json, os, pathlib, time
import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = REPO / "logs" / "trace_results.json"
_results: dict[str, list[dict]] = {}


def pytest_configure(config):
    config.addinivalue_line("markers", "req(*ids): requirement ids this test verifies")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when != "call":
        return
    ids = []
    for m in item.iter_markers(name="req"):
        ids += list(m.args)
    for rid in ids:
        _results.setdefault(rid, []).append({"test": item.nodeid, "outcome": rep.outcome, "duration_s": round(rep.duration, 3)})


def pytest_sessionfinish(session, exitstatus):
    OUT.parent.mkdir(exist_ok=True)
    payload = {"recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "exitstatus": int(exitstatus),
               "container": bool(os.environ.get("BILLECART_IN_CONTAINER")), "results": _results}
    OUT.write_text(json.dumps(payload, indent=1, ensure_ascii=False), "utf-8")
