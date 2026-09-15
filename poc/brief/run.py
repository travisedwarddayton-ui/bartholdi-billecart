"""CLI: build the CXO brief once. `python -m poc.brief.run [--market UK]`. Exit 0 when every gate passed, 2 otherwise."""
import argparse, json, sys
from . import graph


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--market", default="UK")
    a = ap.parse_args()
    rep = graph.run(a.market)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("problems", "gates")}, indent=1, ensure_ascii=False))
    for name, g in rep["gates"].items():
        print(f"gate {name:14s} {'ok' if g['ok'] else 'FAIL'}" + ("" if g["ok"] else f"  {json.dumps(g['findings'], ensure_ascii=False)[:1500]}"))
    for p in rep.get("problems", []):
        print("  ", p)
    return 0 if rep.get("ok") else 2


if __name__ == "__main__":
    sys.exit(main())
