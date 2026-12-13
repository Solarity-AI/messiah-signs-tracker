# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Download a tradition's pinned source texts into corpus/<source_id>.json.

Each output file maps a locator (chapter:verse, or the hadith number in its book) to the text(s) at that place,
plus the raw file's SHA-256 so a later run can prove the text did not change.

Usage: python pipeline/fetch_corpus.py --tradition ISL-SUN [--force]
"""
from __future__ import annotations

import argparse
import functools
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


def parse_thaqalayn(raw: list, book: str = "") -> dict[str, list[str]]:
    """Thaqalayn hadith keyed by their thaqalayn.com path ("27/1/51/18" = book/part/chapter/hadith).

    The export's own URLs give Al-Kafi volume 8 as book 1, while thaqalayn.com cites it as book 8, so the first
    part comes from the file's book number (its file name).
    """
    out: dict[str, list[str]] = {}
    for h in raw:
        key = re.sub(r"^.*?/hadith/", "", h.get("URL") or "").strip("/") or str(h["id"])
        if book and "/" in key:
            key = f"{book}/{key.split('/', 1)[1]}"
        texts = [h.get(k) for k in ("englishText", "arabicText", "thaqalaynMatn") if h.get(k)]
        out.setdefault(key, []).extend(texts)  # a few hadith share 1 address; keep every text
    return out


def _daf(i: int) -> str:
    """Sefaria lists a tractate's sides from 1a: index 0 is 1a, 1 is 1b, 193 is 97b."""
    return f"{i // 2 + 1}{'ab'[i % 2]}"


def parse_sefaria_talmud(raw: dict) -> dict[str, list[str]]:
    """Talmud tractates: segment entries ("Sanhedrin 97b:14") and whole-side entries ("Sanhedrin 97b")."""
    out: dict[str, list[str]] = {}
    for book, sides in raw.items():
        for i, segs in enumerate(sides):
            clean = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip() for s in _flatten(segs)]
            if not any(clean):
                continue
            for si, s in enumerate(clean, 1):
                out[f"{book} {_daf(i)}:{si}"] = [s]
            out[f"{book} {_daf(i)}"] = [" ".join(clean)]
    return out


