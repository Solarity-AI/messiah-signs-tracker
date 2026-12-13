# Additional primary-text signs in {{TRADITION_NAME}}

Research only **{{THEME}}** for {{TRADITION_NAME}} ({{TRADITION_CODE}}), including signs connected with {{FIGURE}} where the texts make that connection. The catalog below already contains these signs. Compare the actual event, work, passage and wording before adding a record.

{{PREVIOUS}}

Find distinct signs absent from the catalog. A new name, translation, supporting passage, claimant, variant date or commentary about an existing sign does not make a new sign. A text listing multiple events may support separate records if each has a different, precisely quoted clause and a distinct meaning. Never split one event to meet a quota.

Copy a short contiguous quotation directly from the primary text you read, up to 50 words per passage. Give the edition, work, exact chapter/verse, section or hadith number and the page URL. For a text covering more than one tradition or school, identify whose reading you describe. Where commentary is relevant, include the actual primary passage. If the sources yield no new signs for this theme, return an empty signs array and explain the search limits under flags.

Use the 7 statuses from the project method. A documented match requires every element to be independently recorded. A partial match covers some elements. A trend needs a named data source and its figures. A disputed match needs an attributed claim and scholarly disagreement. Use not_observed for a lack of documented matches, after_other_signs for an explicit textual sequence, and not_testable for wording that cannot be tested. Include independent evidence for historical claims and attribute every belief.

Return the same JSON structure as the full research stage:

```json
{
  "tradition": "{{TRADITION_CODE}}",
  "signs": [{
    "key": "short-descriptive-event-key",
    "title": "Short name of the event",
    "summary": "Neutral account of what the cited primary text describes.",
    "category": "natural | social | moral | political | religious | cosmic | figure",
    "passages": [{
      "source_id": null, "work": "Source work and edition", "locator": "Exact passage location",
      "quote": "Exact words at that location", "url": "https://...", "grading": "For hadith, grade and grader"
    }],
    "status": "documented | partial | trend | disputed | not_observed | after_other_signs | not_testable",
    "status_reason": "One neutral sentence tying the status to the specific wording and evidence.",
    "evidence": [{"claim": "What the source establishes", "source": "Publisher or author", "url": "https://...", "date": "when the source was published, YYYY or YYYY-MM-DD", "event_date": {"start": "YYYY, YYYY-MM or YYYY-MM-DD (BCE as -YYYY)", "end": "optional, same form", "precision": "day | month | year | decade | century | era", "circa": false, "other_calendars": [{"calendar": "AH", "text": "only if the source states it"}], "from": "the evidence url", "stated_as": "the exact words on that page that state the date"}}]
  }],
  "flags": []
}
```
