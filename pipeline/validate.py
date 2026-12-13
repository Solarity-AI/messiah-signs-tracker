# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Check data/: the traditions list, every sign record, and every quote word for word against corpus/.

Usage: python pipeline/validate.py [--selftest]
Exit code 0 when everything passes. Rules: docs/METHOD.md section 3.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from event_dates import check_event_date  # noqa: E402
from passage_snapshot import check_snapshot  # noqa: E402
from sign_groups import bibliographic_keys, combined_record, events, plain_locator  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
G, R, X = "\x1b[32m", "\x1b[31m", "\x1b[0m"

# Allowed differences only: Unicode NFC, whitespace, Arabic and Hebrew diacritics (METHOD.md 3.2).
_MARKS = re.compile("[֑-ׇؐ-ًؚ-ٰٟۖ-ۭـ]")
_SPACE = re.compile(r"\s+")


_TYPO = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u00a0": " "})


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(_TYPO)
    text = _MARKS.sub("", text)
    return _SPACE.sub(" ", text).strip()


_ELLIPSIS = re.compile(r"\s*(?:\.\.\.|…|\[\.\.\.\])\s*")


def quote_matches(quote: str, texts: list[str]) -> bool:
    """True when the quote is in 1 passage; a quote with an ellipsis matches when every part appears, in order."""
    parts = [normalize(p) for p in _ELLIPSIS.split(quote) if normalize(p)]
    for t in texts:
        n, pos = normalize(t), 0
        for part in parts:
            pos = n.find(part, pos)
            if pos < 0:
                break
            pos += len(part)
        else:
            if parts:
                return True
    return False


