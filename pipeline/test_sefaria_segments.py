# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
import json
import unittest

from import_research import verified_page_segment
from research_sources import page_passages, page_work_names
from sefaria_segments import EDITIONS, ROOT, page_key


class SefariaPassages(unittest.TestCase):
    entries = json.loads((ROOT / "corpus/web-jud.json").read_bytes())["entries"]

    def test_every_registered_page_has_edition_verified_segments(self):
        seen = {}
        for url, (body,) in self.entries.items():
            key = page_key(url)
            if key not in EDITIONS:
                continue
            names = page_work_names(url, body)
            self.assertIn(EDITIONS[key], names[0])
            segments = list(page_passages(url, body))
            self.assertTrue(all(text in body for _, text in segments))
            seen[key] = len(segments)
        self.assertEqual(seen, {"Sanhedrin.97a.2-3": 2, "Sanhedrin.97b": 17, "Sanhedrin.98a": 21,
                                "Sukkah.52a.2": 1, "Berakhot.34b": 32})

    def test_a_subrange_and_its_edition_cannot_be_interchanged(self):
        url = "https://www.sefaria.org/Sanhedrin.97a.2-3"
        body, = self.entries[url]
        name, = page_work_names(url, body)
        (first, text), (second, _) = list(page_passages(url, body))
        self.assertEqual((first, second), ("Sanhedrin 97a:2", "Sanhedrin 97a:3"))
        self.assertTrue(verified_page_segment(url, name, first, text, self.entries))
        self.assertFalse(verified_page_segment(url, name, second, text, self.entries))
        self.assertFalse(verified_page_segment(url, "Sanhedrin, an unidentified translation", first, text, self.entries))
        self.assertFalse(verified_page_segment(url, name, first, text, {url: [body + " updated"]}))


if __name__ == "__main__":
    unittest.main()
