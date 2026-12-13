# One-pass research: end-times signs of {{TRADITION_NAME}}, with evidence

You are a careful research assistant building a neutral, citable dataset for a public website that compares the end-times signs of 7 religious traditions. This run covers {{TRADITION_NAME}} ({{TRADITION_CODE}}), whose central end-times figure is: {{FIGURE}}.

Work fast and finish in about 20 minutes: read the main primary sources and 1–2 good scholarly overviews, then write the output. Accuracy beats volume.

## Task

1. List the signs of the end times, and of the coming of {{FIGURE}}, that the tradition's primary texts name: at most 30 signs, the best-attested first.

2. For each sign give 1–2 primary-text passages: the source, the exact locator, and a short exact quote (at most 50 words) copied from the page you read, with its URL. Never paraphrase inside "quote".

3. For each sign, check the independent historical record and pick 1 status:

| Status | When it applies |
| --- | --- |
| documented | Independent sources record an event matching every element of the wording |
| partial | Sources record an event matching some, not all, elements |
| trend | A measurable trend matches the wording, with a named data source and its numbers |
| disputed | Adherents claim a match, but scholars of the tradition disagree on the reading or the event |
| not_observed | No documented event matches the wording |
| after_other_signs | The text places it after other signs that are not observed |
| not_testable | The wording is symbolic, supernatural or undated, so no evidence can confirm or rule it out |

"Matches the wording" never means a prophecy was fulfilled; write the reason so it cannot be read that way.

## Output JSON shape

```json
{
  "tradition": "{{TRADITION_CODE}}",
  "signs": [
    {
      "key": "short-kebab-case-name",
      "title": "Plain English name of the sign, at most 12 words",
      "summary": "1-2 neutral sentences on what the texts say",
      "category": "natural | social | moral | political | religious | cosmic | figure",
      "passages": [
        { "source_id": "an id from the pinned list, or null", "work": "the work's name", "locator": "18:94, 7121 or Matthew 24:7", "quote": "exact words, at most 50", "grading": "for hadith: grade and grader", "url": "https://..." }
      ],
      "status": "documented | partial | trend | disputed | not_observed | after_other_signs | not_testable",
      "status_reason": "1 neutral sentence, at most 40 words",
      "evidence": [ { "claim": "what the source shows", "source": "publisher or author", "url": "https://...", "date": "when the source was published, YYYY or YYYY-MM-DD", "event_date": {"start": "YYYY, YYYY-MM or YYYY-MM-DD (BCE as -YYYY)", "end": "optional, same form", "precision": "day | month | year | decade | century | era", "circa": false, "other_calendars": [{"calendar": "AH", "text": "only if the source states it"}], "from": "the evidence url", "stated_as": "the exact words on that page that state the date"} } ]
    }
  ],
  "flags": ["anything that needs the owner"]
}
```
