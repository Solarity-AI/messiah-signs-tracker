# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Consolidate bibliographic passages while preserving independently assessed events."""
import re
import unicodedata
from collections import defaultdict
from urllib.parse import urlsplit


def events(record):
    return record.get("related_signs", [record])


def plain_locator(quote):
    # Older catalogs appended the quoted clause to disambiguate the same printed passage.
    return quote["locator"].split(" · “", 1)[0].strip()


def normalized(text):
    text = unicodedata.normalize("NFKD", text.casefold()).replace("ʿ", "'").replace("ʾ", "'")
    return " ".join(re.findall(r"\w+", "".join(c for c in text if not unicodedata.combining(c))))


def bibliographic_keys(q):
    """An actual work/location or a single-entry corpus key; a whole page is never an identity."""
    locator = plain_locator(q)
    if not locator or locator.startswith(("http://", "https://")):
        return
    loc = normalized(locator)
    work = normalized(q.get("work") or "").split(" translated by ")[0]
    if work:
        yield ("work", work, loc)
    sid = q.get("source_id")
    lookup = q.get("corpus_locator") or ""
    # Account for alternate English numbering in a pinned hadith edition and bibliographic aliases.
    # A whole chapter or whole-text lookup may only have been used to validate a cross-verse quotation.
    if (sid and lookup and not lookup.startswith(("https://", "http://")) and
            (normalized(lookup) == loc or (sid.startswith("hadith-") and lookup.isdigit()) or
             re.fullmatch(r"[^:]+:\d+(?:\.\d+)?", lookup))):
        yield ("entry", sid, normalized(lookup))
    # Publisher URLs below each identify a single work or chapter. A printed sublocation is still required.
    page = urlsplit(q.get("url") or "")
    single_work_paths = {
        "al-islam.org": "/kitab-al-ghayba-book-occultation-sheikh-an-numani/",
        "mechon-mamre.org": "/p/pt/", "press-files.anu.edu.au": "/downloads/press/n8264/html/",
        "84000.co": "/translation/", "thaqalayn.com": "/hadith/", "sacred-texts.com": "/book/pahlavi-texts-part-i/",
        "www.wisdomlib.org": "/hinduism/book/vishnu-purana-wilson/", "vedabase.io": "/en/library/sb/",
    }
    if page.hostname in single_work_paths and page.path.startswith(single_work_paths[page.hostname]):
        location = locator
        hadith = re.match(r"(?:ch\.|chapter)\s*(\d+),?\s*hadith\s*(\d+)\b", locator, re.I)
        if hadith:
            location = "chapter " + hadith[1] + " hadith " + hadith[2]
        yield ("page passage", page.hostname + page.path, normalized(location))
    # A chapter/verse is also addressable across Bible and Tanakh editions and individual publisher pages.
    if sid in {"bible-kjv", "tanakh-jps1917"} or page.hostname == "mechon-mamre.org":
        reference = re.fullmatch(r"([1-3]?\s*[A-Za-z][A-Za-z ]*?)\s+(\d+:\d+(?:[-–—]\d+)?)", locator)
        if reference:
            yield ("scripture", normalized(reference[1]), normalized(reference[2]))


def union_values(records, field):
    distinct = []
    for record in records:
        for item in record[field]:
            if item not in distinct:
                distinct.append(item)
    return distinct


def combined_record(members):
    members = sorted(members, key=lambda m: m["id"])
    if len(members) == 1:
        return members[0]
    primary = members[0]
    quotes = union_values(members, "quotes")
    labels = {q.get("verification", "matched") for q in quotes}
    check = next(iter(labels)) if len(labels) == 1 else "partly_matched" if "matched" in labels else "unmatched"
    review = {"research_run": primary["review"]["research_run"]}
    for field in ("claude_audit", "owner_signoff"):
        dates = [member["review"].get(field) for member in members]
        review[field] = max(dates) if all(dates) else None
    return {**primary, "quotes": quotes, "evidence": union_values(members, "evidence"), "review": review,
            "verification": check, "related_signs": members}


def consolidate(records, overrides):
    """Connected components of shared passages and explicitly reviewed same-event mappings."""
    parents = {r["id"]: r["id"] for r in records}

    def component(rid):
        while parents[rid] != rid:
            parents[rid] = parents[parents[rid]]
            rid = parents[rid]
        return rid

    def join(a, b):
        first, second = sorted((component(a), component(b)))
        parents[second] = first

    owners = {}
    for rec in records:
        for quote in rec["quotes"]:
            for key in bibliographic_keys(quote):
                join(rec["id"], owners.setdefault(key, rec["id"]))
    for rid, edits in overrides.items():
        target = edits.get("merge_into")
        if target:
            if rid not in parents or target not in parents:
                raise ValueError(f"Unknown related sign in reviewed merge: {rid} -> {target}")
            join(rid, target)
    groups = defaultdict(list)
    for rec in records:
        groups[component(rec["id"])].append(rec)
    return [combined_record(groups[rid]) for rid in sorted(groups)]
