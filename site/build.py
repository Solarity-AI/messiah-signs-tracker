# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Build the static site into site/dist/ from data/ (no packages beyond PyYAML).

Usage: python site/build.py
Every record in data/signs/ is shown, each quote with its check label (owner decision 2026-12-12).
"""
from __future__ import annotations

import html
import json
import re
import shutil
import unicodedata
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

import sys

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
from event_dates import NOT_STATED, format_event_date, quotes_of  # noqa: E402
DIST = ROOT / "site" / "dist"
DOMAIN = "messiah-signs.solarityai.com"
BASE_URL = f"https://{DOMAIN}/"
PREVIEW = "messiah-signs-preview.png"

STATUSES = [
    ("documented", "Documented match", "✓", "Independent sources record an event matching every element of the wording"),
    ("partial", "Partial match", "◐", "Sources record an event matching some, not all, elements of the wording"),
    ("trend", "Measurable trend", "↗", "A measured trend matches the wording, with a named data source"),
    ("disputed", "Disputed", "⇄", "Adherents claim a match; scholars of the tradition disagree"),
    ("not_observed", "Not observed", "○", "No documented event matches the wording"),
    ("after_other_signs", "Placed later by the text", "⏭", "The text places it after signs not yet observed"),
    ("not_testable", "Not testable", "∞", "Symbolic, supernatural or undated wording that evidence cannot settle"),
]
STATUS = {s[0]: s for s in STATUSES}
# Strongest evidence first, as in docs/METHOD.md section 2; unknown codes go last.
STATUS_RANK = {s[0]: i for i, s in enumerate(STATUSES)}

# 1 color world per tradition: [deep, mid, accent]. No pink or magenta (Solarity rule).
WORLDS = {
    "ISL-SUN": ("#0b3b2e", "#14614a", "#7fe0b5"),
    "CHR": ("#1c2a5c", "#2f4596", "#9db8ff"),
    "JUD": ("#13355e", "#1f5a96", "#8fd0ff"),
    "ISL-SHI": ("#0d3a3f", "#176a70", "#7fe6e0"),
    "HIN": ("#5a2a0c", "#9a4a12", "#ffb36b"),
    "BUD": ("#4f3a08", "#8a6a12", "#ffd166"),
    "ZOR": ("#4a1d12", "#8a3a1e", "#ff9f6b"),
}

e = html.escape


def load() -> tuple[list[dict], dict[str, list[dict]]]:
    trads = yaml.safe_load((ROOT / "data" / "traditions.yaml").read_text(encoding="utf-8"))["traditions"]
    signs: dict[str, list[dict]] = {t["code"]: [] for t in trads}
    for f in sorted((ROOT / "data" / "signs").glob("*.json")):
        for rec in json.loads(f.read_text(encoding="utf-8")):
            signs.setdefault(rec["tradition"], []).append(rec)
    # Each tradition lists its signs by status, strongest evidence first; a stable sort keeps the file order inside 1 status.
    # Every per-tradition list (tradition cards, All signs default order, compare columns, previous/next links) uses this order.
    for lst in signs.values():
        lst.sort(key=lambda r: STATUS_RANK.get(r["status"], len(STATUSES)))
    return sorted(trads, key=lambda t: t["order"]), signs


def chip(code: str) -> str:
    _, label, icon, _ = STATUS[code]
    return f'<span class="chip chip-{code}"><span aria-hidden="true">{icon}</span> {e(label)}</span>'


VCHIP = {
    "matched": ("v-ok", "✓ Quote matches the source text"),
    "partly_matched": ("v-part", "◐ Some quotes match the source text"),
    "unmatched": ("v-bad", "⚠ Quote differs from the source text"),
    "not_checked": ("v-wait", "⏳ Quote not yet checked"),
}


# Record-level quote label: filter option text (the chip text above stays the label on each quote).
CHECKS = [
    ("matched", "Quotes match the source"),
    ("partly_matched", "Some quotes match"),
    ("unmatched", "Quote differs from the source"),
    ("not_checked", "Not yet checked"),
]

CATEGORIES = [
    ("figure", "Figures"),
    ("religious", "Religious life"),
    ("moral", "Morals"),
    ("social", "Society"),
    ("political", "Rulers and nations"),
    ("natural", "Nature and the body"),
    ("cosmic", "Cosmic signs"),
]
CATEGORY = dict(CATEGORIES)

SORTS = [
    ("", "Tradition, strongest status first"),
    ("title", "Title A to Z"),
    ("status", "Status, as in the method"),
    ("quotes", "Most quotes first"),
]


def vchip(v: str) -> str:
    cls, label = VCHIP.get(v, VCHIP["not_checked"])
    return f'<span class="vchip {cls}">{e(label)}</span>'


def dchip(ed: dict | None) -> str:
    """When the evidence item's event happened, as its note or source states it."""
    text = format_event_date(ed)
    stated = bool(ed) and not ed.get("not_stated")
    title = (f'As stated in the {"note" if ed["from"] == "note" else "source"}: “{" … ".join(quotes_of(ed))}”' if stated
             else "Neither the note nor the cited source states when this happened")
    return (f'<span class="dchip{"" if stated else " dchip-none"}" title="{e(title)}">'
            f'<span aria-hidden="true">📅</span> {"<span class=sep> · </span>".join(f"<span>{e(t)}</span>" for t in text.split(" · "))}</span>')


