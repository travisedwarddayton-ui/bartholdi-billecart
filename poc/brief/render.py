"""HTML and PDF for the brief (design 5.7). Deterministic: the only date in the file is `as_of`."""
from __future__ import annotations

import hashlib
import html
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
TEMPLATES = HERE / "templates"
FONTS = HERE / "fonts"


def esc(s: str) -> str:
    return html.escape(s, quote=False)


def css_text(theme: dict, scale: float) -> str:
    css = (TEMPLATES / "brief.css").read_text("utf-8")
    pal = theme["palette"]
    subs = {"fonts_dir": FONTS.as_uri(), "scale": f"{scale:.4f}", "body_font": theme["fonts"]["body"]["family"],
            "heading_font": theme["fonts"]["heading"]["family"], **pal}
    for k, v in subs.items():
        css = css.replace("{{" + k + "}}", v)
    return css


def _tag(c: dict) -> str:
    return f' <span class="tag">{esc(c["tag"])}</span>' if c.get("tag") else ""


def _p(c: dict) -> str:
    return f'<p>{esc(c["text_rendered"])}{_tag(c)}</p>'


def _quote(c: dict) -> str:
    return (f'<div class="quote"><p class="q">“{esc(c["text_rendered"])}”</p>'
            f'<div class="a">{esc(c.get("attribution", ""))}</div></div>')


def _stats(cs: list[dict]) -> str:
    if not cs:
        return ""
    inner = "".join(f'<div class="stat"><div class="n">{esc(c["text_rendered"])}</div><div class="l">{esc(c.get("label", ""))}</div></div>' for c in cs)
    return f'<div class="stats">{inner}</div>'


def _blocks(cs: list[dict]) -> str:
    out = []
    for c in cs:
        if c.get("slot") == "sensitivity":
            continue
        head = f'<h3>{esc(c["heading"])}</h3>' if c.get("heading") else ""
        body = _quote(c) if c["kind"] == "quote" else _p(c)
        out.append(f'<div class="block">{head}{body}</div>')
    return "".join(out)


def _sensitivity(cs: list[dict], heading: str) -> str:
    if not cs:
        return ""
    rows = "".join(f'<tr><td class="n">{esc(c["cells"][0])}</td><td>{esc(c["cells"][1])}</td><td>{esc(c["cells"][2])}</td></tr>'
                   for c in cs)
    return (f'<div class="block"><h3>{esc(heading)}</h3><table class="sens"><thead><tr><th>Venues that join</th>'
            f'<th>Subscription per month</th><th>Per year</th></tr></thead><tbody>{rows}</tbody></table></div>')


def _guard(cs: list[dict]) -> str:
    if not cs:
        return ""
    return '<div class="guard">' + "".join(f'<div><b>{esc(c["label"])}</b>{esc(c["text_rendered"])}</div>' for c in cs) + "</div>"


MOCKUP = HERE / "mockup"


def _shot(c: dict, cls: str) -> str:
    src = (MOCKUP / c["image"]).as_uri()
    return (f'<figure class="{cls}"><img src="{src}" alt=""><figcaption>{esc(c["text_rendered"])}</figcaption></figure>')


def build_html(pages: list[dict], claims: list[dict], theme: dict, scale: float, as_of: str, footer_note: str) -> str:
    by_page: dict[str, list[dict]] = {}
    for c in claims:
        by_page.setdefault(c["page"], []).append(c)
    sections = []
    for i, pg in enumerate(pages, start=1):
        cs = sorted(by_page.get(pg["page"], []), key=lambda c: c["order"])
        slot = lambda name: [c for c in cs if c.get("slot") == name]
        lede = slot("lede")
        quote_top = slot("quote_top")
        stats = slot("stat")
        left = [c for c in cs if c.get("slot") in ("body", "cost_basis", "model", "comparable")]
        right = [c for c in cs if c.get("slot") in ("body_right", "timeline", "risk", "quote")]
        sens = slot("sensitivity")
        guard = slot("guard")
        aside = slot("aside")
        foot = slot("foot")
        hero = slot("shot_hero")
        side = slot("shot_side")
        captions = slot("caption")
        two_col = bool(right) or bool(sens)
        if hero or side:
            main = ("".join(_shot(c, "shot hero") for c in hero)
                    + f'<div class="cols"><div class="col narrow">{"".join(_shot(c, "shot side") for c in side)}</div>'
                    f'<div class="col">{_blocks(captions)}</div></div>')
        elif two_col:
            main = (f'<div class="cols"><div class="col">{_blocks(left)}</div>'
                    f'<div class="col">{_sensitivity(sens, pg.get("sensitivity_heading", "Sensitivity"))}{_blocks(right)}</div></div>')
        else:
            main = _blocks(left)
        sec = (f'<section class="page" id="sec-{pg["page"]}">'
               f'<div class="foot">{"".join(esc(c["text_rendered"]) + " " for c in foot)}{esc(footer_note)}</div>'
               f'<div class="head"><span class="kicker">{esc(pg["kicker"])}</span><span class="brand">Billecart Lovers · United Kingdom pilot</span></div>'
               f'<h1>{esc(pg["title"])}</h1>'
               + "".join(_quote(c) for c in quote_top)
               + "".join(f'<p class="lede">{esc(c["text_rendered"])}</p>' for c in lede)
               + _stats(stats) + main + _guard(guard)
               + "".join(f'<div class="aside">{esc(c["text_rendered"])}{_tag(c)}</div>' for c in aside)
               + '</section>')
        sections.append(sec)
    return ("<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<title>Billecart Lovers, United Kingdom pilot: the brief</title>"
            f"<meta name=\"dcterms.created\" content=\"{as_of}\"><meta name=\"dcterms.modified\" content=\"{as_of}\">"
            "<meta name=\"author\" content=\"Bartholdi Labs\">"
            "</head><body>" + "".join(sections) + "</body></html>")


def to_pdf(html_text: str, css: str, out_path: pathlib.Path) -> tuple[bytes, int, dict[str, int], list[str]]:
    """Returns (pdf bytes, page count, anchor -> page, embedded font names).

    One FontConfiguration is passed to BOTH the stylesheet and the render: without it
    WeasyPrint 70 keeps the @font-face fonts in a font map the document never sees and
    falls back to the system serif and sans without a warning (Noto on the host, DejaVu
    in the image; found 2026-09-15 with pdffonts). The embedded names are read from an
    uncompressed copy so a gate can refuse a fallback.
    """
    import re
    from weasyprint import CSS, HTML
    from weasyprint.text.fonts import FontConfiguration
    fc = FontConfiguration()
    doc = HTML(string=html_text, base_url=str(HERE)).render(stylesheets=[CSS(string=css, font_config=fc)], font_config=fc)
    anchors: dict[str, int] = {}
    for i, page in enumerate(doc.pages, start=1):
        for a in page.anchors:
            anchors.setdefault(a, i)
    pdf = doc.write_pdf()
    plain = doc.write_pdf(uncompressed_pdf=True)
    embedded = sorted({m.decode("latin-1").split("+", 1)[-1] for m in re.findall(rb"/BaseFont /([^\s/>]+)", plain)})
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(pdf)
    return pdf, len(doc.pages), anchors, embedded


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()
