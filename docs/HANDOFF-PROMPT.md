# Handoff prompt: Messiah Signs Tracker, next 10 steps

Paste everything below the line into a new Claude Code chat on the other PC. Written 2026-12-12 18:55 (Dallas).

---

You are continuing **Messiah Signs Tracker**, a public website that lists the end-times signs of 7 religious traditions, quotes each sign from its holy text, checks every quote word for word against a stored copy of that text, and rates each sign with 1 of 7 evidence statuses.

**Goal of this run:** collect as many well-sourced signs as possible for each of the 7 traditions, then check them. Accuracy beats volume: a sign with an invented reference is worse than no sign.

## Where things are

- Repo (public): https://github.com/Solarity-AI/messiah-signs-tracker. Live site: https://messiah-signs.solarityai.com (GitHub Pages; every push to `main` that touches `data/`, `site/` or `docs/assets/` redeploys it in ~1 min).

- Read first, in this order: `README.md`, `docs/METHOD.md` (the rules every record follows), `PLAN.md`, `data/traditions.yaml`, `docs/prompts/_rules.md` and `docs/prompts/stage-full.md`.

- Tradition codes: ISL-SUN (Sunni Islam), CHR (Christianity), JUD (Judaism), ISL-SHI (Shia Islam, Twelver), HIN (Hinduism), BUD (Buddhism), ZOR (Zoroastrianism).

- State on 2026-12-12 18:55: 149 signs live (ISL-SUN 25, CHR 28, JUD 20, ISL-SHI 18, HIN 20, BUD 19, ZOR 19); 239 quotes, of which 229 match their stored text, 7 differ, 3 are unchecked. OpenAI research spent $22.98 of the $50 cap in `pipeline/budget.json`.

## Setup on this PC

1. `git clone https://github.com/Solarity-AI/messiah-signs-tracker.git` and work in that folder. The GitHub account signed in here needs write access to the repo; check with `gh api repos/Solarity-AI/messiah-signs-tracker --jq .permissions.push` (must print `true`).

2. Python 3.11+ and Node 20+: `pip install -r requirements.txt`.

3. OpenAI API key: the runner reads it from `%USERPROFILE%\.config\deep-research\openai.key` (or the path in `DEEP_RESEARCH_KEY_FILE`). If the file is missing, stop and ask the owner to create it. Never print, copy or commit the key.

4. Check everything works: `python pipeline/fetch_corpus.py --tradition ISL-SUN` (and the same for the other 6 codes), then `python pipeline/validate.py --selftest` must print `✅ 7 traditions, 149 records`.

## How the pipeline works

| Command | What it does |
| --- | --- |
| `node pipeline/deep_research.mjs prompt <CODE> full` | Prints the filled research prompt |
| `node pipeline/deep_research.mjs submit <CODE> full` | Starts 1 OpenAI deep-research run (refuses past the budget cap) |
| `node pipeline/deep_research.mjs collect --wait` | Saves finished runs to `research/<CODE>-stage-<stage>.json` and the ledger |
| `node pipeline/deep_research.mjs status` | Lists runs, cost and the cap |
| `python pipeline/fetch_corpus.py --tradition <CODE> [--force]` | Stores the tradition's texts in `corpus/` (pinned files, Sefaria API, dated copies of cited pages and PDFs) |
| `python pipeline/import_research.py <CODE>` | Turns research JSON into `data/signs/<CODE>.json`, labels every quote matched, unmatched or not_checked, applies `data/overrides/<CODE>.json` |
| `python pipeline/validate.py --selftest` | Schema and quote checks; must pass before every push |
| `python site/build.py` | Builds the site into `site/dist` (CI does this on deploy) |
| `bash pipeline/autopublish.sh` | Loop: collect, import, validate, commit and push each finished run |

OpenAI limits: at most 3 runs in flight, submitted at least 75 s apart (7 at once hit the tokens-per-minute limit). A run takes 5–15 min.

## Rules