def when_line(s: dict) -> str:
    """The sign's dated events, each once, in order; never merged into 1 range across different events."""
    dates = [x.get("event_date") for x in s["evidence"]]
    stated = sorted({format_event_date(d): d for d in dates if d and not d.get("not_stated")}.items(),
                    key=lambda kv: (int(kv[1]["start"].lstrip("-").split("-")[0]) * (-1 if kv[1]["start"].startswith("-") else 1)
                                    if kv[1].get("start") else 99999))
    if stated:
        body = '<span class="sep"> · </span>'.join(
            f'<span class="wd">{"<span class=sep> · </span>".join(f"<span>{e(p)}</span>" for p in t.split(" · "))}</span>'
            for t, _ in stated)
    elif any(d and d.get("checked") for d in dates):
        body = f'<span class="none">{NOT_STATED} in the sources</span>'
    elif s["evidence"]:
        body = '<span class="none">date not checked yet</span>'
    else:
        body = '<span class="none">no evidence listed yet</span>'
    # Only a matched event answers "when"; for other statuses the dates belong to the evidence, not to the sign.
    label = "When" if s["status"] in ("documented", "partial", "trend", "disputed") else "Evidence dated"
    return f'<p class="when"><b><span aria-hidden="true">📅</span> {label}</b> {body}</p>'


def stated_as(ed: dict | None) -> str:
    if not ed or ed.get("not_stated"):
        return ""
    where = "the note" if ed["from"] == "note" else "the source"
    return f'<small class="asstated">“{e(" … ".join(quotes_of(ed)))}” ({where})</small>'


def sign_href(s: dict, root: str = "") -> str:
    return f'{root}sign/{s["id"]}.html'


def status_chip(sign: dict) -> str:
    prefix = '<span class="primary-label">Primary event</span> ' if sign.get("related_signs") else ""
    return prefix + chip(sign["status"])


def fold(text: str) -> str:
    """Lowercase text without accents, so a search for "sankha" finds "Saṅkha"."""
    norm = unicodedata.normalize("NFKD", text.lower())
    return " ".join("".join(c for c in norm if not unicodedata.combining(c)).split())


def sign_card(s: dict) -> str:
    if s.get("related_signs"):
        events = "".join(
            f'<li><a href="{sign_href(s)}#event-{e(event["id"])}">{e(event["title"])}</a></li>'
            for event in s["related_signs"]
        )
        return (f'<details class="sign"><summary><span class="sign-title">{e(s["title"])}</span>'
                f'{status_chip(s)}</summary><div class="sign-body"><p>Events in this record</p>'
                f'<ul>{events}</ul><p class="open-page"><a href="{sign_href(s)}">'
                'Read the sources and assessments →</a></p></div></details>')
    quotes = "".join(
        f'<blockquote><p>{e(q["text"])}</p><cite>{e(q.get("work") or q["source_id"] or "")} · {e(q["locator"])}'
        f'{" · " + e(q["grading"]) if q.get("grading") else ""}'
        f'{" · <a href=" + chr(34) + e(q["url"]) + chr(34) + " rel=noopener>source</a>" if q.get("url") else ""}</cite>'
        f'{vchip(q.get("verification", "not_checked"))}</blockquote>'
        for q in s["quotes"]
    )
    ev = "".join(f'<li>{dchip(x.get("event_date"))}<span><a href="{e(x["url"])}" rel="noopener">{e(x["source"])}</a>: '
                 f'{e(x["claim"])}</span></li>' for x in s["evidence"])
    return (
        f'<details class="sign"><summary><span class="sign-title">{e(s["title"])}</span>{chip(s["status"])}</summary>'
        f'<div class="sign-body"><p class="sum">{e(s.get("summary", ""))}</p>{quotes}<p class="reason">{e(s["status_reason"])}</p>'
        f'{"<h4>Evidence</h4><ul class=" + chr(34) + "evlist" + chr(34) + ">" + ev + "</ul>" if ev else ""}'
        f'<p class="open-page"><a href="{sign_href(s)}">Open the page for this sign →</a></p></div></details>'
    )


