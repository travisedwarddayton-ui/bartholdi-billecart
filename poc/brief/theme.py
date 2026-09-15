"""Palette and type from a brand's own stylesheet (design 5.6).

General for any stylesheet: count every colour literal, split chromatic from neutral
in HSL, and assign roles by frequency and lightness. Fonts come from the `body` and
heading rules, with an open licence substitute recorded when the family is not on disk.
Pure functions; the graph node calls `extract()` and records the source sha.
"""
from __future__ import annotations

import colorsys
import hashlib
import pathlib
import re

FONTS = pathlib.Path(__file__).resolve().parent / "fonts"

# family as the stylesheet names it -> (family we ship, why)
SUBSTITUTES = {
    "source sans": ("Source Sans 3", "the site's 'Source Sans' (Source Sans Pro on Google Fonts); Source Sans 3 is its current release, SIL OFL"),
    "source sans light": ("Source Sans 3", "same family, weight 300"),
    "source sans bold": ("Source Sans 3", "same family, weight 700"),
    "melior": ("Source Serif 4", "Melior is a licensed Linotype face not on this machine; Source Serif 4 is the same foundry family's open serif, SIL OFL"),
    "melior bold": ("Source Serif 4", "same, weight 600"),
}

HEX = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
RGB = re.compile(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)")


def _expand(h: str) -> str:
    h = h.lower()
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return "#" + h


def _hsl(hexcol: str) -> tuple[float, float, float]:
    r, g, b = (int(hexcol[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360, s, l


def colour_counts(css: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for m in HEX.finditer(css):
        counts[_expand(m.group(1))] = counts.get(_expand(m.group(1)), 0) + 1
    for m in RGB.finditer(css):
        col = "#%02x%02x%02x" % tuple(int(m.group(i)) for i in (1, 2, 3))
        counts[col] = counts.get(col, 0) + 1
    return counts


def palette(counts: dict[str, int]) -> dict[str, str]:
    chroma, neutral = [], []
    for col, n in counts.items():
        h, s, l = _hsl(col)
        (chroma if (s >= 0.25 and 0.15 <= l <= 0.85) else neutral).append((col, n, h, s, l))
    chroma.sort(key=lambda t: (-t[1], t[0]))
    neutral.sort(key=lambda t: (-t[1], t[0]))
    if not chroma or not neutral:
        raise ValueError("stylesheet has no chromatic or no neutral colours; cannot build a palette")
    accent = chroma[0]
    soft = next((c for c in chroma[1:] if abs(c[2] - accent[2]) <= 40 and c[4] > accent[4]), None)
    common = [c for c in neutral if c[1] >= 3] or neutral
    ink = min(common, key=lambda t: t[4])
    paper = max(common, key=lambda t: t[4])
    muted = min(common, key=lambda t: abs(t[4] - 0.5))
    rule = min(common, key=lambda t: abs(t[4] - 0.8))
    light_neutrals = [c for c in neutral if 0.86 <= c[4] < paper[4]]
    wash = max(light_neutrals, key=lambda t: (t[1], t[4])) if light_neutrals else rule
    tints = [c for c in counts if _hsl(c)[2] > 0.85 and _hsl(c)[1] >= 0.15]
    wash_warm = min(tints, key=lambda c: abs(_hsl(c)[0] - accent[2])) if tints else wash[0]
    return {"accent": accent[0], "accent_soft": (soft or accent)[0], "ink": ink[0], "paper": paper[0],
            "muted": muted[0], "rule": rule[0], "wash": wash[0], "wash_warm": wash_warm}


def fonts(css: str) -> dict[str, dict]:
    def family_of(selector_re: str) -> str:
        m = re.search(selector_re + r"[^{]*\{[^}]*?font-family:\s*([^;}]+)", css, re.S)
        if not m:
            return ""
        fam = m.group(1).split(",")[0].strip().strip("'\"")
        return fam
    body = family_of(r"(?m)^body")
    heading = family_of(r"(?m)^h1\b")
    out = {}
    for role, fam in (("body", body), ("heading", heading)):
        key = fam.lower().strip()
        ship, why = SUBSTITUTES.get(key, (fam, "as named on the site"))
        files = sorted(p.name for p in FONTS.glob(ship.replace(" ", "") + "-*.ttf"))
        out[role] = {"site_family": fam, "family": ship, "substitute_for": None if ship == fam else fam,
                     "why": why, "files": files}
    return out


def extract(css_path: pathlib.Path) -> dict:
    css = css_path.read_text("utf-8", "replace")
    counts = colour_counts(css)
    return {"source": css_path.name, "source_sha256": hashlib.sha256(css_path.read_bytes()).hexdigest(),
            "palette": palette(counts), "fonts": fonts(css),
            "top_colours": sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:12]}
