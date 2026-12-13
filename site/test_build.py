# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Regression checks for the published URL map and records with multiple events."""
import copy
import struct
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import build


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.links = {}
        self.meta = {}
        self.ids = set()
        self.parts = []
        self.hrefs = set()
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link":
            self.links[attrs["rel"]] = attrs["href"]
        if tag == "meta":
            key = attrs.get("name") or attrs.get("property") or attrs.get("http-equiv")
            if key:
                self.meta[key] = attrs["content"]
        if tag == "a":
            self.hrefs.add(attrs["href"])
        if "id" in attrs:
            self.ids.add(attrs["id"])

    def handle_data(self, data):
        self.parts.append(data)


class StaticPublication(unittest.TestCase):
    def test_tradition_preview_uses_first_sign_and_its_primary_event_date(self):
        traditions, catalog = build.load()
        tradition = traditions[0]
        first, second = catalog[tradition["code"]][:2]
        dated = {"start": "1945", "precision": "year", "from": "note", "stated_as": "1945"}
        other_date = dict(dated, start="1960", stated_as="1960")
        primary = dict(first, title="A sign & its sources", status="partial",
                       evidence=[{"event_date": {"not_stated": True}}, {"event_date": dated}])
        other = dict(second, evidence=[{"event_date": other_date}])
        group = dict(primary, related_signs=[primary, other], evidence=other["evidence"] + primary["evidence"])
        card = build.tradition_card(tradition, [group, dict(second, status="partial")])
        preview = card.split("</details>")[-1]
        self.assertIn(f'<a href="{build.sign_href(first)}">A sign &amp; its sources</a>', preview)
        self.assertIn(build.chip("partial"), preview)
        self.assertIn(build.dchip(dated), preview)
        self.assertNotIn(build.dchip(other_date), preview)

        primary["evidence"] = [{"event_date": {"not_stated": True}}]
        self.assertNotIn('class="dchip', build.main_sign_preview(group))
        self.assertNotIn('class="main-sign"', build.tradition_card(tradition, []))

    def test_home_match_cards_follow_the_catalog(self):
        traditions, original = build.load()
        first, second = (t["code"] for t in traditions[:2])
        catalog = {
            first: [dict(original[first][0], status="documented")],
            second: [dict(original[second][0], status="documented"),
                     dict(original[second][1], status="trend")],
        }
        for last_status, partial_count in (("trend", 0), ("partial", 1)):
            with self.subTest(partial_count=partial_count):
                catalog[second][-1]["status"] = last_status
                home = build.index(traditions, catalog)
                listing = build.explorer(traditions, catalog)
                for status, count in (("documented", 2), ("partial", partial_count)):
                    self.assertIn(f'href="signs.html?status={status}"><b>{count}</b>', home)
                    label = build.STATUS[status][1]
                    self.assertIn(f'<option value="{status}">{label} ({count})</option>', listing)

    def test_group_alias_and_index(self):
        traditions, original = build.load()
        events = copy.deepcopy(next(signs[:2] for signs in original.values() if len(signs) >= 2))
        first, second = events
        second.update(title="Former event with a distinct title", status="not_testable",
                      status_reason="This event describes a supernatural change.")
        group = dict(first, related_signs=events, quotes=first["quotes"] + second["quotes"],
                     evidence=first["evidence"] + second["evidence"])
        catalog = {t["code"]: [] for t in traditions}
        catalog[first["tradition"]] = [group]
        with tempfile.TemporaryDirectory() as directory:
            dist = Path(directory)
            with patch.object(build, "DIST", dist), patch.object(build, "load", return_value=(traditions, catalog)):
                build.main()
            self.check_publication(dist, first, second)

    def check_publication(self, dist, first, second):
        primary = build.sign_href(first)
        retired = build.sign_href(second)
        target = first["id"] + ".html#event-" + second["id"]
        paths = {"", "signs.html", "compare.html", "method.html", primary}
        sitemap = ET.parse(dist / "sitemap.xml")
        urls = [node.text for node in sitemap.findall(".//{*}loc")]
        self.assertCountEqual(urls, [build.BASE_URL + path for path in paths])
        for path in paths | {retired}:
            page = Page(dist / (path or "index.html"))
            expected = build.BASE_URL + (primary if path == retired else path)
            self.assertEqual(page.links["canonical"], expected)
            self.assertEqual(page.meta["og:url"], expected)
            self.assertTrue(page.meta["description"])
            self.assertEqual(page.meta["og:image"], build.BASE_URL + build.PREVIEW)
            self.assertEqual(page.meta["twitter:card"], "summary_large_image")
        png = (dist / build.PREVIEW).read_bytes()
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", png[16:24]), (1200, 630))
        alias = Page(dist / retired)
        self.assertIn(target, alias.hrefs)
        self.assertEqual(alias.meta["refresh"], "0; url=" + target)
        self.assertIn("noindex", alias.meta["robots"])
        group = Page(dist / primary)
        for event in (first, second):
            self.assertIn("event-" + event["id"], group.ids)
            self.assertIn(event["status_reason"], group.parts)
            self.assertIn(event["title"], group.parts)
            for quote in event["quotes"]:
                self.assertIn(quote["text"], group.parts)
        self.assertTrue(any("Primary event status" in part for part in group.parts))
        explorer = (dist / "signs.html").read_text(encoding="utf-8")
        self.assertEqual(explorer.count('class="row"'), 1)
        self.assertIn(build.fold(second["id"]), explorer)
        self.assertNotIn(retired, Page(dist / "signs.html").hrefs)


if __name__ == "__main__":
    unittest.main()