def main_sign_preview(sign: dict) -> str:
    # A grouped record pools evidence, but its title and status describe only the primary event.
    primary = next((event for event in sign.get("related_signs", []) if event["id"] == sign["id"]), sign)
    date = next((item["event_date"] for item in primary["evidence"]
                 if item.get("event_date") and not item["event_date"].get("not_stated")), None)
    return (f'<div class="main-sign"><div class="main-sign-heading"><span>Main sign</span>'
            f'<a href="{sign_href(sign)}">{e(sign["title"])}</a></div>'
            f'<div class="main-sign-chips">{chip(sign["status"])}{dchip(date) if date else ""}</div></div>')


def tradition_card(t: dict, signs: list[dict]) -> str:
    deep, mid, accent = WORLDS[t["code"]]
    pinned = sum(1 for s in t["sources"] if s["commit"])
    counts = {}
    for s in signs:
        counts[s["status"]] = counts.get(s["status"], 0) + 1
    state = (
        f'<span class="state state-live">✓ {len(signs)} signs · {sum(1 for x in signs if x.get("verification") == "matched")} quote-matched</span>'
        if signs
        else '<span class="state state-wait">⏳ Research running now</span>'
    )
    sources = "".join(
        f'<tr><td>{e(s["work"])}</td><td>{"✓ Pinned" if s["commit"] else "○ Not yet"}</td></tr>' for s in t["sources"]
    )
    body = "".join(sign_card(s) for s in signs) or (
        '<p class="empty">The research run for this tradition is in progress. Its signs appear here the moment it finishes.</p>'
    )
    return f"""
<article class="world" style="--deep:{deep};--mid:{mid};--accent:{accent}" id="{t['code'].lower()}">
  <details>
  <summary>
    <span class="emblem" aria-hidden="true">{t['order']}</span>
    <span class="world-head"><span class="world-name">{e(t['name'])}</span><span class="world-figure">{e(t['figure'])}</span></span>
    <span class="tiles"><span class="tile"><b>{counts.get("documented", 0)}</b><small>documented</small></span><span class="tile"><b>{counts.get("partial", 0)}</b><small>partial</small></span><span class="tile"><b>{len(signs)}</b><small>signs</small></span><span class="tile"><b>{pinned}/{len(t['sources'])}</b><small>texts pinned</small></span></span>
    {state}
  </summary>
  <div class="world-body">
    {body}
    <h4>Source texts</h4>
    <table><thead><tr><th>Text</th><th>State</th></tr></thead><tbody>{sources}</tbody></table>
  </div>
  </details>
  {main_sign_preview(signs[0]) if signs else ""}
</article>"""


def page(title: str, main: str, desc: str, path: str, root: str = "", script: str = "",
         redirect: str = "") -> str:
    canonical = e(BASE_URL + path)
    image = e(BASE_URL + PREVIEW)
    redirect_tags = (f'<meta name="robots" content="noindex,follow"><meta http-equiv="refresh" '
                     f'content="0; url={e(redirect)}">' if redirect else "")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}">
<link rel="canonical" href="{canonical}">{redirect_tags}
<meta property="og:type" content="{'article' if path.startswith('sign/') else 'website'}">
<meta property="og:site_name" content="Messiah Signs Tracker"><meta property="og:url" content="{canonical}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{image}"><meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Messiah Signs Tracker by Solarity AI">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(title)}">
<meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{image}">
<meta name="twitter:image:alt" content="Messiah Signs Tracker by Solarity AI">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;600;800&family=Newsreader:opsz,wght@6..72,500;6..72,700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{root}style.css"><link rel="icon" href="{root}logo.png"></head>
<body><header class="top"><a class="brand" href="{root or './'}"><span class="mark" aria-hidden="true">✦</span> Messiah Signs Tracker</a>
<nav><a href="{root or './'}">Traditions</a><a href="{root}signs.html">All signs</a><a href="{root}compare.html">Compare</a><a href="{root}method.html">Method</a><a href="https://github.com/Solarity-AI/messiah-signs-tracker">Data</a></nav></header>
<main>{main}</main>
<footer><p>An evidence audit. It reports what each tradition's texts say and what the historical record shows; it never says whether any religion is true.</p>
<p>Made by <a href="https://solarityai.com">Solarity AI</a> · Always Better. © 2026 Solarity AI LLC. Free to use under the <a href="https://github.com/Solarity-AI/messiah-signs-tracker/blob/main/LICENSE">Solarity AI Use License</a>.</p></footer>
{f'<script src="{root}{script}" defer></script>' if script else ""}
</body></html>"""


def index(trads: list[dict], signs: dict[str, list[dict]]) -> str:
    counts = Counter(sign["status"] for records in signs.values() for sign in records)
    total = counts.total()
    match_cards = "".join(
        f'<a href="signs.html?status={status}"><b>{counts[status]}</b>'
        f'<span class="stat-arrow" aria-hidden="true">→</span>{chip(status)}</a>'
        for status in ("documented", "partial")
    )
    legend = "".join(f'<li>{chip(c)}<span>{e(d)}</span></li>' for c, _, _, d in STATUSES)
    worlds = "".join(tradition_card(t, signs.get(t["code"], [])) for t in trads)
    main = f"""
