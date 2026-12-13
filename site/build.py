# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Build the static site into site/dist/ from data/ (no packages beyond PyYAML).

Usage: python site/build.py
Every record in data/signs/ is shown, each quote with its check label (owner decision 2026-12-12).
"""
from __future__ import annotations

import html
import json
import shutil
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "site" / "dist"
DOMAIN = "messiah-signs.solarityai.com"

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


def vchip(v: str) -> str:
    cls, label = VCHIP.get(v, VCHIP["not_checked"])
    return f'<span class="vchip {cls}">{e(label)}</span>'


def sign_card(s: dict) -> str:
    quotes = "".join(
        f'<blockquote><p>{e(q["text"])}</p><cite>{e(q.get("work") or q["source_id"] or "")} · {e(q["locator"])}'
        f'{" · " + e(q["grading"]) if q.get("grading") else ""}'
        f'{" · <a href=" + chr(34) + e(q["url"]) + chr(34) + " rel=noopener>source</a>" if q.get("url") else ""}</cite>'
        f'{vchip(q.get("verification", "not_checked"))}</blockquote>'
        for q in s["quotes"]
    )
    ev = "".join(f'<li><a href="{e(x["url"])}" rel="noopener">{e(x["source"])}</a>: {e(x["claim"])}</li>' for x in s["evidence"])
    return (
        f'<details class="sign"><summary><span class="sign-title">{e(s["title"])}</span>{chip(s["status"])}</summary>'
        f'<div class="sign-body"><p class="sum">{e(s.get("summary", ""))}</p>{quotes}<p class="reason">{e(s["status_reason"])}</p>'
        f'{"<h4>Evidence</h4><ul>" + ev + "</ul>" if ev else ""}</div></details>'
    )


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
<details class="world" style="--deep:{deep};--mid:{mid};--accent:{accent}" id="{t['code'].lower()}">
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
</details>"""


def page(title: str, main: str, desc: str) -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;600;800&family=Newsreader:opsz,wght@6..72,500;6..72,700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="style.css"><link rel="icon" href="logo.png"></head>
<body><header class="top"><a class="brand" href="./"><span class="mark" aria-hidden="true">✦</span> Messiah Signs Tracker</a>
<nav><a href="./">Traditions</a><a href="method.html">Method</a><a href="https://github.com/Solarity-AI/messiah-signs-tracker">Data</a></nav></header>
<main>{main}</main>
<footer><p>A neutral evidence audit. It reports what each tradition's texts say and what the historical record shows; it never says whether any religion is true.</p>
<p>Made by <a href="https://solarityai.com">Solarity AI</a> · Always Better. © 2026 Solarity AI LLC. Free to use under the <a href="https://github.com/Solarity-AI/messiah-signs-tracker/blob/main/LICENSE">Solarity AI Use License</a>.</p></footer>
</body></html>"""


def index(trads: list[dict], signs: dict[str, list[dict]]) -> str:
    total = sum(len(v) for v in signs.values())
    pinned = sum(1 for t in trads for s in t["sources"] if s["commit"])
    legend = "".join(f'<li>{chip(c)}<span>{e(d)}</span></li>' for c, _, _, d in STATUSES)
    worlds = "".join(tradition_card(t, signs.get(t["code"], [])) for t in trads)
    main = f"""
<section class="hero">
  <p class="eyebrow">7 traditions · 1 method · every quote checked</p>
  <h1>What do the world's religions say comes before the end?</h1>
  <p class="lede">Each tradition's own texts name signs of the end times and of a coming figure. This site lists them side by side, quotes every sign word for word from its source, and rates each one against the historical record.</p>
  <div class="stats"><div><b>7</b><small>traditions</small></div><div><b>{total}</b><small>signs listed</small></div><div><b>{pinned}</b><small>source texts pinned</small></div><div><b>7</b><small>evidence statuses</small></div></div>
</section>
<section><h2>The 7 traditions</h2><p class="hint">Open a tradition to see its signs and source texts.</p><div class="worlds">{worlds}</div></section>
<section><h2>How each sign is rated</h2><ul class="legend">{legend}</ul>
<p class="hint">"Matches the wording" means an event fits the words of the text, nothing more. <a href="method.html">Read the full method →</a></p></section>"""
    return page("Messiah Signs Tracker: end-times signs of 7 religions, source-checked", main,
                "A neutral, source-checked comparison of the end-times signs of 7 religious traditions.")


def method() -> str:
    rows = "".join(f"<tr><td>{chip(c)}</td><td>{e(d)}</td></tr>" for c, _, _, d in STATUSES)
    main = f"""
<section class="hero small"><p class="eyebrow">Method</p><h1>How a sign gets its status</h1>
<p class="lede">The rules every record follows, and how each quote is checked.</p></section>
<section class="prose">
<details class="card" open><summary>Stance: a neutral evidence audit</summary><p>The site reports what each tradition's texts say and what historians record. It never states or implies that any religion, prophecy or messianic claim is true or false. It names claimants, living or dead, and always presents their identification as a claim.</p></details>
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
    return page("Method · Messiah Signs Tracker", main, "How each end-times sign is quoted, checked and rated.")


def main() -> None:
    trads, signs = load()
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    (DIST / "index.html").write_text(index(trads, signs), encoding="utf-8")
    (DIST / "method.html").write_text(method(), encoding="utf-8")
    shutil.copy(ROOT / "site" / "style.css", DIST / "style.css")
    shutil.copy(ROOT / "docs" / "assets" / "solarity-ai-logo.png", DIST / "logo.png")
    (DIST / "CNAME").write_text(DOMAIN + "\n", encoding="utf-8")
    (DIST / ".nojekyll").write_text("", encoding="utf-8")
    print(f"✅ site built: {len(trads)} traditions, {sum(len(v) for v in signs.values())} signs → site/dist")


if __name__ == "__main__":
    main()