def load_schema(name: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8")))


def check(records_by_file: dict[str, list[dict]], traditions: dict, corpus_dir: Path) -> list[str]:
    errors: list[str] = []
    sign_schema = load_schema("sign.schema.json")
    sources = {s["id"]: (code, s) for code, t in traditions.items() for s in t["sources"]}
    corpus_cache: dict[str, dict] = {}
    seen: set[str] = set()
    for fname, records in records_by_file.items():
        originals = []
        for rec in records:
            rid = rec.get("id", "?")
            problems = list(sign_schema.iter_errors(rec))
            if problems:
                errors.extend(f"{fname} {rid}: schema: {e.message}" for e in problems)
                continue
            members = events(rec)
            if "related_signs" in rec and combined_record(members) != rec:
                errors.append(f"{fname} {rid}: group summary, review coverage or evidence differs from its members")
            originals.extend(members)
        for rec in originals:
            rid = rec["id"]
            if rid in seen:
                errors.append(f"{fname} {rid}: duplicate id")
            seen.add(rid)
            if rec.get("tradition") not in traditions:
                errors.append(f"{fname} {rid}: unknown tradition {rec.get('tradition')}")
            if not str(rid).startswith(f"{rec.get('tradition')}-"):
                errors.append(f"{fname} {rid}: id does not start with its tradition code")
            for ev in rec.get("evidence", []):
                if "event_date" not in ev:  # The site shows "date not checked yet"; never block a deploy on it.
                    continue
                for msg in check_event_date(ev["event_date"], (rec.get("status_reason", ""), ev.get("claim", "")),
                                            ev.get("url", "")):
                    errors.append(f"{fname} {rid}: event date of {ev.get('url')}: {msg}")
            for q in rec.get("quotes", []):
                sid = q.get("source_id")
                # Owner 2026-12-12: unchecked quotes may publish, labelled; only a quote marked "matched" must match.
                if q.get("verification", "matched") != "matched":
                    continue
                if sid not in sources or sources[sid][0] != rec.get("tradition"):
                    errors.append(f"{fname} {rid}: source {sid} is not a source of {rec.get('tradition')}")
                    continue
                if sources[sid][1]["commit"] is None:
                    errors.append(f"{fname} {rid}: source {sid} is not pinned yet")
                    continue
                if sid not in corpus_cache:
                    path = corpus_dir / f"{sid}.json"
                    if not path.exists():
                        errors.append(f"{fname} {rid}: corpus/{sid}.json missing (run fetch_corpus.py)")
                        continue
                    corpus_cache[sid] = json.loads(path.read_text(encoding="utf-8"))
                    if sources[sid][1].get("format") == "passage-snapshot":
                        try:
                            check_snapshot(sources[sid][1], corpus_cache[sid])
                        except ValueError as exc:
                            errors.append(f"{fname} {rid}: {sid}: {exc}")
                corpus = corpus_cache[sid]
                if corpus.get("commit") != sources[sid][1]["commit"]:
                    errors.append(f"{fname} {rid}: corpus/{sid}.json is from another commit (run fetch_corpus.py --force)")
                    continue
                lookup = q.get("corpus_locator", q.get("locator", ""))
                if sources[sid][1].get("format") == "passage-snapshot" and (
                        q.get("work") != corpus.get("work") or q["locator"] != lookup
                        or q.get("url") != corpus.get("entry_urls", {}).get(lookup)):
                    errors.append(f"{fname} {rid}: citation differs from {sid} {lookup}")
                texts = corpus["entries"].get(lookup)
                if texts is None:
                    errors.append(f"{fname} {rid}: {sid} has no passage at {lookup}")
                elif not quote_matches(q.get("text", ""), texts):
                    errors.append(f"{fname} {rid}: quote does not match {sid} {lookup} word for word")
    return errors


def check_unique_locators(records_by_file):
    """A bibliographic passage can belong to only one top-level record within a tradition."""
    errors = []
    for name, records in records_by_file.items():
        owners = {}
        for rec in records:
            for quote in rec["quotes"]:
                if plain_locator(quote) != quote["locator"]:
                    errors.append(f"{name} {rec['id']}: use the original bibliographic location in {quote['work']}")
                for key in bibliographic_keys(quote):
                    other = owners.setdefault(key, rec["id"])
                    if other != rec["id"]:
                        errors.append(f"{name}: {other} and {rec['id']} share {plain_locator(quote)} in {quote['work']}")
    return errors


def check_audits(audits_by_file: dict[str, list], records_by_file: dict[str, list[dict]]) -> list[str]:
    """data/audit/<CODE>.json: schema, ids of that tradition only, once each, and every id a real sign."""
    errors: list[str] = []
    schema = load_schema("audit.schema.json")
    known = {m["id"]: m for recs in records_by_file.values() for r in recs for m in events(r)
             if isinstance(m, dict) and isinstance(m.get("id"), str)}
    for fname, entries in audits_by_file.items():
        code = fname.removesuffix(".json")
        for e in schema.iter_errors(entries):
            errors.append(f"audit/{fname}: schema: {e.message}")
        if not isinstance(entries, list):
            continue
        seen: set[str] = set()
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
                continue  # The schema reports invalid entries and identifiers.
            rid = entry["id"]
            if not rid.startswith(f"{code}-") or not rid[len(code) + 1:].isdigit():
                errors.append(f"audit/{fname} {rid}: id is not a {code} sign")
            if rid in seen:
                errors.append(f"audit/{fname} {rid}: audited twice")
            seen.add(rid)
            if rid not in known:
                errors.append(f"audit/{fname} {rid}: no sign with this id in data/signs/")
            elif entry.get("new_status") and entry["new_status"] != known[rid].get("status") and not entry.get("reason"):
                errors.append(f"audit/{fname} {rid}: a changed status needs a replacement rationale")
            try:
                date.fromisoformat(entry["audit_date"])
            except (ValueError, KeyError, TypeError):
                errors.append(f"audit/{fname} {rid}: audit_date must be a calendar date")
    return errors


def load_traditions() -> tuple[dict, list[str]]:
    raw = yaml.safe_load((ROOT / "data" / "traditions.yaml").read_text(encoding="utf-8"))
    errors = [f"traditions.yaml: {e.message}" for e in load_schema("traditions.schema.json").iter_errors(raw)]
    trads = {t["code"]: t for t in raw.get("traditions", [])}
    ids = [s["id"] for t in trads.values() for s in t["sources"]]
    errors += [f"traditions.yaml: duplicate source id {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    return trads, errors


def selftest(traditions: dict) -> list[str]:
    """Prove the quote check accepts a true quote and rejects a changed one (needs corpus/quran-ar-uthmani.json)."""
    base = {
        "id": "ISL-SUN-999", "tradition": "ISL-SUN", "title": "Self-test record", "status": "not_testable",
        "status_reason": "Self-test only, never published.", "evidence": [],
        "review": {"research_run": None, "claude_audit": None, "owner_signoff": None},
    }
    good = dict(base, quotes=[{"source_id": "quran-ar-uthmani", "locator": "1:2", "text": "ٱلحمد لله رب ٱلعلمين"}])
    bad = dict(base, quotes=[{"source_id": "quran-ar-uthmani", "locator": "1:2", "text": "ٱلحمد لله رب ٱلناس"}])
    errs = []
    # Event dates: a date written in the note passes; a date the note does not state, or a CE year
    # that is not written in the quoted words (a derived or guessed date), fails.
    url = "https://example.org/history"
    note = "The movement raised black banners near Merv in 747 and advanced from Khurasan to Kufa by 749."
    dated = dict(base, status_reason=note, quotes=good["quotes"], evidence=[{
        "claim": "A historian traces the campaign.", "source": "Example", "url": url,
        "event_date": {"start": "747", "end": "749", "precision": "year", "circa": False, "from": "note",
                       "stated_as": "near Merv in 747 and advanced from Khurasan to Kufa by 749"}}])
    guessed = json.loads(json.dumps(dated))
    guessed["evidence"][0]["event_date"].update(start="746", stated_as="near Merv in 747")
    elsewhere = json.loads(json.dumps(dated))
    elsewhere["evidence"][0]["event_date"]["from"] = "https://example.org/another-page"
    unstated = dict(dated, evidence=[dict(dated["evidence"][0], event_date={"not_stated": True, "checked": ["note", url]})])
    if check({"selftest": [dated]}, traditions, ROOT / "corpus") or check({"selftest": [unstated]}, traditions, ROOT / "corpus"):
        errs.append("selftest: a stated event date or an explicit 'not stated' was rejected")
    inferred = json.loads(json.dumps(dated))
    inferred["evidence"][0]["event_date"].update(start="-747", end="-749")
    for name, rec in (("a guessed year", guessed), ("a date from another page", elsewhere), ("an inferred BCE era", inferred)):
        if not check({"selftest": [rec]}, traditions, ROOT / "corpus"):
            errs.append(f"selftest: an event date with {name} was accepted")
    if check({"selftest": [good]}, traditions, ROOT / "corpus"):
        errs.append("selftest: a true quote (1:2 without diacritics) was rejected")
    if not check({"selftest": [bad]}, traditions, ROOT / "corpus"):
        errs.append("selftest: a changed quote was accepted")
    signs = {"selftest": [dict(good)]}
    ok_audit = [{"id": "ISL-SUN-999", "new_status": "not_observed", "reason": "No documented event matches the wording.",
                 "audit_date": "2026-12-12"}]
    bad_audit = [{"id": "ISL-SUN-998", "new_status": "fulfilled", "audit_date": "12/12/2026"},
                 {"id": "CHR-001", "audit_date": "2026-12-12"}]
    if check_audits({"ISL-SUN.json": ok_audit}, signs):
        errs.append("selftest: a valid audit file was rejected")
    missing_reason = [{"id": "ISL-SUN-999", "new_status": "not_observed", "audit_date": "2026-02-30"}]
    reasons = " ".join(check_audits({"ISL-SUN.json": missing_reason}, signs))
    if "replacement rationale" not in reasons or "calendar date" not in reasons:
        errs.append("selftest: an audit passed with no rationale or an impossible date")
    found = "\n".join(check_audits({"ISL-SUN.json": bad_audit}, signs))
    for needle in ("fulfilled", "audit_date", "no sign with this id", "not a ISL-SUN sign", "is not valid under any"):
        if needle not in found:
            errs.append(f"selftest: an invalid audit file passed without a '{needle}' error")
    return errs


def main() -> int:
    traditions, errors = load_traditions()
    records_by_file = {}
    for f in sorted((ROOT / "data" / "signs").glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            errors.append(f"{f.name}: must hold a JSON array of sign records")
            continue
        records_by_file[f.name] = data
    errors += check(records_by_file, traditions, ROOT / "corpus")
    audits = {f.name: json.loads(f.read_text(encoding="utf-8")) for f in sorted((ROOT / "data" / "audit").glob("*.json"))}
    errors += [f"audit/{n}: unknown tradition code" for n in audits if n.removesuffix(".json") not in traditions]
    errors += check_audits(audits, records_by_file)
    if "--unique-locators" in sys.argv:
        errors += check_unique_locators(records_by_file)
    if "--selftest" in sys.argv:
        errors += selftest(traditions)
    count = sum(len(v) for v in records_by_file.values())
    for e in errors:
        print(f"{R}❌ {e}{X}")
    if errors:
        print(f"{R}❌ {len(errors)} problems in {count} records{X}")
        return 1
    print(f"{G}✅ {len(traditions)} traditions, {count} records, every quote matches its source{X}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