<section class="hero">
  <p class="eyebrow">7 traditions · 1 method</p>
  <h1>What do the world's religions say comes before the end?</h1>
  <p class="lede">Each tradition's own texts name signs of the end times and of a coming figure. This site lists them side by side, quotes each sign from its source, shows whether the wording was checked, and rates each one against the historical record.</p>
  <p class="cta"><a class="button" href="signs.html">Search all {total} signs →</a></p>
  <div class="stats home-stats">
    <div><b>{len(trads)}</b><small>traditions</small></div>
    <div><b>{total}</b><small>signs listed</small></div>
    {match_cards}
  </div>
</section>
<section><h2>The 7 traditions</h2><p class="hint">Each card shows the first sign in evidence order. Open a tradition for all its signs and source texts.</p><div class="worlds">{worlds}</div></section>
<section><h2>How each sign is rated</h2><ul class="legend">{legend}</ul>
<p class="hint">"Matches the wording" means an event fits the words of the text, nothing more. <a href="method.html">Read the full method →</a></p></section>"""
    return page("Messiah Signs Tracker · End-times signs across 7 traditions", main,
                "Explore primary texts, source quotations and historical evidence behind end-times signs across 7 religious traditions.", "")


def option_list(pairs, counts: dict[str, int], all_label: str, *, include_empty: bool = False) -> str:
    opts = [f'<option value="">{e(all_label)}</option>']
    opts += [f'<option value="{e(v)}">{e(label)} ({counts.get(v, 0)})</option>'
             for v, label in pairs if include_empty or counts.get(v)]
    return "".join(opts)


def sign_row(s: dict, t: dict, n: int) -> str:
    deep, mid, accent = WORLDS[s["tradition"]]
    cat = s.get("category") or ""
    check = s.get("verification") or "not_checked"
    words = [s["id"], s["title"], s.get("summary", ""), t["name"], t["figure"], STATUS[s["status"]][1], CATEGORY.get(cat, "")]
    for event in s.get("related_signs", []):
        words.extend((event["id"], event["title"], event.get("summary", "")))
    for q in s["quotes"]:
        words += [q.get("work") or "", q["locator"], q["text"]]
    nq, nev = len(s["quotes"]), len(s["evidence"])
    return (
        f'<li class="row" style="--deep:{deep};--mid:{mid};--accent:{accent}" data-n="{n}" data-t="{e(s["tradition"])}" '
        f'data-s="{e(s["status"])}" data-c="{e(cat)}" data-v="{e(check)}" data-q="{nq}" data-title="{e(fold(s["title"]))}" '
        f'data-text="{e(fold(" ".join(words)))}">'
        f'<a class="row-link" href="{sign_href(s)}"><span class="row-title">{e(s["title"])}</span>'
        f'<span class="row-meta"><span class="dot" aria-hidden="true"></span>{e(t["name"])} · {e(s["id"])}'
        f'{" · " + e(CATEGORY[cat]) if cat in CATEGORY else ""}</span></a>'
        f'<span class="row-chips">{status_chip(s)}{vchip(check)}'
        f'<span class="row-nums"><b>{nq}</b> {"quote" if nq == 1 else "quotes"} · <b>{nev}</b> {"source" if nev == 1 else "sources"}</span></span></li>'
    )


def explorer(trads: list[dict], signs: dict[str, list[dict]]) -> str:
    by_code = {t["code"]: t for t in trads}
    flat = [s for t in trads for s in signs.get(t["code"], [])]
    total = len(flat)
    count = lambda key, default="": {v: sum(1 for s in flat if (s.get(key) or default) == v) for v in {(s.get(key) or default) for s in flat}}
    rows = "".join(sign_row(s, by_code[s["tradition"]], i) for i, s in enumerate(flat))
    main = f"""
