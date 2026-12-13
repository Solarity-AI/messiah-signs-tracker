# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Turn research/<CODE>-stage-full.json into data/signs/<CODE>.json, checking every quote against corpus/.

Usage: python pipeline/import_research.py <CODE>
Each quote gets a verification label (matched, unmatched, not_checked); the site shows that label.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate import quote_matches  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATUSES = {"documented", "partial", "trend", "disputed", "not_observed", "after_other_signs", "not_testable"}
CATS = {"natural", "social", "moral", "political", "religious", "cosmic", "figure"}


def locators(loc: str) -> list[str]:
    loc = str(loc).strip()
    out = [loc]
    if ":" in loc and not loc.split(":")[0].isdigit():  # "bukhari:7121" style
        out.append(loc.split(":")[-1])
    return out


def main(code: str) -> int:
    src = ROOT / "research" / f"{code}-stage-full.json"
    data = json.loads(src.read_text(encoding="utf-8"))
    ledger = (ROOT / "research" / "ledger.csv").read_text(encoding="utf-8").splitlines()
    run_id = next((l.split(",")[2] for l in reversed(ledger) if f",{code}-stage-full," in l), None)
    trads = yaml.safe_load((ROOT / "data" / "traditions.yaml").read_text(encoding="utf-8"))["traditions"]
    pinned = {s["id"] for t in trads if t["code"] == code for s in t["sources"] if s["commit"]}
    corpus: dict[str, dict] = {}
    records, counts = [], {"matched": 0, "unmatched": 0, "not_checked": 0}
    for i, sign in enumerate(data.get("signs", []), 1):
        quotes = []
        for p in sign.get("passages", []):
            text = (p.get("quote") or "").strip()
            if not text:
                continue
            verification, locator, sid = "not_checked", str(p.get("locator") or ""), None
            given = p.get("source_id") if p.get("source_id") in pinned else None
            work = str(p.get("work") or "")
            for cand in ([given] if given else sorted(pinned)):
                if cand not in corpus:
                    corpus[cand] = json.loads((ROOT / "corpus" / f"{cand}.json").read_text(encoding="utf-8"))
                entries = corpus[cand]["entries"]
                tries = locators(locator) + [f"{work} {locator}", f"{work.split(',')[0]} {locator}"]
                hit = next((loc for loc in tries if entries.get(loc) and quote_matches(text, entries[loc])), None)
                # Numbering differs between editions: find the quote anywhere in the same pinned work and use that locator.
                hit = hit or next((loc for loc, texts in entries.items() if quote_matches(text, texts)), None)
                if hit:
                    verification, locator, sid = "matched", hit, cand
                    break
            if verification != "matched" and given:
                verification, sid = "unmatched", given
            elif verification != "matched":
                # The cited page was saved but the quote is not on it word for word: say it differs, not "not checked".
                web = next((c for c in sorted(pinned) if c.startswith("web-") and corpus[c]["entries"].get(p.get("url", ""))), None)
                if web:
                    verification, sid = "unmatched", web
            counts[verification] += 1
            q = {"source_id": sid, "work": p.get("work") or sid or "", "locator": locator or "?", "text": text, "verification": verification}
            if p.get("grading"):
                q["grading"] = p["grading"]
            if str(p.get("url", "")).startswith("http"):
                q["url"] = p["url"]
            quotes.append(q)
        if not quotes:
            continue
        v = {q["verification"] for q in quotes}
        rec_v = "matched" if v == {"matched"} else "partly_matched" if "matched" in v else "unmatched" if "unmatched" in v else "not_checked"
        rec = {
            "id": f"{code}-{i:03d}",
            "tradition": code,
            "title": sign.get("title", sign.get("key", "Untitled"))[:120],
            "summary": (sign.get("summary") or "")[:600],
            "quotes": quotes,
            "status": sign.get("status") if sign.get("status") in STATUSES else "not_testable",
            "status_reason": (sign.get("status_reason") or "No reason given by the research run.")[:400],
            "evidence": [
                {k: e[k] for k in ("claim", "source", "url", "date") if e.get(k)}
                for e in sign.get("evidence", [])
                if str(e.get("url", "")).startswith("http") and e.get("claim") and e.get("source")
            ],
            "verification": rec_v,
            "review": {"research_run": run_id, "claude_audit": None, "owner_signoff": None},
        }
        if sign.get("category") in CATS:
            rec["category"] = sign["category"]
        records.append(rec)
    # Owner-approved edits (data/overrides/<CODE>.json) survive every re-import.
    ov_file = ROOT / "data" / "overrides" / f"{code}.json"
    overrides = json.loads(ov_file.read_text(encoding="utf-8")) if ov_file.exists() else {}
    for rec in records:
        o = overrides.get(rec["id"], {})
        if "status_reason" in o:
            rec["status_reason"] = o["status_reason"]
        for e in rec["evidence"]:
            for host, claim in o.get("evidence_claims", {}).items():
                if host in e["url"]:
                    e["claim"] = claim
    out = ROOT / "data" / "signs" / f"{code}.json"
    out.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    flags = data.get("flags") or []
    print(f"✅ {code}: {len(records)} signs · quotes matched {counts['matched']}, unmatched {counts['unmatched']}, not checked {counts['not_checked']} · {len(flags)} flags")
    for f in flags:
        print(f"⚠ flag: {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
