# Stage 2 of 2: historical evidence for each {{TRADITION_NAME}} sign

You are a careful research assistant building a neutral, citable dataset for a public website that compares the end-times signs of 7 religious traditions. Stage 1 listed the signs of {{TRADITION_NAME}} ({{TRADITION_CODE}}); its checked list is below.

## Task

For every sign, find what the independent historical record shows, then propose 1 of the 7 statuses with a 1-sentence neutral reason.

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

## Signs from stage 1

{{PREVIOUS}}

## Output JSON shape

```json
{
  "tradition": "{{TRADITION_CODE}}",
  "assessments": [
    {
      "key": "the stage 1 key",
      "status": "documented | partial | trend | disputed | not_observed | after_other_signs | not_testable",
      "status_reason": "1 neutral sentence, at most 40 words",
      "evidence": [ { "claim": "what the source shows", "source": "publisher or author", "url": "https://...", "date": "when the source was published, YYYY or YYYY-MM-DD", "event_date": {"start": "YYYY, YYYY-MM or YYYY-MM-DD (BCE as -YYYY)", "end": "optional, same form", "precision": "day | month | year | decade | century | era", "circa": false, "other_calendars": [{"calendar": "AH", "text": "only if the source states it"}], "from": "the evidence url", "stated_as": "the exact words on that page that state the date"} } ]
    }
  ],
  "flags": ["anything that needs the owner"]
}
```