<section class="hero compact"><p class="eyebrow">All signs</p><h1>Search every sign</h1>
<p class="lede">Filter the {total} signs by tradition, status, category or quote check. The address keeps your filters, so a link shares the same view.</p></section>
<section class="explorer">
<form class="filters" id="filters" role="search" aria-label="Search and filter signs" hidden>
  <label class="f-q"><span>Search</span><input type="search" name="q" placeholder="A word, a name or a verse, e.g. Dajjal or 24:7" autocomplete="off"></label>
  <details class="more" open><summary>Filters and sorting <span data-active></span></summary><div class="more-grid">
  <label><span>Tradition</span><select name="tradition">{option_list([(t["code"], t["name"]) for t in trads], count("tradition"), "All 7 traditions")}</select></label>
  <label><span>Status</span><select name="status">{option_list([(c, l) for c, l, _, _ in STATUSES], count("status"), "All statuses", include_empty=True)}</select></label>
  <label><span>Category</span><select name="category">{option_list(CATEGORIES, count("category"), "All categories")}</select></label>
  <label><span>Quote check</span><select name="check">{option_list(CHECKS, count("verification", "not_checked"), "All checks")}</select></label>
  <label><span>Sort by</span><select name="sort">{"".join(f'<option value="{v}">{e(l)}</option>' for v, l in SORTS)}</select></label>
  </div></details>
</form>
<p class="count"><span aria-live="polite"><b data-shown>{total}</b> of {total} signs</span><button type="reset" form="filters" class="button ghost" hidden>Clear filters</button></p>
<ol class="results">{rows}</ol>
<p class="none" hidden>No sign matches these filters. <a href="signs.html">Clear filters</a></p>
</section>"""
    return page(f"All {total} signs · Messiah Signs Tracker", main,
                "Search and filter end-times signs from 7 religious traditions by status, category, primary text and quote check.",
                "signs.html", script="app.js")


def assessment(s: dict, accent: str, grouped: bool = False, primary: bool = False) -> str:
    _, label, _, desc = STATUS[s["status"]]
    heading = "h3" if grouped else "h2"
    check = s.get("verification") or "not_checked"
    quotes = "".join(
        f'<blockquote><p>{e(q["text"])}</p><cite>{e(q.get("work") or q["source_id"] or "")} · {e(q["locator"])}'
        f'{" · " + e(q["grading"]) if q.get("grading") else ""}'
        f'{" · <a href=" + chr(34) + e(q["url"]) + chr(34) + " rel=noopener>source</a>" if q.get("url") else ""}</cite>'
        f'{vchip(q.get("verification", "not_checked"))}</blockquote>'
        for q in s["quotes"]
    )
    ev = "".join(
        f'<tr><td>{dchip(x.get("event_date"))}{stated_as(x.get("event_date"))}</td>'
        f'<td><a href="{e(x["url"])}" rel="noopener">{e(x["source"])}</a>{"<small>published " + e(x["date"]) + "</small>" if x.get("date") else ""}</td>'
        f'<td>{e(x["claim"])}</td></tr>'
        for x in s["evidence"]
    )
    rv = s.get("review") or {}
    review = (
        f'<tr><td>Quote check</td><td>{vchip(check)}</td></tr>'
        f'<tr><td>Claude audit</td><td>{e(str(rv["claude_audit"])) if rv.get("claude_audit") else "⏳ Not yet audited"}</td></tr>'
        f'<tr><td>Owner sign-off</td><td>{e(str(rv["owner_signoff"])) if rv.get("owner_signoff") else "⏳ Not yet signed off"}</td></tr>'
    )
    if rv.get("audit_note"):
        review += f'<tr><td>Audit note</td><td>{e(rv["audit_note"])}</td></tr>'
    return f"""
<div class="card"><{heading}>{'Primary event status' if primary else 'Status'} · {e(label)}</{heading}><p class="hint">{e(desc)}.</p><p class="reason">{e(s['status_reason'])}</p></div>
<div class="card" style="--accent:{accent}"><{heading}>What the texts say</{heading}>{quotes}</div>
<div class="card"><{heading}>Evidence</{heading}>{f'<table class="evtable"><thead><tr><th>When it happened</th><th>Source</th><th>What it records</th></tr></thead><tbody>{ev}</tbody></table>' if ev else '<p class="hint">No evidence source is listed for this sign yet.</p>'}</div>
<div class="card"><{heading}>Review</{heading}><table><tbody>{review}</tbody></table></div>"""


def sign_page(s: dict, t: dict, prev: dict | None, nxt: dict | None) -> str:
    deep, mid, accent = WORLDS[s["tradition"]]
    cat = s.get("category") or ""
    events = s.get("related_signs") or []
    if events:
        links = "".join(f'<li><a href="#event-{e(event["id"])}">{e(event["title"])}</a></li>' for event in events)
        body = f'<nav class="card" aria-label="Events in this record"><h2>Events in this record</h2><ul>{links}</ul></nav>'
        for event in events:
            primary = event["id"] == s["id"]
            role = "Primary event" if primary else "Related event"
            body += (f'<section class="event-record prose" id="event-{e(event["id"])}">'
                     f'<div><p class="eyebrow">{role} · {e(event["id"])}</p><h2>{e(event["title"])}</h2>'
                     f'<p>{e(event.get("summary", ""))}</p>{when_line(event)}</div>'
                     f'{assessment(event, accent, grouped=True, primary=primary)}</section>')
        intro = f'<p class="lede">This record brings together {len(events)} events. Each has its own sources and assessment.</p>'
    else:
        body = assessment(s, accent)
        intro = when_line(s) + (f'<p class="lede">{e(s["summary"])}</p>' if s.get("summary") else "")
    trail = "".join(
        f'<a class="pn {cls}" href="{x["id"]}.html"><small>{word}</small>{e(x["title"])}</a>' if x else '<span></span>'
        for x, cls, word in ((prev, "prev", "← Previous"), (nxt, "next", "Next →"))
    )
    main = f"""
