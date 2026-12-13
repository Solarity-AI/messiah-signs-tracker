"""Regression checks for repeated passes, passage selectors, evidence and review import."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import import_research as importer
from sign_groups import consolidate, events
from validate import check_audits, check_unique_locators, load_schema


class RepeatedPassTest(unittest.TestCase):
    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def sign(self, title, text, loc="1:3", url="https://example.org/book"):
        return {"title": title, "key": title.lower(), "passages": [
            {"work": "Book", "locator": loc, "url": url, "quote": text}],
            "status": "not_testable", "status_reason": "No dated event is stated."}

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        root_patch = patch.object(importer, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.write("data/traditions.yaml", {"traditions": [{"code": "CHR", "sources": [
            {"id": "book", "commit": "edition"}, {"id": "web-chr", "commit": "dated-copy"}]}]})
        self.write("corpus/book.json", {"entries": {"1:3": ["The sun rises. The moon sets."],
            "1:4": ["The stars shine."], "1:5": ["The moon sets."], "2:1": ["A different passage."]}})
        self.write("corpus/web-chr.json", {"entries": {
            "https://example.org/book": ["The sun rises. The moon sets. The stars shine."],
            "https://example.org/other": ["A different passage."]}})
        self.write("research/CHR-stage-full.json", {"signs": [
            self.sign("Sunrise", "The sun rises."), self.sign("Moonset", "The moon sets.", "1:5")]})
        (self.root / "research/ledger.csv").write_text(
            "submitted_at,run,response_id,status\n1,CHR-stage-full,first,completed\n"
            "2,CHR-stage-more-cosmic,second,completed\n", encoding="utf-8")

    def test_add_merge_repeat_and_audit(self):
        baseline, _ = importer.build("CHR")
        self.write("data/signs/CHR.json", baseline)
        repeated = self.sign("Sun appears", "The sun rises.")
        repeated["evidence"] = [{"source": "Archive", "url": "https://example.org/history",
                                 "claim": "The archive describes the evidence."}]
        alias = self.sign("SUNRISE", "A different passage.", "2:1", "https://example.org/other")
        new_sign = self.sign("Stars shine", "The stars shine.", "1:4")
        self.write("research/CHR-stage-more-cosmic.json", {"signs": [repeated, new_sign, alias]})
        self.write("data/audit/CHR.json", [{"id": "CHR-003", "audit_date": "2026-12-12",
            "new_status": "not_observed", "status_reason": "No dated record matches all elements."}])
        records, _ = importer.build("CHR")
        self.assertEqual([(r["id"], r["title"]) for r in records[:2]],
                         [(r["id"], r["title"]) for r in baseline])
        self.assertEqual([r["id"] for r in records], ["CHR-001", "CHR-002", "CHR-003"])
        self.assertEqual(records[0]["evidence"], [{**repeated["evidence"][0],
                                                   "event_date": {"not_stated": True, "checked": []}}])
        self.assertEqual(len(records[0]["quotes"]), 2)
        self.assertEqual(records[0]["quotes"][0]["corpus_locator"], "1:3")
        self.assertEqual(records[0]["quotes"][0]["locator"], "1:3")
        self.assertEqual(records[1]["quotes"][0]["locator"], "1:5")
        self.assertFalse(check_unique_locators({"CHR": records}))
        self.assertEqual(records[2]["review"]["research_run"], "second")
        self.assertEqual(records[2]["review"]["claude_audit"], "2026-12-12")
        self.assertEqual(records[2]["status"], "not_observed")
        self.write("data/signs/CHR.json", records)
        self.assertEqual(importer.build("CHR")[0], records)

    def test_shared_passages_consolidate_transitively_after_individual_audits(self):
        sun = self.sign("Sunrise", "The sun rises.")
        moon = self.sign("Moonset", "The moon sets.")
        star = self.sign("Starlight", "The stars shine.", "1:4")
        moon["passages"].append(star["passages"][0])
        root = self.root
        old = importer.build("CHR")[0]
        for r in old:
            r["review"]["owner_signoff"] = "2026-12-11"
        self.write("data/signs/CHR.json", old)
        self.write("research/CHR-stage-full.json", {"signs": [sun, moon, star]})
        # This third event has its own established ID; sharing a quotation must preserve it.
        self.write("data/signs/CHR.json", [*old, {**old[1], "id": "CHR-003", "title": "Starlight"}])
        self.write("data/audit/CHR.json", [
            {"id": "CHR-002", "audit_date": "2026-12-13", "new_status": "not_observed",
             "reason": "The source gives no independently documented date."}])
        records, _ = importer.build("CHR")
        self.assertEqual(len(records), 1)
        group = records[0]
        originals = events(group)
        self.assertEqual([m["id"] for m in originals], ["CHR-001", "CHR-002", "CHR-003"])
        self.assertEqual(group["title"], sun["title"])
        self.assertEqual(group["status"], "not_testable")
        self.assertEqual(originals[1]["status"], "not_observed")
        self.assertIsNone(group["review"]["claude_audit"])
        self.assertEqual(group["review"]["owner_signoff"], "2026-12-11")
        self.assertFalse(check_audits({"CHR.json": importer.read(root / "data/audit/CHR.json")}, {"CHR": records}))
        self.assertEqual(len(group["quotes"]), 3)
        self.assertFalse(check_unique_locators({"CHR": records}))
        load_schema("sign.schema.json").validate(group)
        self.write("data/signs/CHR.json", records)
        self.assertEqual(importer.build("CHR")[0], records)
        stamps = [{"id": m["id"], "audit_date": f"2026-12-{12+i}", "reason": "The review confirms this assessment."}
                  for i, m in enumerate(originals)]
        self.write("data/audit/CHR.json", stamps)
        self.assertEqual(importer.build("CHR")[0][0]["review"]["claude_audit"], "2026-12-14")

    def test_separate_page_verses_and_reviewed_equivalent_events(self):
        records, _ = importer.build("CHR")
        for i, r in enumerate(records, 1):
            q = r["quotes"][0]
            q.update(source_id="web-chr", corpus_locator="https://example.org/book", locator=f"1:{i}")
        self.assertEqual(len(consolidate(records, {})), 2)
        merged = consolidate(records, {"CHR-002": {"merge_into": "CHR-001", "merge_reason": "Same reviewed event."}})
        self.assertEqual([m["id"] for m in merged[0]["related_signs"]], ["CHR-001", "CHR-002"])
        self.assertEqual(len(merged[0]["quotes"]), 2)
        with self.assertRaisesRegex(ValueError, "Unknown related sign"):
            consolidate(records, {"CHR-002": {"merge_into": "CHR-099"}})
        for r in records:
            r["quotes"][0]["locator"] = "1:1 · “" + r["quotes"][0]["text"] + "”"
        self.assertTrue(any("share" in e for e in check_unique_locators({"CHR": records})))

    def test_overrides_cannot_verify_text_on_another_page(self):
        self.write("data/overrides/CHR.json", {"CHR-001": {
            "passages": {"0": {"url": "https://example.org/other", "source_id": "web-chr"}}}})
        records, _ = importer.build("CHR")
        self.assertEqual(records[0]["quotes"][0]["verification"], "unmatched")
        self.write("data/overrides/CHR.json", {"CHR-001": {
            "passages": {"0": {"url": "https://example.org/other", "quote": "A different passage.", "locator": "2:1"}}}})
        records, _ = importer.build("CHR")
        self.assertEqual(records[0]["quotes"][0]["verification"], "matched")

    def test_event_dates_survive_reimport_and_reject_guesses(self):
        url = "https://example.org/history"
        signs = [self.sign("Sunrise", "The sun rises."), self.sign("Moonset", "The moon sets.", "1:5")]
        signs[0]["evidence"] = [{"source": "Archive", "url": url, "claim": "The archive records a sunrise in 1910."}]
        signs[1]["evidence"] = [{"source": "Archive", "url": url, "claim": "The archive records a moonset.",
                                 "event_date": {"start": "1911", "precision": "year", "circa": False, "from": url,
                                                "stated_as": "a moonset recorded in 1910"}}]
        self.write("research/CHR-stage-full.json", {"signs": signs})
        corrected = url + "/edition"
        self.write("data/overrides/CHR.json", {"CHR-001": {"evidence_urls": {url: corrected}}})
        self.write("data/event-dates/CHR.json", {"CHR-001": {corrected: {
            "start": "1910", "precision": "year", "circa": True, "from": "note",
            "stated_as": "a sunrise in 1910"}}, "CHR-009": {url: {"not_stated": True, "checked": ["note"]}}})
        records, flags = importer.build("CHR")
        self.assertEqual(records[0]["evidence"][0]["url"], corrected)
        self.assertEqual(records[1]["evidence"][0]["url"], url)
        self.assertEqual(records[0]["evidence"][0]["event_date"]["start"], "1910")
        # A research date whose year is not in its quoted words is dropped, never published.
        self.assertEqual(records[1]["evidence"][0]["event_date"], {"not_stated": True, "checked": []})
        self.assertTrue(any("dropped" in f for f in flags))
        self.assertTrue(any("CHR-009" in f for f in flags))
        self.write("data/signs/CHR.json", records)
        self.assertEqual(importer.build("CHR")[0], records)

    def test_new_quote_somewhere_else_in_the_book_is_held(self):
        item = self.sign("Wrong verse", "The moon sets.", "1:4")
        self.write("research/CHR-stage-more-cosmic.json", {"signs": [item]})
        records, flags = importer.build("CHR")
        self.assertEqual(len(records), 2)
        self.assertTrue(any("Wrong verse" in note for note in flags))

    def test_audit_finding_preserves_published_reason_and_owner_approval(self):
        baseline, _ = importer.build("CHR")
        baseline[0]["review"]["owner_signoff"] = "2026-12-11"
        self.write("data/signs/CHR.json", baseline)
        schema = load_schema("sign.schema.json")
        note = "The account attributes the belief to its source."
        for fields in ({"reason": note}, {"new_status": "not_testable", "reason": note},
                       {"new_status": "not_testable"}):
            with self.subTest(fields=fields):
                self.write("data/audit/CHR.json", [{"id": "CHR-001", "audit_date": "2026-12-12", **fields}])
                record = importer.build("CHR")[0][0]
                self.assertEqual(record["status_reason"], baseline[0]["status_reason"])
                self.assertEqual(record["status"], baseline[0]["status"])
                self.assertEqual(record["review"]["claude_audit"], "2026-12-12")
                self.assertEqual(record["review"]["owner_signoff"], "2026-12-11")
                self.assertEqual(record["review"].get("audit_note"), fields.get("reason"))
                schema.validate(record)

    def test_changed_status_requires_and_applies_its_rationale(self):
        audit = {"id": "CHR-001", "audit_date": "2026-12-12", "new_status": "not_observed"}
        for fields in ({}, {"reason": "   "}, {"reason": "Short"}):
            with self.subTest(fields=fields):
                self.write("data/audit/CHR.json", [{**audit, **fields}])
                with self.assertRaisesRegex(ValueError, "audit reason"):
                    importer.build("CHR")
        rationale = "No dated record independently documents this event."
        self.write("data/audit/CHR.json", [{**audit, "reason": rationale}])
        record = importer.build("CHR")[0][0]
        self.assertEqual(record["status"], "not_observed")
        self.assertEqual(record["status_reason"], rationale)
        self.assertNotIn("audit_note", record["review"])
        load_schema("sign.schema.json").validate(record)

    def test_publisher_verse_and_book_must_both_agree(self):
        url = "https://mechon-mamre.org/p/pt/pt1403.htm"
        entries = {"web-jud": {url: ["Joel Chapter 3 א 1 The first passage. ב 2 The second passage. ג 3 Another verse."]}}
        passage = {"source_id": "web-jud", "work": "Joel, JPS 1917", "locator": "Joel 3:2",
                   "url": url, "quote": "The second passage."}
        def label(**edits):
            return importer.verify({**passage, **edits}, {"web-jud"}, entries, strict=True)["verification"]
        self.assertEqual(label(), "matched")
        self.assertEqual(label(locator="Joel 3:1"), "unmatched")
        self.assertEqual(label(work="Ezekiel, JPS 1917"), "unmatched")
        self.assertEqual(label(locator="Ezekiel 3:2"), "unmatched")
        self.assertEqual(label(quote="The first passage. … The second passage."), "unmatched")


if __name__ == "__main__":
    unittest.main()
