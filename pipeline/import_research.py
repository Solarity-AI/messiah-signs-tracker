# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Import all collected research passes, verify primary quotations and apply returned reviews."""
from __future__ import annotations

import csv
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml
from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from event_dates import check_event_date  # noqa: E402
from validate import load_schema, normalize, quote_matches  # noqa: E402
from research_sources import page_passages, page_work_names  # noqa: E402
from sefaria_segments import EDITIONS, page_key  # noqa: E402
from sign_groups import consolidate, events  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATUSES = {"documented", "partial", "trend", "disputed", "not_observed", "after_other_signs", "not_testable"}
CATS = {"natural", "social", "moral", "political", "religious", "cosmic", "figure"}
PASSAGE_FIELDS = {"quote", "work", "url", "source_id", "grading", "locator"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def words(text):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()))


def research_passes(code):
    base = ROOT / "research"
    ledger_file = base / "ledger.csv"
    with ledger_file.open(encoding="utf-8-sig", newline="") as stream:
        ledger = {r["run"]: r for r in csv.DictReader(stream) if r["status"] == "completed"}
    paths = sorted(base.glob(f"{code}-stage-*.json"), key=lambda p: (
        p.stem != f"{code}-stage-full", ledger.get(p.stem, {}).get("submitted_at", "~"), p.name))
    if not paths:
        raise ValueError(f"No collected research for {code}")
    for path in paths:
        data = read(path)
        if data.get("tradition", code) != code:
            raise ValueError(f"{path.name}: wrong tradition")
        yield path, data, ledger.get(path.stem, {}).get("response_id")


def title_words(name):
    text = unicodedata.normalize("NFKD", name).replace("ʿ", "'").replace("ʾ", "'")
    return words("".join(c for c in text if not unicodedata.combining(c)))


@lru_cache(maxsize=32)
def page_index(url, body):
    """Index publisher-printed locators once per dated snapshot, keyed by its actual text."""
    names = page_work_names(url, body)
    sections = defaultdict(list)
    for reference, excerpt in page_passages(url, body):
        sections[words(reference)].append(excerpt)
    address = urlsplit(url)
    if address.hostname in {"sefaria.org", "www.sefaria.org"} and page_key(url) not in EDITIONS:
        # The download pipeline fetches this precise two-level reference from the Sefaria texts API.
        reference = unquote(address.path).strip("/").replace("_", " ")
        match = re.fullmatch(r"(.+)\.(\d+[ab]?)\.(\d+)", reference)
        if match:
            book, chapter, verse = match.groups()
            names = (book,)
            for label in (f"{chapter}:{verse}", f"{book} {chapter}:{verse}"):
                sections[words(label)].append(body)
    identities = [tuple(title_words(part) for part in name.split(",") if part.strip()) for name in names]
    return identities, sections


def verified_page_segment(url, work, locator, quote, entries):
    cited_work = f" {title_words(work)} "
    for body in entries.get(url, []):
        names, sections = page_index(url, body)
        if not any(identity and all(f" {part} " in cited_work for part in identity) for identity in names):
            continue
        if quote_matches(quote, sections.get(words(locator), [])):
            return True
    return False


def bible_range(work, locator, text, entries):
    """Verify within the cited verse range even when the corpus stores individual verses and full chapters."""
    for citation in (locator, f"{work} {locator}"):
        span = re.fullmatch(r"(.+ \d+):(\d+)\s*[-–—]\s*(\d+)", citation)
        if not span:
            continue
        chapter, first, last = span[1], int(span[2]), int(span[3])
        if not 0 < first < last <= first + 200:
            continue
        keys = [f"{chapter}:{n}" for n in range(first, last + 1)]
        if not all(k in entries for k in keys):
            continue
        for key in keys:
            if quote_matches(text, entries[key]):
                return key
        passage = " ".join(entries[k][0] for k in keys)
        if chapter in entries and quote_matches(text, [passage]) and quote_matches(text, entries[chapter]):
            return chapter
    return None