<nav class="crumbs" aria-label="Breadcrumb"><a href="../signs.html">All signs</a> › <a href="../signs.html?tradition={e(t['code'])}">{e(t['name'])}</a> › <span>{e(s['id'])}</span></nav>
<section class="hero small sign-hero" style="--deep:{deep};--mid:{mid};--accent:{accent}">
  <p class="eyebrow">{e(t['name'])}{" · " + e(CATEGORY[cat]) if cat in CATEGORY else ""} · {e(s['id'])}</p>
  <h1>{e(s['title'])}</h1>
  <p class="chips">{status_chip(s)}{vchip(s.get("verification") or "not_checked")}</p>
  {intro}
</section>
<section class="prose">
{body}
</section>
<nav class="pager" aria-label="Other signs of {e(t['name'])}">{trail}</nav>"""
    return page(f"{s['title']} · {t['name']} · Messiah Signs Tracker", main,
                (s.get("summary") or s["status_reason"])[:300], sign_href(s), root="../")


def alias_page(event: dict, group: dict) -> str:
    target = f'{group["id"]}.html#event-{event["id"]}'
    title = f'{event["title"]} · Messiah Signs Tracker'
    desc = f'Read this event and its sources in the shared record for {group["title"]}.'
    body = (f'<section class="hero small"><h1>{e(event["title"])}</h1><p>{e(desc)}</p>'
            f'<p><a href="{e(target)}">Open this event and its assessment →</a></p></section>')
    return page(title, body, desc, sign_href(group), root="../", redirect=target)


# Shared themes for the comparison page. A sign joins a theme when its category is listed or its title (or, for
# the words marked "title or summary", its summary) contains one of the words: plain rules shown on the page, no hand-picked IDs.
THEMES = [
    {
        "id": "moral-decline", "name": "Moral decline", "icon": "⚖",
        "intro": "Texts describe injustice, deceit, disrespect or other wrongdoing spreading among people.",
        "categories": [],
        "title": ["injustice", "unjust", "deceit", "wrongdoing", "wickedness", "lawlessness", "disrespect",
                  "corruption", "greed", "plunder", "alcohol"],
        "summary": [],
    },
    {
        "id": "wars", "name": "Wars and armies", "icon": "⚔",
        "intro": "Texts describe wars, battles, armies on the move or the end of war.",
        "categories": [],
        "title": ["war", "wars", "battle", "army", "armies", "armed", "attack", "attacking", "sword"],
        "summary": ["war", "wars", "warfare", "battle", "battles", "army", "armies", "armed", "swords", "weapons"],
    },
    {
        "id": "false-messiahs", "name": "False messiahs and deceivers", "icon": "⚠",
        "intro": "Texts warn of false messiahs, false prophets, antichrists or a great deceiver.",
        "categories": [],
        "title": ["false messiah", "false messiahs", "false prophet", "false prophets", "false christs", "rival messiahs",
                  "antichrist", "antichrists", "dajjal", "deceiver"],
        "summary": [],
    },
    {
        "id": "cosmic", "name": "Cosmic signs", "icon": "✦",
        "intro": "Texts describe signs in the sky or a change to the order of the world itself.",
        "categories": ["cosmic"],
        "title": ["sun", "suns", "moon", "star", "stars", "eclipse", "eclipses", "sky"],
        "summary": [],
    },
    {
        "id": "famine-plague-earthquakes", "name": "Famine, plague and earthquakes", "icon": "↯",
        "intro": "Texts mention famine, disease, failing crops or earthquakes, some of them to say these end.",
        "categories": [],
        "title": ["famine", "famines", "drought", "plague", "epidemic", "earthquake", "earthquakes", "locusts", "crops"],
        "summary": [],
    },
    {
        "id": "dead-rise", "name": "The dead rise", "icon": "☀",
        "intro": "Texts describe the dead returning to life before or at the end.",
        "categories": [],
        "title": ["dead", "risen", "resurrection"],
        "summary": [],
    },
]


def _words_rx(words: list[str]) -> re.Pattern | None:
    return re.compile(r"\b(" + "|".join(re.escape(w) for w in words) + r")\b", re.I) if words else None


for _t in THEMES:
    _t["title_rx"], _t["summary_rx"] = _words_rx(_t["title"]), _words_rx(_t["summary"])


def themes_of(s: dict) -> list[str]:
    out = []
    events = s.get("related_signs") or [s]
    for t in THEMES:
        if any(event.get("category") in t["categories"]
               or (t["title_rx"] and t["title_rx"].search(event["title"]))
               or (t["summary_rx"] and t["summary_rx"].search(event.get("summary", ""))) for event in events):
            out.append(t["id"])
    return out


def theme_card(th: dict, trads: list[dict], signs: dict[str, list[dict]]) -> str:
    hits = {t["code"]: [s for s in signs.get(t["code"], []) if th["id"] in themes_of(s)] for t in trads}
    total = sum(len(v) for v in hits.values())
    present = sum(1 for v in hits.values() if v)
    tiles, cols = [], []
    for t in trads:
        deep, mid, accent = WORLDS[t["code"]]
        lst = hits[t["code"]]
        style = f"--deep:{deep};--mid:{mid};--accent:{accent}"
        tiles.append(f'<span class="ttile{" zero" if not lst else ""}" style="{style}"><b>{len(lst)}</b><small>{e(t["name"])}</small></span>')
        items = "".join(f'<li><a href="{sign_href(s)}">{e(s["title"])}</a> {status_chip(s)}</li>' for s in lst)
        cols.append(
            f'<div class="tcol" style="{style}"><h4><span class="dot" aria-hidden="true"></span>{e(t["name"])} <small>{len(lst)}</small></h4>'
            + (f"<ul>{items}</ul>" if lst else '<p class="hint">No sign in the current data matches this theme\'s rule.</p>')
            + "</div>"
        )
    rule = []
    if th["categories"]:
        rule.append("its category is " + ", ".join(f"<b>{e(CATEGORY[c])}</b>" for c in th["categories"]))
    rule.append("its title contains " + ", ".join(f"<q>{e(w)}</q>" for w in th["title"]))
    if th["summary"]:
        rule.append("its summary contains " + ", ".join(f"<q>{e(w)}</q>" for w in th["summary"]))
    return f"""
