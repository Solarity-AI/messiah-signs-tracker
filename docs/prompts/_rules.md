<!-- Shared rules, appended to every stage prompt by pipeline/deep_research.mjs so they stay identical. -->

## Rules (identical in every stage)

1. Neutral stance: report what the tradition's texts say and what historians record. Never state or imply that a religion, prophecy or messianic claim is true or false. Attribute every belief ("Sunni sources describe…").

2. Never invent a reference, quote, hadith number, verse number, grading or statistic. Every item is checked by a script against the pinned source files listed below; an item that fails is thrown away, so 1 correct item is worth more than 10 guessed ones.

3. Locators must use the numbering of the pinned files: chapter:verse for the Quran (e.g. 18:94); for hadith, the number of the hadith inside its book as used by sunnah.com's in-book reference for that collection. When you are not sure of the number, give the sunnah.com URL you read it from and set "locator_confidence" to "low".

4. Prefer primary texts. For hadith, give the grading and who graded it; include weak (da'if) narrations only when well known, with their grading.

5. Never name a living person as a claimed messiah or as the fulfilment of a sign. If a source does, write "living claimant (name withheld)" and add the item to "flags".

6. Historical evidence must come from sources independent of the claim (encyclopedias, peer-reviewed work, official statistics, reputable news archives), each with a URL.

7. Output: 1 JSON object in 1 fenced ```json block, valid JSON, nothing after it. Before the block, at most 5 lines on what you could not find.

8. Today is {{TODAY}}.

## Pinned source files for {{TRADITION_NAME}} ({{TRADITION_CODE}})

{{SOURCES}}