- Follow `docs/METHOD.md`. Neutral stance: never state or imply that a religion or prophecy is true or false. Name claimants, living or dead, always as a claim ("Followers of X claim that he is…").

- Never invent a reference, quote, number or statistic. Every quote must be checked by `import_research.py`; never mark a quote matched by hand.

- Owner-approved wording changes go in `data/overrides/<CODE>.json`, never only in `data/signs/` (re-imports overwrite it).

- Budget: never raise `capUsd` in `pipeline/budget.json` yourself; the owner sets it. Current owner decision: `<cap: $50; ask the owner before passing it>`.

- Shipping: data updates (`data/`, `research/`, `corpus/`) go straight to `main` once `validate.py` passes, so the owner sees them live at once. Code changes (`pipeline/`, `site/`, `schemas/`, workflows) go through a branch and a pull request that references issue #1, merged once CI is green. GitHub-hosted runners only: the repo is public.

- After each step: push, confirm the live site shows the change (`curl -s https://messiah-signs.solarityai.com/ | grep -c <text>`), tick the step on issue #1 with 1 proof line, and go straight to the next step.

- Stop and ask the owner only when: a source's license forbids reuse, scholars dispute the method itself for a tradition, or the budget cap would be passed.

## The 10 steps

| # | Step | Done when |
| --- | --- | --- |
| 1 | Fix the 7 differing quotes: replace each with the exact wording of its stored passage (`corpus/`), and retry the 3 unchecked BUD quotes from another copy of the Maitreya prophecy | `import_research.py` reports 0 unmatched and at most 3 not_checked across all 7 |
| 2 | Add a "more signs" research stage: `docs/prompts/stage-more.md` that lists the signs already found (titles and keys) and asks for new ones only, by theme: minor signs, major signs and the figure, cosmic and natural signs, and each sub-tradition's own texts (e.g. Catholic, Orthodox and Protestant; Talmud and Midrash; Theravada and Mahayana; Vaishnava Puranas; Pahlavi texts). The runner gets stage names `more-1` to `more-4`; the importer merges every `research/<CODE>-stage-*.json`, keeps existing ids stable and skips duplicates by key and title | 1 test run for 1 tradition adds new signs and keeps every old id |
| 3 | Run the 4 "more" passes for all 7 traditions (28 runs, about $2.5 each), 3 in flight at a time, publishing each as it lands | Each tradition has at least 50 signs, or a line in issue #1 saying the texts hold fewer |
| 4 | Merge near-duplicates across passes (same passage or same event): keep 1 record and fold the extra passages into it | No 2 records in a tradition share a quote locator |
| 5 | Store canonical full texts where a clean source exists, replacing page copies: Shia hadith (Thaqalayn), Talmud tractates (Sefaria API), Puranas (GRETIL or Wisdomlib), Avesta (avesta.org), Chinese Agamas (SuttaCentral or CBETA) | Each new source is pinned in `traditions.yaml` and the matched-quote count does not drop |
| 6 | Audit every status against METHOD.md section 2 (an AI review per tradition): wrong status, judging words, a belief stated as fact; set `review.claude_audit` to the date | Every record has `claude_audit` set; changes listed in issue #1 |
| 7 | Check every evidence link: each URL answers HTTP 200 and supports its claim; replace or drop dead ones | A link-check script reports 0 dead links |
| 8 | Site search and filters: search box, filters by tradition, status, category and quote label, sorting, a count ("12 of 340"), filter state in the address, and 1 page per sign with its own link | The filters work on the live site at 360, 1536 and 2560 px wide |
| 9 | Comparison page: signs shared across traditions by theme (moral decline, wars, false messiahs, cosmic signs), each cell linking to the signs | The page lists every theme with counts for all 7 traditions |
| 10 | Wrap up: SEO basics (titles, descriptions, sitemap, social preview image), README and PLAN.md updated to the new state, issue #1 updated | README numbers match the live site |

## Report back

At the end, write a short report in issue #1: signs per tradition before and after, quotes matched, differing and unchecked, OpenAI cost from `node pipeline/deep_research.mjs status`, and anything that needs the owner.
