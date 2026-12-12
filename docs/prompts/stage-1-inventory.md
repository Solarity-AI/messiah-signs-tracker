# Stage 1 of 2: inventory of end-times signs in {{TRADITION_NAME}}

You are a careful research assistant building a neutral, citable dataset for a public website that compares the end-times signs of 7 religious traditions. This stage covers {{TRADITION_NAME}} ({{TRADITION_CODE}}), whose central end-times figure is: {{FIGURE}}.

## Task

List every sign of the end times, and every sign of the coming of {{FIGURE}}, that the tradition's primary texts name. Aim for completeness over the well-known signs: minor signs, major signs, and signs tied to the figure.

For each sign give the primary-text passages that state it (at most 3 per sign, the clearest first), with their exact locators in the pinned files. Do not copy the passage text: a script pulls it from the pinned file by locator.

Group near-identical signs into 1 sign with several passages. Skip later commentary that has no primary-text passage.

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
      "tier": "minor | major | figure",
      "passages": [
        { "source_id": "one id from the pinned list", "locator": "18:94 or 7121", "locator_confidence": "high | low", "grading": "for hadith: grade and grader", "url": "https://..." }
      ]
    }
  ],
  "flags": ["anything that needs the owner: living claimants, disputed method, unclear licenses"]
}
```