def verify(p, pinned, corpus, strict=False, previous_quotes=()):
    text = str(p.get("quote") or "").strip()
    loc = str(p.get("locator") or "").strip()
    work = str(p.get("work") or "")
    url = str(p.get("url") or "")
    given = p.get("source_id") if p.get("source_id") in pinned else None
    if not loc or not text:
        raise ValueError(f"Missing quotation or passage locator for {work!r}")
    result = {"source_id": None, "work": work or given or "", "locator": loc, "text": text, "verification": "not_checked"}
    if p.get("grading"):
        result["grading"] = p["grading"]
    if url.startswith(("https://", "http://")):
        result["url"] = url
    for sid in ([given] if given else sorted(pinned)):
        if sid not in corpus:
            corpus[sid] = read(ROOT / "corpus" / f"{sid}.json")["entries"]
        entries = corpus[sid]
        if sid.startswith("web-"):
            # Whole pages may carry several works, chapters, and editorial notes.
            candidates = [url] if not strict or verified_page_segment(url, work, loc, text, entries) else []
        else:
            candidates = [loc, f"{work} {loc}", f"{work.split(',')[0]} {loc}"]
            if sid == "dn26-sujato":
                candidates.append(re.sub(r"^DN\s*26", "dn26", loc, flags=re.IGNORECASE))
            if re.fullmatch(r"[a-z-]+:\d+", loc, re.IGNORECASE):
                candidates.append(loc.rsplit(":", 1)[-1])
        # The research numbering and a pinned hadith edition's numbering can differ.
        # DN 26 has a single-work segmented edition, also cited by chapter ranges.
        edition_lookup = not strict and (sid.startswith("hadith-") and sid == given or
                                         sid == "dn26-sujato" and "sujato" in work.casefold())
        if edition_lookup:
            candidates.extend(q.get("corpus_locator", q["locator"]) for q in previous_quotes
                              if q["text"] == text and q["source_id"] == sid)
        hit = next((k for k in candidates if k in entries and quote_matches(text, entries[k])), None)
        if not hit and sid in {"bible-kjv", "tanakh-jps1917"}:
            hit = bible_range(work, loc, text, entries)
        if not hit and edition_lookup:
            hit = next((k for k, lines in entries.items() if quote_matches(text, lines)), None)
        if hit:
            result.update(source_id=sid, corpus_locator=hit, verification="matched")
            break
        if given or (sid.startswith("web-") and url in entries) or any(k in entries for k in candidates):
            result.update(source_id=sid, verification="unmatched")
    return result


def source_passages(sign, edits):
    patches = edits.get("passages", {})
    passages = sign.get("passages", [])
    unknown = set(patches) - {str(i) for i in range(len(passages))}
    if unknown:
        raise ValueError(f"Passage override refers to absent indices: {sorted(unknown)}")
    for i, original in enumerate(passages):
        patch = patches.get(str(i), {})
        if set(patch) - PASSAGE_FIELDS:
            raise ValueError(f"Unsupported passage override: {set(patch) - PASSAGE_FIELDS}")
        passage = {**original, **patch}
        if passage.get("quote"):
            yield passage


def verification(quotes):
    labels = {q["verification"] for q in quotes}
    if len(labels) == 1:
        return next(iter(labels))
    return "partly_matched" if "matched" in labels else "unmatched"


def make_record(code, rid, sign, quotes, run, edits):
    evidence = [{k: e[k] for k in ("claim", "source", "url", "date", "event_date") if e.get(k)}
                for e in sign.get("evidence", []) if e.get("claim") and e.get("source")
                and str(e.get("url", "")).startswith(("https://", "http://"))]
    for e in evidence:
        for host, claim in edits.get("evidence_claims", {}).items():
            if host in e["url"]:
                e["claim"] = claim
        if e["url"] in edits.get("evidence_urls", {}):
            target = edits["evidence_urls"][e["url"]]
            if not isinstance(target, str) or not target.startswith(("https://", "http://")):
                raise ValueError(f"{rid}: evidence URL override must be an HTTP(S) URL")
            e["url"] = target
    record = {
        "id": rid, "tradition": code, "title": (sign.get("title") or sign.get("key") or "Untitled")[:120],
        "summary": (sign.get("summary") or "")[:600], "quotes": quotes,
        "status": sign.get("status") if sign.get("status") in STATUSES else "not_testable",
        "status_reason": edits.get("status_reason") or (sign.get("status_reason") or "No reason given by the research run.")[:400],
        "evidence": evidence, "review": {"research_run": run, "claude_audit": None, "owner_signoff": None},
    }
    if sign.get("category") in CATS:
        record["category"] = sign["category"]
    return record


