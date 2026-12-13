# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Check frozen selections from dated pages or transcribed print editions."""
import hashlib
import json
from urllib.parse import urlsplit


def fingerprint(snapshot):
    # Include the bibliographic metadata, printed locations, text and citation URLs.
    content = {k: v for k, v in snapshot.items() if k != "commit"}
    encoded = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256-" + hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def check_snapshot(source, snapshot):
    if (snapshot.get("source_id") != source["id"]
            or any(snapshot.get(k) != source[k] for k in ("work", "commit", "repo", "path", "license"))
            or fingerprint(snapshot) != source["commit"]):
        raise ValueError("snapshot differs from the registered edition")
    entries, urls = snapshot.get("entries"), snapshot.get("entry_urls")
    if not isinstance(entries, dict) or not entries or not isinstance(urls, dict) or entries.keys() != urls.keys():
        raise ValueError("each passage needs its own citation")
    for location, variants in entries.items():
        if not location.strip() or not isinstance(variants, list) or not variants or not all(
                isinstance(t, str) and t.strip() for t in variants):
            raise ValueError(f"empty passage at {location}")
        link = urlsplit(urls[location])
        if link.scheme != "https" or not link.hostname:
            raise ValueError(f"invalid citation at {location}")
