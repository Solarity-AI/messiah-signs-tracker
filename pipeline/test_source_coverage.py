# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research_sources import examined_excerpts, normalized, packet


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


if __name__ == "__main__":
    unittest.main()
