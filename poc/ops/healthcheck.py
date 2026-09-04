#!/usr/bin/env python3
"""Hourly health check. Reads /healthz, keeps the last state in a file, and mails on a
CHANGE of state (two consecutive failures = down; ok after a mailed down = recovered)
through the Proton Bridge SMTP on this box,
the same path the disk-space alerts use. Silent while nothing changes, so an empty
mailbox means "still fine", not "the check died": the state file's mtime is the
liveness signal for this check itself.

    python -m poc.ops.healthcheck [--url http://127.0.0.1:8162/healthz]
"""
import argparse, json, pathlib, smtplib, ssl, sys, time
from email.message import EmailMessage
import httpx

STATE = pathlib.Path.home() / ".local/state/billecart-cockpit/health_last.json"
PW_FILE = pathlib.Path.home() / ".config/protonmail/triage/imap_pw"
FROM = "travis.dayton@realtimedata.ai"
TO = "travisdayton@protonmail.com"


def mail(subject: str, body: str) -> None:
    msg = EmailMessage(); msg["From"] = FROM; msg["To"] = TO; msg["Subject"] = subject; msg.set_content(body)
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    with smtplib.SMTP("127.0.0.1", 1025, timeout=20) as s:
        s.starttls(context=ctx); s.login("travisdayton@protonmail.com", PW_FILE.read_text().strip()); s.send_message(msg)


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--url", default="http://127.0.0.1:8162/healthz"); a = ap.parse_args()
    try:
        r = httpx.get(a.url, timeout=15); ok, body = r.status_code == 200, r.json()
    except Exception as e:
        ok, body = False, {"error": f"{type(e).__name__}: {e}"}
    prev = json.loads(STATE.read_text()) if STATE.exists() else {}
    streak = 0 if ok else int(prev.get("fail_streak", 0)) + 1
    # "down" means two consecutive failed checks, so a container restart between two checks
    # does not mail; "recovered" means ok after a mailed down.
    reported_down = bool(prev.get("reported_down", False))
    now = {"ok": ok, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "body": body,
           "fail_streak": streak, "reported_down": reported_down}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    transition = None
    if not ok and streak >= 2 and not reported_down:
        transition, now["reported_down"] = "down", True
    elif ok and reported_down:
        transition, now["reported_down"] = "recovered", False
    STATE.write_text(json.dumps(now, indent=1))
    if transition:
        subject = ("Billecart cockpit DOWN, two consecutive checks" if transition == "down" else "Billecart cockpit recovered") + f" ({now['checked_at']})"
        try:
            mail(subject, json.dumps(now, indent=1)); print("mailed:", subject)
        except Exception as e:
            print("mail failed:", e); return 2
    print("ok" if ok else "DOWN", json.dumps(body)[:200])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
