#!/usr/bin/env python3
"""Measure the pilot's running footprint on this box, today, into poc/data/footprint.json.

Re-derived on every call rather than copied from documents/COST_TO_HOST_20260904.md (a
prior deliverable is not a source). Reads `docker stats --no-stream` for the pilot's
containers; the brief's metrics node reads the file and tags the figure [measured].
"""
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
OUT = REPO / "poc" / "data" / "footprint.json"


def mib(s: str) -> float:
    m = re.match(r"([\d.]+)\s*([KMG]i?B)", s.strip())
    if not m:
        return 0.0
    v, u = float(m.group(1)), m.group(2)
    return v / 1024 if u.startswith("K") else v * 1024 if u.startswith("G") else v


def main() -> int:
    res = subprocess.run(["sudo", "docker", "stats", "--no-stream", "--format", "{{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}"],
                         capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        print(res.stderr, file=sys.stderr)
        return 1
    parts = {}
    for line in res.stdout.splitlines():
        name, mem, cpu = line.split("\t")
        if "billecart" in name:
            parts[name] = {"mem_mb": round(mib(mem.split("/")[0]), 1), "cpu_pct": cpu}
    if not parts:
        print("no billecart container running; nothing measured", file=sys.stderr)
        return 1
    out = {"measured_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
           "how": "sudo docker stats --no-stream, containers whose name contains 'billecart'",
           "parts": parts, "total_mb": round(sum(p["mem_mb"] for p in parts.values()), 1)}
    OUT.write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