<details class="theme" id="{th['id']}">
  <summary>
    <span class="theme-head"><span class="theme-icon" aria-hidden="true">{th['icon']}</span><span><span class="theme-name">{e(th['name'])}</span>
    <span class="theme-sub"><b>{total}</b> signs · in <b>{present}</b> of {len(trads)} traditions</span></span></span>
    <span class="ttiles">{"".join(tiles)}</span>
  </summary>
  <div class="theme-body">
    <p class="theme-intro">{e(th['intro'])}</p>
    <div class="tcols">{"".join(cols)}</div>
    <p class="rule"><b>How signs join this theme:</b> a sign is listed when {" or ".join(rule)} (whole words, any case).</p>
  </div>
</details>"""


def compare(trads: list[dict], signs: dict[str, list[dict]]) -> str:
    cards = "".join(theme_card(th, trads, signs) for th in THEMES)
    total = sum(len(v) for v in signs.values())
    themed = sum(1 for v in signs.values() for s in v if themes_of(s))
    main = f"""
<section class="hero compact hero-split"><div><p class="eyebrow">Compare</p><h1>Shared themes across the 7 traditions</h1>
<p class="lede">Several traditions describe similar signs: moral decline, wars, false messiahs, signs in the sky. Each theme shows all 7 traditions, how many of their signs fit it, and links to each sign.</p>
<p class="note">A shared theme is a likeness in wording only; it does not mean the traditions agree or that any sign has come true.</p></div>
<div class="stats"><div><b>{len(THEMES)}</b><small>shared themes</small></div><div><b>{themed}</b><small>of {total} signs fit 1 or more</small></div></div></section>
<section class="compare">
<div class="themes">{cards}</div>
<p class="hint">Each theme uses the word rules shown on its card. A record with multiple events counts once when any of its events meets the rule.</p>
</section>"""
    return page("Compare shared themes · Messiah Signs Tracker", main,
                "Compare shared themes across 7 religious traditions, including moral decline, wars, false messiahs and signs in the sky.",
                "compare.html")


def method() -> str:
    rows = "".join(f"<tr><td>{chip(c)}</td><td>{e(d)}</td></tr>" for c, _, _, d in STATUSES)
    main = f"""
