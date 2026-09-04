"""CLI: run the ingest graph once. `python -m poc.ingest.run [--market UK] [--tenant billecart]`"""
import argparse, json, sys
from . import graph

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--market", default="UK")
    ap.add_argument("--tenant", default="billecart")
    a = ap.parse_args()
    rep = graph.run(a.tenant, a.market)
    print(json.dumps({k: v for k, v in rep.items() if k != "problems"}, indent=1, ensure_ascii=False))
    errs = [p for p in rep["problems"] if p.get("severity") == "error"]
    infos = [p for p in rep["problems"] if p.get("severity") == "info"]
    others = [p for p in rep["problems"] if p.get("severity") not in ("error", "info")]
    print(f"problems: {len(errs)} error, {len(others)} warning, {len(infos)} info")
    for p in errs + others:
        print("  ", p)
    return 0 if rep.get("ok") else 1

if __name__ == "__main__":
    sys.exit(main())
