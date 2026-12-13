# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Exercise the pin and citation checks on a disposable passage selection."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import fetch_corpus
from passage_snapshot import check_snapshot, fingerprint
from validate import check


class PassageSnapshotTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.url = "https://example.org/chapter-1"
        self.snapshot = dict(source_id="sample", work="Example", repo="example.org", path=self.url,
                             license="Test fixture", entries={"1.2": ["An example passage."]},
                             entry_urls={"1.2": self.url})
        self.snapshot["commit"] = fingerprint(self.snapshot)
        self.source = dict(id="sample", format="passage-snapshot", **{
            k: self.snapshot[k] for k in ("work", "repo", "path", "license", "commit")})
        self.target = self.root / "sample.json"
        self.target.write_text(json.dumps(self.snapshot), "utf-8")

    def test_text_and_url_are_pinned_even_on_forced_fetch(self):
        with patch.object(fetch_corpus, "CORPUS", self.root):
            self.assertTrue(fetch_corpus.fetch(self.source, True))
            for change in ({"entries": {"1.2": ["Different."]}}, {"entry_urls": {"1.2": self.url + "0"}}):
                self.target.write_text(json.dumps({**self.snapshot, **change}), "utf-8")
                with self.assertRaisesRegex(ValueError, "differs"):
                    check_snapshot(self.source, {**self.snapshot, **change})
                self.assertFalse(fetch_corpus.fetch(self.source, True))

    def test_right_text_wrong_citation(self):
        quote = dict(source_id="sample", work="Example", locator="1.2", corpus_locator="1.2",
                     text="An example passage.", url=self.url, verification="matched")
        record = dict(id="HIN-001", tradition="HIN", title="Test example", quotes=[quote], evidence=[],
                      status="not_testable", status_reason="No date is given.",
                      review=dict(research_run=None, claude_audit=None, owner_signoff=None))
        def errors(**changes):
            return check({"HIN.json": [{**record, "quotes": [{**quote, **changes}]}]},
                         {"HIN": {"sources": [self.source]}}, self.root)
        self.assertEqual(errors(), [])
        for field in ("url", "work", "locator"):
            self.assertIn("citation differs", " ".join(errors(**{field: quote[field] + "0"})))
