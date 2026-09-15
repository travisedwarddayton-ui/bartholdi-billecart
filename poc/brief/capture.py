#!/usr/bin/env python3
"""Capture the running pilot for the brief's tool page: a real screenshot, never a drawing.

Runs on the host with the browser venv (`~/.venvs/browser/bin/python -m poc.brief.capture`),
because the pilot's image has no browser. Chromium renders on the AMD iGPU through ANGLE
(Mesa EGL, `--use-angle=gl-egl`): a real GPU that leaves the 4090 to the resident model.
The renderer string is asserted and recorded; SwiftShader (the silent CPU fallback) refuses.
Measured 2026-09-15: with Playwright 1.61 the older `--use-angle=gl` recipe lands on
SwiftShader whatever the EGL vendor; `gl-egl` plus the GPU sandbox off is what takes.

Writes poc/brief/mockup/{cockpit_UK.png, club_UK.png, cards_UK.png} and CAPTURE_RECORD.json
(url, time, renderer, viewport, role, the ingest run the cockpit showed, sha256 per file).
The graph's mockup node reads the record; the PNG bytes are part of inputs_sha.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib
import sys
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "mockup"
URL = os.environ.get("BILLECART_COCKPIT_URL", "https://deathstar.tail944d3b.ts.net:8447")
ROLE = os.environ.get("BILLECART_CAPTURE_ROLE", "reviewer")
ENV_FILE = pathlib.Path.home() / ".config/billecart-cockpit/env"
GPU_ENV = {"__EGL_VENDOR_LIBRARY_FILENAMES": "/usr/share/glvnd/egl_vendor.d/50_mesa.json"}
GPU_ARGS = ["--use-gl=angle", "--use-angle=gl-egl", "--enable-gpu", "--ignore-gpu-blocklist",
            "--disable-gpu-sandbox", "--no-sandbox", "--disable-dev-shm-usage"]
WIDTH, HEIGHT, DPR = 1440, 900, 2


def password(role: str) -> str:
    key = f"BILLECART_{role.upper()}_PW"
    if os.environ.get(key):
        return os.environ[key]
    for line in ENV_FILE.read_text().splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')
    sys.exit(f"no {key} in the environment or {ENV_FILE}")


def sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    os.environ.update(GPU_ENV)
    from playwright.sync_api import sync_playwright
    market = os.environ.get("BILLECART_MARKET", "UK")
    OUT.mkdir(exist_ok=True)
    health = json.loads(urllib.request.urlopen(URL + "/healthz", timeout=15).read())
    with sync_playwright() as p:
        b = p.chromium.launch(args=GPU_ARGS)
        ctx = b.new_context(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=DPR, locale="fr-FR")
        pg = ctx.new_page()
        pg.goto(URL + "/", wait_until="load", timeout=60000)
        renderer = pg.evaluate("""() => { const c=document.createElement('canvas'); const gl=c.getContext('webgl'); if(!gl) return 'no-webgl';
            const d=gl.getExtension('WEBGL_debug_renderer_info'); return d? gl.getParameter(d.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER); }""")
        print("renderer:", renderer, flush=True)
        if "SwiftShader" in renderer or renderer == "no-webgl":
            sys.exit("refusing to capture on SwiftShader: the GPU did not take")
        r = ctx.request.post(URL + "/login", data={"role": ROLE, "password": password(ROLE)})
        if r.status != 200:
            sys.exit(f"login as {ROLE} failed: HTTP {r.status} {r.text()[:200]}")
        pg.goto(URL + "/", wait_until="networkidle", timeout=60000)
        pg.wait_for_selector("#cards .card", timeout=60000)
        pg.wait_for_selector("#clubSummary .clubstats", timeout=60000)
        pg.wait_for_function("document.querySelectorAll('.leaflet-tile-loaded').length >= 6", timeout=60000)
        pg.wait_for_timeout(2500)
        files = {}
        hero = OUT / f"cockpit_{market}.png"
        pg.screenshot(path=str(hero), full_page=False)
        files[hero.name] = sha(hero)
        for sel, name in (("#club", f"club_{market}.png"), ("#cards", f"cards_{market}.png")):
            path = OUT / name
            pg.locator(sel).screenshot(path=str(path))
            files[name] = sha(path)
        n_cards = pg.locator("#cards .card").count()
        b.close()
    rec = {"url": URL, "role": ROLE, "captured_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
           "renderer": renderer, "viewport": [WIDTH, HEIGHT], "device_scale_factor": DPR, "cards_on_screen": n_cards,
           "ingest_run_id": health.get("ingest", {}).get("run_id"), "healthz": health, "files": files,
           "how": "Playwright Chromium on the AMD iGPU via ANGLE gl-egl; reviewer session through POST /login; "
                  "viewport screenshot plus the club and cards panels"}
    (OUT / "CAPTURE_RECORD.json").write_text(json.dumps(rec, indent=2), "utf-8")
    print(json.dumps({k: v for k, v in rec.items() if k != "healthz"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
