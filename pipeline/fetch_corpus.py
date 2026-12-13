# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Download a tradition's pinned source texts into corpus/<source_id>.json.

Each output file maps a locator (chapter:verse, or the hadith number in its book) to the text(s) at that place,
plus the raw file's SHA-256 so a later run can prove the text did not change.

Usage: python pipeline/fetch_corpus.py --tradition ISL-SUN [--force]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import re
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus"
G, R, Y, X = "\x1b[32m", "\x1b[31m", "\x1b[33m", "\x1b[0m"


def load_traditions() -> list[dict]:
    return yaml.safe_load((ROOT / "data" / "traditions.yaml").read_text(encoding="utf-8"))["traditions"]


def parse_quran_tanzil(raw: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for verses in raw.values():
        for v in verses:
            out[f"{v['chapter']}:{v['verse']}"] = [v["text"]]
    return out


def parse_hadith_json(raw: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for h in raw["hadiths"]:
        texts = []
        if h.get("arabic"):
            texts.append(h["arabic"])
        en = h.get("english") or {}
        if isinstance(en, dict):
            texts += [t for t in (en.get("narrator"), en.get("text")) if t]
            if en.get("narrator") and en.get("text"):
                texts.append(f"{en['narrator']} {en['text']}")
        out[str(h["idInBook"])] = texts
    return out


def parse_bible_scrollmapper(raw: dict) -> dict[str, list[str]]:
    """Verse entries ("Matthew 24:6") plus whole-chapter entries ("Matthew 24") for quotes spanning verses."""
    out: dict[str, list[str]] = {}
    for b in raw["books"]:
        for ch in b["chapters"]:
            verses = [v["text"] for v in ch["verses"]]
            for v in ch["verses"]:
                out[f"{b['name']} {ch['chapter']}:{v['verse']}"] = [v["text"]]
            out[f"{b['name']} {ch['chapter']}"] = [" ".join(verses)]
    return out


def parse_bilara(raw: dict) -> dict[str, list[str]]:
    """Segment entries ("dn26:25.1"), section entries ("dn26:25") and 1 whole-text entry."""
    out: dict[str, list[str]] = {}
    sections: dict[str, list[str]] = {}
    for seg, text in raw.items():
        out[seg] = [text]
        sections.setdefault(seg.split(".")[0], []).append(text.strip())
    for sec, texts in sections.items():
        out[sec] = [" ".join(texts)]
    out[next(iter(raw)).split(":")[0]] = [" ".join(t.strip() for t in raw.values())]
    return out


def parse_sefaria_books(raw: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for book, chapters in raw.items():
        for ci, verses in enumerate(chapters, 1):
            clean = [re.sub(r"<[^>]+>", "", v) for v in verses]
            for vi, v in enumerate(clean, 1):
                out[f"{book} {ci}:{vi}"] = [v]
            out[f"{book} {ci}"] = [" ".join(clean)]
    return out


def parse_web_snapshot(raw: dict) -> dict[str, list[str]]:
    return {url: [text] for url, text in raw.items() if text and not text.lstrip().startswith("%PDF")}


PARSERS = {"web-snapshot": parse_web_snapshot, "quran-tanzil": parse_quran_tanzil, "hadith-json": parse_hadith_json, "bible-scrollmapper": parse_bible_scrollmapper,
           "bilara": parse_bilara, "sefaria-api": parse_sefaria_books}


def _flatten(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    return [t for y in (x or []) for t in _flatten(y)]


def _page_text(url: str) -> str:
    """The visible text of 1 cited page; Sefaria pages come from its text API (they render in the browser)."""
    from html import unescape
    from urllib.parse import urlparse

    u = urlparse(url)
    ref = None
    if u.netloc.endswith("sefaria.org"):
        ref = urllib.parse.unquote(u.path.strip("/"))
    elif u.netloc.endswith("chabad.org") and ("Melachim" in u.path or "Kings" in u.path):
        # Chabad blocks automated copies (HTTP 403); Sefaria carries the same Touger translation of Kings and Wars.
        m = re.search(r"Chapter-(\d+)", u.path)
        ref = "Mishneh_Torah,_Kings_and_Wars" + (f".{m.group(1)}" if m else "")
    if ref:
        with urllib.request.urlopen(f"https://www.sefaria.org/api/v3/texts/{urllib.parse.quote(ref, safe=',._')}?version=english%7Call", timeout=40) as r:
            versions = json.loads(r.read()).get("versions", [])
        return " ".join(re.sub(r"<[^>]+>", " ", t) for v in versions for t in _flatten(v.get("text")))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research corpus snapshot)"})
    with urllib.request.urlopen(req, timeout=90) as r:
        body = r.read()
    if body.lstrip()[:4] == b"%PDF":
        import io

        from pypdf import PdfReader

        text = "\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(body)).pages)
        return re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)  # join words hyphenated across lines
    page = body.decode("utf-8", "replace")
    page = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", page)
    return unescape(re.sub(r"<[^>]+>", " ", page))


def download_web_snapshot(source: dict) -> bytes:
    """A dated copy of every page cited by this tradition's research for texts with no pinned file."""
    from concurrent.futures import ThreadPoolExecutor

    research = json.loads((ROOT / "research" / f"{source['path']}-stage-full.json").read_text(encoding="utf-8"))
    pinned = {s["id"] for t in load_traditions() for s in t["sources"] if s["commit"] and s["format"] != "web-snapshot"}
    urls = sorted({p["url"] for sg in research.get("signs", []) for p in sg.get("passages", [])
                   if str(p.get("url", "")).startswith("http") and p.get("source_id") not in pinned})

    def get(url: str) -> tuple[str, str]:
        try:
            return url, _page_text(url)
        except Exception as exc:  # noqa: BLE001 - a dead page is reported, not fatal
            print(f"{Y}⚠ {url}: {exc}{X}")
            return url, ""

    with ThreadPoolExecutor(8) as pool:
        pages = dict(pool.map(get, urls))
    print(f"   {sum(1 for t in pages.values() if t)} of {len(urls)} cited pages saved")
    return json.dumps(pages, ensure_ascii=False, sort_keys=True).encode("utf-8")


def download_sefaria(source: dict) -> bytes:
    """Sefaria has no pinned git export, so this takes a dated snapshot of whole books through its public API."""
    books = {}
    for book in source["path"].split(","):
        ref = urllib.parse.quote(book.strip())
        ver = urllib.parse.quote(f"english|{source['version']}")
        with urllib.request.urlopen(f"https://www.sefaria.org/api/v3/texts/{ref}?version={ver}", timeout=120) as resp:
            books[book.strip()] = json.loads(resp.read())["versions"][0]["text"]
    return json.dumps(books, ensure_ascii=False, sort_keys=True).encode("utf-8")


def fetch(source: dict, force: bool) -> bool:
    target = CORPUS / f"{source['id']}.json"
    if source["commit"] is None or source["format"] == "pending":
        print(f"{Y}⚠ {source['id']}: not pinned yet, skipped{X}")
        return True
    if target.exists() and not force:
        meta = json.loads(target.read_text(encoding="utf-8"))
        if meta.get("commit") == source["commit"] and meta.get("path") == source["path"]:
            print(f"{G}✅ {source['id']}: already fetched ({len(meta['entries'])} entries){X}")
            return True
    url = f"https://raw.githubusercontent.com/{source['repo']}/{source['commit']}/{source['path']}"
    try:
        if source["format"] == "sefaria-api":
            body = download_sefaria(source)
        elif source["format"] == "web-snapshot":
            body = download_web_snapshot(source)
        else:
            with urllib.request.urlopen(url, timeout=120) as resp:
                body = resp.read()
    except Exception as exc:  # noqa: BLE001 - report every network failure the same way
        print(f"{R}❌ {source['id']}: download failed: {exc}{X}")
        return False
    entries = PARSERS[source["format"]](json.loads(body.decode("utf-8-sig")))
    CORPUS.mkdir(exist_ok=True)
    target.write_text(
        json.dumps(
            {
                "source_id": source["id"],
                "work": source["work"],
                "repo": source["repo"],
                "commit": source["commit"],
                "path": source["path"],
                "raw_sha256": hashlib.sha256(body).hexdigest(),
                "license": source["license"],
                "entries": entries,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    print(f"{G}✅ {source['id']}: {len(entries)} entries, {len(body) // 1024} KB raw{X}")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tradition", required=True, help="Tradition code from data/traditions.yaml, e.g. ISL-SUN")
    ap.add_argument("--force", action="store_true", help="Download again even when the pinned file is present")
    args = ap.parse_args()
    trad = next((t for t in load_traditions() if t["code"] == args.tradition), None)
    if trad is None:
        print(f"{R}❌ unknown tradition {args.tradition}{X}")
        return 2
    ok = all([fetch(s, args.force) for s in trad["sources"]])
    print(f"{G}✅ corpus ready for {trad['code']}{X}" if ok else f"{R}❌ corpus incomplete for {trad['code']}{X}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
