# Method: how a sign gets its status

This page is the rule book for every record on the site. Every record shows how far it has been checked.

## 1. Stance

The site is an evidence audit that aims to be neutral. It reports what each tradition's own texts say and what the historical record shows.

It never states or implies that any religion, prophecy or messianic claim is true or false. It names claimants, living or dead, and always presents their identification as a claim.

"Matches the wording" means only that: an event fits the words of the text. It does not mean a prophecy was fulfilled.

## 2. The 7 statuses

| Status | Label on the site | When it applies |
| --- | --- | --- |
| `documented` | Documented match | Independent historical sources record an event that matches every element of the text's wording |
| `partial` | Partial match | Sources record an event that matches some, but not all, elements of the wording |
| `trend` | Measurable trend | A measurable trend matching the wording exists, with a named data source and its numbers |
| `disputed` | Disputed | Adherents claim a match, but scholars of that tradition disagree on the reading or the event |
| `not_observed` | Not observed | No documented event matches the wording |
| `after_other_signs` | Placed later by the text | The text itself places the sign after other signs that are not observed (for example after the messianic figure appears) |
| `not_testable` | Not testable | The wording is symbolic, supernatural or undated, so no evidence can confirm or rule it out |

Each record carries exactly 1 status, its evidence (sources with links) and 1 neutral sentence explaining why.

## 3. Sources

1. The sign's wording must be quoted from a primary text of that tradition (scripture, canonical hadith, Talmud, Purana, sutta, Avesta).

2. Every quote is compared word for word with a pinned copy of its text: a source file fixed to 1 commit, a dated API snapshot (Sefaria), or a dated copy of the exact page the quote cites. The only allowed differences are Unicode normalization (NFC), whitespace, curly versus straight quote marks and dashes, Arabic or Hebrew diacritics, and an ellipsis marking an omission. A quote that differs is labelled, not hidden.

3. Every record names the work, the edition or translation, the exact location (chapter and verse, or collection and hadith number) and the source URL.

4. Historical evidence must come from sources independent of the claim: encyclopedias, peer-reviewed work, official statistics, or reputable news archives. Never a single blog or a devotional site alone.

5. Hadith grading follows the grading given in the source collection or a named scholar; the record names it. A weak (da'if) or fabricated (mawdu') hadith is listed only with its grading shown.

6. Every evidence item shows when its event happened, only as its own note or its cited page states it. The record keeps the exact words that state the date and where they come from ("note" or the page's URL), and every year it shows must appear in those words (BCE only when they say BC or BCE). The precision stays as stated (day, month, year, decade, century or a named era), "c." marks an approximate date, and another calendar (AH, AM…) appears only when the source gives it; no date is converted or estimated. When neither states a date, the item says "date not stated". Checked dates live in `data/event-dates/<CODE>.json`, keyed by sign id and evidence URL, so they survive re-imports.

## 4. Wording rules

- Present tense, third person, no adjectives that judge ("clearly", "miraculously", "sadly").

- Attribute every belief: "Sunni sources describe…", never "The Mahdi will…".

- Claimants are named, living or dead, and always as a claim: "Followers of X claim that he is…", never "X is…". Owner decision 2026-12-12.

## 5. Review

1. OpenAI deep research proposes signs, quotes, statuses and evidence.

2. `pipeline/import_research.py` compares every quote with the pinned source files and labels it: matches, differs, or not yet checked (no pinned text yet). Owner decision 2026-12-12: signs publish at once with these labels; the site shows each label.

3. Claude audits each status against this page.

4. The owner checks each tradition on the live site and signs it off. Scholar review is planned later.

## 6. When the process stops and asks the owner

- A source's license forbids reuse.

- Scholars dispute the method itself for a tradition (for example whether its texts make predictions at all).