def passage_keys(q):
    # A URL can contain many chapters. Pair it with the research citation for web snapshots.
    loc = words(q["locator"])
    yield (words(q["work"]), loc)
    sid = q["source_id"]
    if sid and q.get("corpus_locator"):
        if sid.startswith("web-"):
            yield (q["corpus_locator"].split("#", 1)[0], loc)
        else:
            yield (sid, words(q["corpus_locator"]))


def apply_audits(code, records):
    path = ROOT / "data" / "audit" / f"{code}.json"
    if not path.exists():
        return
    data = read(path)
    if isinstance(data, dict) and "records" in data:
        data = data["records"]
    if isinstance(data, dict):
        data = [{"id": rid, **audit} for rid, audit in data.items()]
    by_id = {r["id"]: r for r in records}
    seen = set()
    for row in data:
        rid = row["id"]
        if rid in seen or rid not in by_id:
            raise ValueError(f"{path.name}: duplicate or unknown audit id {rid}")
        seen.add(rid)
        rec = by_id[rid]
        stamp = row.get("audit_date") or row.get("claude_audit") or row.get("date")
        if date.fromisoformat(stamp).isoformat() != stamp:
            raise ValueError(f"{rid}: invalid audit date {stamp}")
        status = row.get("new_status") or row.get("status")
        reason = row.get("new_status_reason") or row.get("status_reason") or row.get("reason")
        if status and status not in STATUSES:
            raise ValueError(f"{rid}: unknown audit status {status}")
        if reason is not None:
            if not isinstance(reason, str) or not 10 <= len(reason.strip()) <= 400:
                raise ValueError(f"{rid}: an audit reason must contain 10 to 400 characters")
            reason = reason.strip()
        if status and status != rec["status"]:
            if not reason:
                raise ValueError(f"{rid}: a changed status needs an audit reason")
            rec["status"] = status
            rec["status_reason"] = reason
        elif reason:
            rec["review"]["audit_note"] = reason
        rec["review"]["claude_audit"] = stamp


def apply_event_dates(code, records, flags):
    """Give every evidence item an event_date: data/event-dates/<CODE>.json first (kept across re-imports,
    keyed by sign id, then evidence URL), else the research run's own, else an explicit "not checked yet"."""
    path = ROOT / "data" / "event-dates" / f"{code}.json"
    saved = read(path) if path.exists() else {}
    full = load_schema("sign.schema.json").schema
    schema = Draft202012Validator({**full["properties"]["evidence"]["items"], "$defs": full["$defs"]})
    by_id = {r["id"]: r for r in records}
    for rid, dates in saved.items():
        urls = {e["url"] for e in by_id.get(rid, {}).get("evidence", [])}
        for url in set(dates) - urls:
            flags.append(f"event-dates/{code}.json: {rid} {url} matches no evidence item; kept, not shown")
    for rec in records:
        for ev in rec["evidence"]:
            for origin, value in (("event-dates", saved.get(rec["id"], {}).get(ev["url"])), ("research", ev.get("event_date"))):
                if not value:
                    continue
                if origin == "research" and value.get("not_stated"):
                    value = {"not_stated": True, "checked": ["research"]}
                candidate = {**ev, "event_date": value}
                problems = [x.message for x in schema.iter_errors(candidate)]
                problems += check_event_date(value, (rec["status_reason"], ev["claim"]), ev["url"])
                if problems:
                    flags.append(f"{rec['id']}: event date from {origin} for {ev['url']} dropped: {problems[0]}")
                    continue
                ev["event_date"] = value
                break
            else:
                ev["event_date"] = {"not_stated": True, "checked": []}


