# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research_sources import examined_excerpts, normalized, packet, page_passages


class PacketCoverage(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "raw/source-packets").mkdir(parents=True)
        (self.root / "research").mkdir()
        self.stage = "more-schools-2"
        self.run = "CHR-stage-" + self.stage
        self.receipt = self.root / "raw/source-packets" / (self.run + ".json")
        self.passage = {"source_id": "fixture", "work": "Test", "url": "https://example.org",
                        "locator": "1:2", "excerpt": "An artificial fixture."}
        self.receipt.write_text(json.dumps({"tradition": "CHR", "theme": "schools", "stage": self.stage,
                                            "passages": [self.passage]}), "utf-8")
        self.response = {"id": "resp_1", "status": "completed", "metadata": {
            "project": "messiah-signs-tracker", "run": self.run,
            "packet_sha256": hashlib.sha256(self.receipt.read_bytes()).hexdigest()}}
        self.raw = self.root / "raw" / (self.run + ".json")
        self.raw.write_text(json.dumps(self.response), "utf-8")
        self.output = self.root / "research" / (self.run + ".json")
        self.output.write_text(json.dumps({"tradition": "CHR", "signs": []}), "utf-8")
        self.ledger("completed", "0.95")

    def ledger(self, status, cost):
        with (self.root / "research/ledger.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["run", "response_id", "status", "cost_usd"])
            writer.writerow([self.run, "resp_1", status, cost])

    def test_completed_and_settled_only(self):
        self.assertEqual(examined_excerpts("CHR", "schools", self.root), {normalized(self.passage["excerpt"])})
        self.assertFalse(examined_excerpts("CHR", "minor", self.root))
        self.assertFalse(examined_excerpts("HIN", "schools", self.root))
        for status, cost in [("queued", ""), ("completed", ""), ("invalid_output", "0.95")]:
            self.ledger(status, cost)
            self.assertFalse(examined_excerpts("CHR", "schools", self.root))

    def test_receipt_hash_and_output_are_required(self):
        self.output.write_text('{"tradition":"CHR","signs":null}', "utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid completed"):
            examined_excerpts("CHR", "schools", self.root)
        self.receipt.write_bytes(self.receipt.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "does not match"):
            examined_excerpts("CHR", "schools", self.root)

    def test_older_completed_run_without_capture_adds_no_coverage(self):
        self.receipt.unlink()
        self.response["metadata"].pop("packet_sha256")
        self.raw.write_text(json.dumps(self.response), "utf-8")
        self.assertFalse(examined_excerpts("CHR", "schools", self.root))

    def test_followup_skips_scanned_text_only_for_the_same_theme(self):
        (self.root / "data/signs").mkdir(parents=True)
        (self.root / "data/signs/CHR.json").write_text("[]", "utf-8")
        (self.root / "data/traditions.yaml").write_text("traditions: [{code: CHR, sources: []}]", "utf-8")
        rows = [(4, "first", self.passage)]
        with patch("research_sources.ROOT", self.root), patch("research_sources.candidates", return_value=rows):
            self.assertEqual(packet("CHR", "schools", stage="more-schools-3")["passages"], [])
            self.assertEqual(packet("CHR", "cosmic", stage="more-cosmic-2")["passages"], [self.passage])
            other = {**self.passage, "locator": "1:3", "excerpt": "Another artificial fixture."}
            rows.append((3, "second", other))
            self.assertEqual(packet("CHR", "schools", stage="more-schools-3")["passages"], [other])

    def test_fill_respects_section_diversity_receipts_and_packet_limits(self):
        (self.root / "data/signs").mkdir(parents=True)
        (self.root / "data/traditions.yaml").write_text("traditions: [{code: CHR, sources: []}]", "utf-8")
        published = {**self.passage, "locator": "1:4", "text": "Different clause.",
                     "corpus_locator": self.passage["url"], "verification": "matched"}
        (self.root / "data/signs/CHR.json").write_text(json.dumps([{"quotes": [], "evidence": [],
            "related_signs": [{"quotes": [published]}]}]), "utf-8")
        def item(locator, excerpt):
            return {**self.passage, "locator": locator, "excerpt": excerpt, "corpus_locator": self.passage["url"]}
        a, b, c, d = item("1:2", "First"), item("1:2", "Second"), item("1:3", "Third"), item("1:2", "Fourth")
        candidates = [self.passage, a, b, item("1:4", "New text from published section"), item("1:2", "Second"),
                      c, item("1:2", "x" * 3000), d]
        rows = [(100 - i, str(i), entry) for i, entry in enumerate(candidates)]
        with patch("research_sources.ROOT", self.root), patch("research_sources.candidates", return_value=rows), \
                patch("research_sources.MAX_BYTES", 2400):
            result = packet("CHR", "schools")
            self.assertEqual(result["passages"], [a, c, b, d])
            self.assertLessEqual(len(json.dumps(result, ensure_ascii=False).encode()), 2400)
            with patch("research_sources.MAX_PASSAGES", 3):
                self.assertEqual(packet("CHR", "schools")["passages"], [a, c, b])

    def test_toh199_notes_do_not_become_numbered_primary_sections(self):
        url = "https://84000.co/translation/toh199"
        body = " ".join(f"1.{n}  Primary segment {n}." for n in range(1, 37))
        text = body + " c.  Colophon c.1 Translator. 1.34  Later glossary."
        rows = dict(page_passages(url, text))
        self.assertEqual(rows["Toh 199 §1.34"], "Primary segment 34.")
        self.assertEqual(rows["Toh 199 §1.36"], "Primary segment 36.")
        self.assertEqual(len(rows), 36)
        self.assertEqual(list(page_passages(url, body)), [])


if __name__ == "__main__":
    unittest.main()
