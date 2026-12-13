# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Recover edition and segment boundaries omitted by the dated web-jud snapshot."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
INDEX = Path(__file__).with_name("sefaria_segments.json")
# Use a single identified translation per page so every excerpt has a precise edition.
EDITIONS = {"Berakhot.34b": "Tractate Berakot by A. Cohen, Cambridge University Press, 1921",
            **dict.fromkeys(("Sanhedrin.97a.2-3", "Sanhedrin.97b", "Sanhedrin.98a", "Sukkah.52a.2"),
                            "William Davidson Edition - English")}


def page_key(url):
    parts = urlsplit(url)
    return parts.path.strip("/") if parts.hostname in {"sefaria.org", "www.sefaria.org"} else ""


def digest(body):
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def build_index():
    """Rebuild from segment arrays and edition titles returned by the publisher for these exact refs."""
    entries = json.loads((ROOT / "corpus/web-jud.json").read_bytes())["entries"]
    index = {}
    for url, (body,) in entries.items():
        key = page_key(url)
        if key not in EDITIONS:
            continue
        with urlopen("https://www.sefaria.org/api/v3/texts/" + key + "?version=english%7Call", timeout=30) as response:
            data = json.load(response)
        book, folio, *selection = key.split(".")
        expected_ref = book + " " + folio + (":" + selection[0] if selection else "")
        if data["ref"] != expected_ref or data["isSpanning"] or data["addressTypes"] != ["Talmud", "Integer"]:
            raise ValueError("Unexpected publisher reference for " + key)
        version, = [v for v in data["versions"] if v["versionTitle"] == EDITIONS[key] and v["language"] == "en"]
        segments = [version["text"]] if isinstance(version["text"], str) else version["text"]
        first = int(data["sections"][1]) if len(data["sections"]) == 2 else 1
        if selection and len(segments) != int(data["toSections"][1]) - first + 1:
            raise ValueError("Unexpected segment count for " + key)
        # Mirror the original API snapshot transform. Verify the entire ordered edition in one match.
        segments = [re.sub(r"<[^>]+>", " ", text) for text in segments]
        whole_edition = " ".join(segments)
        start = body.find(whole_edition)
        if not whole_edition.strip() or start < 0 or body.find(whole_edition, start + 1) != -1:
            raise ValueError("Edition does not uniquely match the stored text of " + key)
        index[key] = {"sha256": digest(body), "edition": version["versionTitle"], "license": version["license"],
                      "folio": data["sectionRef"], "first": first, "start": start,
                      "lengths": [len(text) for text in segments]}
    if set(index) != set(EDITIONS):
        raise ValueError("Missing registered Sefaria page")
    return index


@lru_cache(maxsize=1)
def index():
    return json.loads(INDEX.read_bytes())


def edition(url, body):
    key = page_key(url)
    if key not in EDITIONS:
        return None
    entry = index()[key]
    if digest(body) != entry["sha256"]:
        return None
    return entry


def sections(entry, body):
    start = entry["start"]
    for number, size in enumerate(entry["lengths"], start=entry["first"]):
        text = body[start:start + size]
        if text.strip():
            yield f"{entry['folio']}:{number}", text
        start += size + 1


if __name__ == "__main__":
    INDEX.write_text(json.dumps(build_index(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