<section class="hero small"><p class="eyebrow">Method</p><h1>How a sign gets its status</h1>
<p class="lede">The rules every record follows, and how each quote is checked.</p></section>
<section class="prose">
<details class="card" open><summary>Stance: an evidence audit</summary><p>The site reports what each tradition's texts say and what historians record. It never states or implies that any religion, prophecy or messianic claim is true or false. It names claimants, living or dead, and always presents their identification as a claim.</p></details>
<details class="card" open><summary>The 7 statuses</summary><table><thead><tr><th>Status</th><th>When it applies</th></tr></thead><tbody>{rows}</tbody></table></details>
<details class="card" open><summary>Every quote is checked by a script</summary><table><thead><tr><th>Step</th><th>Rule</th></tr></thead><tbody>
<tr><td>Find</td><td>AI deep research proposes each sign, its passages, its status and its evidence</td></tr>
<tr><td>Quote</td><td>A script compares each quote with a pinned copy of the source, fixed to 1 version with a fingerprint</td></tr>
<tr><td>Match</td><td>Only spacing, Unicode form and Arabic or Hebrew vowel marks may differ</td></tr>
<tr><td>Rate</td><td>Each status needs independent historical sources, with links</td></tr>
<tr><td>Label</td><td>Every quote shows its check: matches the source text, differs from it, or not yet checked (no pinned text yet)</td></tr>
<tr><td>Review</td><td>Signs are published as soon as research finishes, then audited and signed off; scholar review is planned</td></tr>
</tbody></table></details>
<details class="card"><summary>Full rules and data</summary><p>The complete rule book is <a href="https://github.com/Solarity-AI/messiah-signs-tracker/blob/main/docs/METHOD.md">METHOD.md</a>; every record, source text and check script is in the <a href="https://github.com/Solarity-AI/messiah-signs-tracker">public repository</a>.</p></details>
</section>"""
    return page("How signs and sources are assessed · Messiah Signs Tracker", main,
                "Read the definitions of the 7 evidence statuses, how source quotations are checked and how reviews are recorded.", "method.html")


def main() -> None:
    trads, signs = load()
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    canonical_paths = {
        "": index(trads, signs),
        "method.html": method(),
        "signs.html": explorer(trads, signs),
        "compare.html": compare(trads, signs),
    }
    aliases = {}
    (DIST / "sign").mkdir()
    by_code = {t["code"]: t for t in trads}
    for code, recs in signs.items():
        for i, s in enumerate(recs):
            prev = recs[i - 1] if i > 0 else None
            nxt = recs[i + 1] if i + 1 < len(recs) else None
            path = sign_href(s)
            if path in canonical_paths:
                raise ValueError(f"Duplicate sign page {path}")
            canonical_paths[path] = sign_page(s, by_code[code], prev, nxt)
            for event in s.get("related_signs", []):
                if event["id"] != s["id"]:
                    old_path = sign_href(event)
                    if old_path in aliases:
                        raise ValueError(f"Alias has multiple destinations: {old_path}")
                    aliases[old_path] = alias_page(event, s)
    if aliases.keys() & canonical_paths.keys():
        raise ValueError("An alias would overwrite a current sign page")
    for path, markup in (canonical_paths | aliases).items():
        (DIST / (path or "index.html")).write_text(markup, encoding="utf-8")
    sitemap = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for path in sorted(canonical_paths):
        ET.SubElement(ET.SubElement(sitemap, "url"), "loc").text = BASE_URL + path
    ET.ElementTree(sitemap).write(DIST / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    (DIST / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}sitemap.xml\n", encoding="utf-8")
    shutil.copy(ROOT / "site" / "style.css", DIST / "style.css")
    shutil.copy(ROOT / "site" / "app.js", DIST / "app.js")
    shutil.copy(ROOT / "docs" / "assets" / "solarity-ai-logo.png", DIST / "logo.png")
    shutil.copy(ROOT / "docs" / "assets" / PREVIEW, DIST / PREVIEW)
    (DIST / "CNAME").write_text(DOMAIN + "\n", encoding="utf-8")
    (DIST / ".nojekyll").write_text("", encoding="utf-8")
    n = sum(len(v) for v in signs.values())
    print(f"✅ site built: {len(trads)} traditions, {n} signs, {len(aliases)} former sign links, {len(canonical_paths)} sitemap URLs → site/dist")


if __name__ == "__main__":
    main()