def parse_cbeta_tei(raw: str) -> dict[str, list[str]]:
    """CBETA TEI P5: 1 entry per printed line ("0041a12"), per register ("0041a") and the whole text ("T01n0001").

    The edition's main reading is kept: notes and variant readings (<rdg>) are dropped. Lines join with no space,
    as Chinese has none. The TEI header is kept as entry "teiHeader", as CBETA's terms ask.
    """
    from html import unescape

    header = re.search(r"(?s)<teiHeader.*?</teiHeader>", raw)
    body = (raw[header.end():] if header else raw).split("<back>")[0]
    body = re.sub(r"<(note|rdg|cb:mulu)\b[^>]*/>", "", body)
    for tag in ("note", "rdg", "cb:mulu"):
        body = re.sub(rf"(?s)<{tag}\b[^>]*>.*?</{tag}>", "", body)
    out: dict[str, list[str]] = {}
    lines: list[tuple[str, str]] = []
    for m in re.finditer(r'(?s)<lb\b[^>]*\bn="([0-9a-z]+)"[^>]*/>(.*?)(?=<lb\b|\Z)', body):
        text = unescape(re.sub(r"<[^>]+>", "", m.group(2)))
        text = re.sub(r"\s+", "", text)
        lines.append((m.group(1), text))
    regs: dict[str, list[str]] = {}
    for n, text in lines:
        out[n] = [text]
        regs.setdefault(n[:5], []).append(text)
    for reg, texts in regs.items():
        out[reg] = ["".join(texts)]
    work = re.search(r'<TEI[^>]*xml:id="([^"]+)"', raw)
    out[work.group(1) if work else "all"] = ["".join(t for _, t in lines)]
    if header:
        out["teiHeader"] = [re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", header.group(0)))).strip()]
    return out


def parse_web_pages(raw: dict) -> dict[str, list[str]]:
    """Dated copies of whole canonical pages: the page text, plus 1 entry per numbered paragraph ("<url>#24")."""
    out: dict[str, list[str]] = {}
    for url, text in raw.items():
        if not text:
            continue
        flat = re.sub(r"\s+", " ", text).strip()
        out[url] = [flat]
        for m in re.finditer(r"(?:^|\s)(\d{1,3})\.\s+(.+?)(?=\s\d{1,3}\.\s|\Z)", flat):
            out.setdefault(f"{url}#{m.group(1)}", [m.group(2)])
    return out


_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
# Index section headings (accents removed) of the 3 Avesta volumes -> book name; unlisted sections are skipped.
_SBE_BOOKS = {"vendidad": "Vendidad", "sirozahs": "Sirozah", "yasts": "Yasht", "nyayis": "Nyayis",
              "the gathas": "Yasna", "the yasna": "Yasna", "visparad": "Visparad", "afrinagan": "Afrinagan", "the gahs": "Gah"}
_SBE_BARE = {"Vendidad", "Yasht", "Yasna"}  # each volume's main book also gets bare "19:92" keys, as research cites them


def _roman(s: str) -> int:
    vals = [_ROMAN[c] for c in s]
    return sum(-v if i + 1 < len(vals) and v < vals[i + 1] else v for i, v in enumerate(vals))


def _ascii(s: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def _sbe_text(html_part: str) -> str:
    """Visible text of page markup: inline tags removed with no space, so "Astva<I>t</I>" stays 1 word."""
    from html import unescape

    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", html_part))).strip()


def _add_chapter(out: dict[str, list[str]], label: str, body: str) -> None:
    """Add 1 translated chapter (HTML with footnotes and page numbers already removed) as verse entries
    ("Yasht 19:92", plus bare "19:92" for a main book) and 1 whole-chapter entry ("Yasht 19").

    A paragraph opening with "22." or "22 (46)." starts verse 22; the paragraphs after it, such as the rest of a
    verse split by a page break, join it. Centred paragraphs (headings, speaker names) are left out.
    """
    paras = [_sbe_text(p.group(2)) for p in re.finditer(r"(?is)<p([^>]*)>(.*?)</p>", body) if "center" not in p.group(1).lower()]
    verses: dict[int, list[str]] = {}
    cur = None
    for t in filter(None, paras):
        v = re.match(r"(\d+)(?:\s*\(\d+[a-z]?\))?\.\s*(.*)", t)
        if v:
            cur = int(v.group(1))
            if cur == 1 and verses and max(verses) > 1:  # a verse 0 (the opening formula) stays
                # A page that opens with the end of the previous chapter ("YASNA XLIX, 12-L.") restarts at 1:
                # its earlier verses belong to that chapter, not this one.
                print(f"{Y}⚠ {label}: verses {min(verses)}-{max(verses)} before verse 1 dropped{X}")
                verses.clear()
            verses.setdefault(cur, []).append(v.group(2))
        elif cur is not None:
            verses[cur].append(t)
    book, chap = label.rsplit(" ", 1)
    for n, texts in verses.items():
        out[f"{label}:{n}"] = [" ".join(texts)]
    if book in _SBE_BARE:
        for n, texts in verses.items():
            out.setdefault(f"{chap}:{n}", [" ".join(texts)])
    if not verses:
        return  # a page with only a cross-reference ("See Y. XLVI, 3")
    out[label] = [" ".join(" ".join(t) for t in verses.values())]
    if book in _SBE_BARE:
        # Research cites short spans ("19:89–90"). A formula repeated in several verses (Yasht 19:12 and 19:90)
        # would otherwise land on its first copy, so spans of 2-4 verses get their own entries, listed last.
        for n in sorted(verses):
            for m in (n + 1, n + 2, n + 3):
                if all(k in verses for k in range(n, m + 1)):
                    out.setdefault(f"{chap}:{n}–{m}", [" ".join(" ".join(verses[k]) for k in range(n, m + 1))])


def parse_sacred_texts_sbe(raw: dict) -> dict[str, list[str]]:
    """Sacred Books of the East volumes from archive.sacred-texts.com, 1 chapter per page (see _add_chapter).

    Only translated chapters are kept: introductions, contents and footnotes are dropped, and so are footnote
    markers and printed page numbers. The title page's public-domain and attribution notice is kept as entry
    "notice", as sacred-texts asks.
    """
    from html import unescape

    out: dict[str, list[str]] = {}
    pages: list[tuple[str, str]] = []  # (file, chapter label) in the index's order
    section = ""
    for m in re.finditer(r'(?is)<h3[^>]*>(.*?)</h3>|<a\s+href="(sbe\d+\.htm)">(.*?)</a>', raw.get("index.htm", "")):
        if m.group(1) is not None:
            section = _SBE_BOOKS.get(_ascii(unescape(_sbe_text(m.group(1)))).lower().strip(), "")
            continue
        num = re.match(r"(?:(?:Fargard|Yasna|Yast|Visparad)\s+)?([IVXLC]+)\b", _ascii(_sbe_text(m.group(3))))
        if section and num:
            pages.append((m.group(2), f"{section} {_roman(num.group(1))}"))
    note = next((m for name, page in raw.items() if re.fullmatch(r"sbe\d+00\.htm", name)
                 if (m := re.search(r"(?is)Scanned and proofed.*?all copies\.", _sbe_text(page)))), None)
    if not note:
        raise ValueError("Sacred Texts title page is missing its attribution notice")
    out["notice"] = [note.group(0)]
    for file, label in pages:
        if file not in raw:
            continue
        # The page's own heading wins over the index ("YASNA LXIV (SP. LXIII)." is listed as "Yasna LXIX").
        head = re.search(r"(?i)<h3[^>]*>\s*(?:Yasna|Visparad|Fargard)\s+([IVXLC]+)\b(?!,)", raw[file])
        if head:
            label = f"{label.rsplit(' ', 1)[0]} {_roman(head.group(1).upper())}"
        if label in out:
            print(f"{Y}⚠ {file}: chapter {label} is listed twice; the first page is kept{X}")
            continue
        body = re.split(r'(?i)<a\s+name="fn_|<h3[^>]*>\s*footnotes', raw[file])[0]
        # Mills prefaces each Gatha with a numbered summary; the translation starts at its "Translation." line.
        body = re.split(r'(?i)<p[^>]*>\s*(?:<font[^>]*>)?\s*Translation\.\s*(?:</font>)?\s*</p>', body, maxsplit=1)[-1]
        body = re.sub(r'(?is)(?:&nbsp;|\s)*(?:<a\s+name="fr_[^"]*">\s*</a>\s*)?<a\s+href="#fn_[^"]*">.*?</a>', "", body)
        body = re.sub(r'(?is)<a\s+name="page_[^"]*">.*?</a>|\[paragraph continues\]\s*', "", body)
        _add_chapter(out, label, body)
    return out


def parse_wikisource(raw: dict) -> dict[str, list[str]]:
    """Wikisource chapters, keyed "<page title>@<revision id>" (see _add_chapter); footnotes and page numbers dropped.

    Only "Fargard" pages (the Vendidad) are mapped to a book so far; each page's header records its edition year.
    """
    out: dict[str, list[str]] = {}
    for key, page in raw.items():
        m = re.search(r"Fargard ([IVXLC]+)$", key.split("@")[0])
        if not m:
            continue
        body = re.split(r'(?i)<div[^>]+class="[^"]*\breflist|id="Footnotes"', page)[0]
        body = re.sub(r'(?is)(?:&#160;|\s)*<sup[^>]*class="reference"[^>]*>.*?</sup>', "", body)
        body = re.sub(r'(?is)<span[^>]*class="pagenum[^"]*"[^>]*>.*?</span>', "", body)
        _add_chapter(out, f"Vendidad {_roman(m.group(1))}", body)
    return out


PARSERS = {"web-snapshot": parse_web_snapshot, "sacred-texts-sbe": parse_sacred_texts_sbe, "wikisource": parse_wikisource, "quran-tanzil": parse_quran_tanzil, "hadith-json": parse_hadith_json, "bible-scrollmapper": parse_bible_scrollmapper,
           "bilara": parse_bilara, "sefaria-api": parse_sefaria_books, "thaqalayn-json": parse_thaqalayn,
           "sefaria-talmud": parse_sefaria_talmud, "cbeta-tei": parse_cbeta_tei, "web-pages": parse_web_pages}
TEXT_FORMATS = {"cbeta-tei"}  # raw files that are not JSON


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
    for book in re.split(r",(?! )", source["path"]):  # "Mishneh Torah, Kings and Wars" keeps its comma
        ref = urllib.parse.quote(book.strip())
        ver = urllib.parse.quote(f"english|{source['version']}")
        with urllib.request.urlopen(f"https://www.sefaria.org/api/v3/texts/{ref}?version={ver}", timeout=120) as resp:
            books[book.strip()] = json.loads(resp.read())["versions"][0]["text"]
    return json.dumps(books, ensure_ascii=False, sort_keys=True).encode("utf-8")


def download_web_pages(source: dict) -> bytes:
    """A dated copy of whole canonical pages (`path`: their URLs, comma separated); a failed page stops the fetch."""
    urls = [u.strip() for u in source["path"].split(",") if u.strip()]
    return json.dumps({u: _page_text(u) for u in urls}, ensure_ascii=False, sort_keys=True).encode("utf-8")


def download_sacred_texts(source: dict) -> bytes:
    """A dated copy of 1 sacred-texts volume (`path`: its folder, e.g. "zor/sbe23"): the index and every page it lists.

    archive.sacred-texts.com serves the original static pages; a failed page stops the fetch.
    """
    from concurrent.futures import ThreadPoolExecutor

    base = f"https://archive.sacred-texts.com/{source['path'].strip('/')}/"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) research corpus snapshot", "Accept": "text/html"}

    def get(name: str) -> tuple[str, str]:
        with urllib.request.urlopen(urllib.request.Request(base + name, headers=headers), timeout=90) as r:
            return name, r.read().decode("utf-8", "replace")

    index = get("index.htm")[1]
    names = list(dict.fromkeys(re.findall(r'(?i)href="(sbe\d+\.htm)"', index)))
    with ThreadPoolExecutor(4) as pool:
        pages = dict(pool.map(get, names))
    pages["index.htm"] = index
    print(f"   {len(pages)} pages saved from {base}")
    return json.dumps(pages, ensure_ascii=False, sort_keys=True).encode("utf-8")


def download_wikisource(source: dict) -> bytes:
    """A dated copy of Wikisource pages as rendered HTML (`path`: "<title>@<revision id>", comma separated).

    The revision id fixes the page itself, but its text is transcluded from the scan's Page: pages, which can
    change; raw_sha256 is what proves the copy.
    """
    pages = {}
    for item in [p.strip() for p in source["path"].split(",") if p.strip()]:
        revid = item.rsplit("@", 1)[1]
        req = urllib.request.Request(f"https://en.wikisource.org/w/api.php?action=parse&oldid={revid}&prop=text&format=json&formatversion=2",
                                     headers={"User-Agent": "research-corpus-snapshot/1.0"})
        with urllib.request.urlopen(req, timeout=90) as r:
            pages[item] = json.loads(r.read())["parse"]["text"]
    return json.dumps(pages, ensure_ascii=False, sort_keys=True).encode("utf-8")


def fetch(source: dict, force: bool) -> bool:
    target = CORPUS / f"{source['id']}.json"
    if source["format"] == "passage-snapshot":
        # A live page cannot reproduce a dated selection. Even --force must preserve the witness.
        from passage_snapshot import check_snapshot

        try:
            snapshot = json.loads(target.read_text(encoding="utf-8"))
            check_snapshot(source, snapshot)
        except (OSError, ValueError) as exc:
            print(f"{R}❌ {source['id']}: {exc}. Restore the checked-in snapshot from Git.{X}")
            return False
        print(f"{G}✅ {source['id']}: verified {len(snapshot['entries'])} pinned passages{X}")
        return True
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
        if source["format"] == "zoroastrian-print":
            from zoroastrian_print import fetch as fetch_print

            count = fetch_print(source, target)
            print(f"{G}✅ {source['id']}: {count} sections from the verified original print scan{X}")
            return True
        if source["format"] in ("sefaria-api", "sefaria-talmud"):
            body = download_sefaria(source)
        elif source["format"] == "web-pages":
            body = download_web_pages(source)
        elif source["format"] == "wikisource":
            body = download_wikisource(source)
        elif source["format"] == "sacred-texts-sbe":
            body = download_sacred_texts(source)
        elif source["format"] == "web-snapshot":
            body = download_web_snapshot(source)
        else:
            with urllib.request.urlopen(url, timeout=120) as resp:
                body = resp.read()
    except Exception as exc:  # noqa: BLE001 - report every network failure the same way
        print(f"{R}❌ {source['id']}: download failed: {exc}{X}")
        return False
    text = body.decode("utf-8-sig")
    parser = PARSERS[source["format"]]
    if source["format"] == "thaqalayn-json":
        parser = functools.partial(parse_thaqalayn, book=Path(source["path"]).stem)
    entries = parser(text if source["format"] in TEXT_FORMATS else json.loads(text))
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