def build(code):
    catalog = ROOT / "data" / "signs" / f"{code}.json"
    existing = [member for rec in read(catalog) for member in events(rec)] if catalog.exists() else []
    old_by_title = {words(r["title"]): r for r in existing}
    next_number = max((int(r["id"].rsplit("-", 1)[1]) for r in existing), default=0)
    ov_file = ROOT / "data" / "overrides" / f"{code}.json"
    overrides = read(ov_file) if ov_file.exists() else {}
    trads = yaml.safe_load((ROOT / "data" / "traditions.yaml").read_text(encoding="utf-8"))["traditions"]
    tradition = next(t for t in trads if t["code"] == code)
    pinned = {s["id"] for s in tradition["sources"] if s["commit"]}
    corpus, titles, excerpts, event_keys = {}, {}, {}, {}
    records, flags = {}, []
    for path, data, run in research_passes(code):
        flags.extend(data.get("flags") or [])
        is_full = path.stem == f"{code}-stage-full"
        for index, sign in enumerate(data.get("signs", []), 1):
            title = words((sign.get("title") or sign.get("key") or "Untitled")[:120])
            event_key = words(sign.get("key") or "")
            old = old_by_title.get(title)
            rid = old["id"] if old else f"{code}-{index:03d}" if is_full else None
            edits = overrides.get(rid, {}) if rid and rid not in records else {}
            quotes = [verify(p, pinned, corpus, strict=not is_full, previous_quotes=old["quotes"] if old else ())
                      for p in source_passages(sign, edits)]
            if not is_full:
                for q in quotes:
                    if q["verification"] != "matched":
                        flags.append(f"{path.stem}: held {sign.get('title')!r}, {q['work']} {q['locator']}: "
                                     "no matching quotation at a verified passage locator")
                quotes = [q for q in quotes if q["verification"] == "matched"]
            if not quotes:  # Stage 1 inventories contain no quoted text.
                continue
            selected = {(k, normalize(q["text"])) for q in quotes for k in passage_keys(q)}
            matches = {excerpts[k] for k in selected if k in excerpts}
            if title in titles:
                matches.add(titles[title])
            if event_key in event_keys:
                matches.add(event_keys[event_key])
            # A newly available source may establish overlap between two already published IDs.
            # Preserve both original assessments, then consolidate their passages after applying audits.
            if old and rid not in records:
                matches.clear()
            if len(matches) > 1:
                raise ValueError(f"{path.name}: ambiguous overlap for {sign.get('title')!r}: {sorted(matches)}")
            is_duplicate = bool(matches)
            if matches:
                rid = matches.pop()
                if rid not in records:
                    raise ValueError(f"{path.name}: missing merge target {rid}")
            elif not rid:
                next_number += 1
                rid = f"{code}-{next_number:03d}"
            next_number = max(next_number, int(rid.rsplit("-", 1)[1]))
            added = make_record(code, rid, sign, quotes, run, edits)
            if rid in records:
                if not is_duplicate:
                    raise ValueError(f"{path.name}: duplicate record ID {rid}")
                for name in ("quotes", "evidence"):
                    for item in added[name]:
                        if item not in records[rid][name]:
                            records[rid][name].append(item)
            else:
                records[rid] = added
                if old:
                    added["review"]["owner_signoff"] = old["review"].get("owner_signoff")
            titles[title] = rid
            if event_key:
                event_keys[event_key] = rid
            for alias in overrides.get(rid, {}).get("event_keys", []):
                key = words(alias)
                if key in event_keys and event_keys[key] != rid:
                    raise ValueError(f"Two records claim the same event key {alias!r}")
                event_keys[key] = rid
            excerpts.update(dict.fromkeys(selected, rid))
    result = sorted(records.values(), key=lambda r: r["id"])
    missing = {r["id"] for r in existing} - set(records)
    if missing:
        raise ValueError(f"{code}: published IDs missing from the import: {', '.join(sorted(missing))}")
    for rec in result:
        rec["verification"] = verification(rec["quotes"])
    apply_audits(code, result)
    apply_event_dates(code, result, flags)
    return consolidate(result, overrides), flags


def main(code: str) -> int:
    records, flags = build(code)
    out = ROOT / "data" / "signs" / f"{code}.json"
    serialized = json.dumps(records, ensure_ascii=False, indent=2) + "\n"
    if not out.exists() or out.read_text(encoding="utf-8") != serialized:
        temp = out.with_suffix(".json.tmp")
        temp.write_text(serialized, encoding="utf-8")
        temp.replace(out)
    counts = Counter(q["verification"] for r in records for q in r["quotes"])
    print(f"{code}: {len(records)} signs, {counts['matched']} quotes matched, {counts['unmatched']} unmatched, "
          f"{counts['not_checked']} not checked, {len(flags)} flags")
    for flag in flags:
        print(f"flag: {flag}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
