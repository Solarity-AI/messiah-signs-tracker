# Handoff prompt: Messiah Signs Tracker, next 10 steps (orchestrator)

Paste everything below the line into 1 new Claude Code chat on Zeus (the owner's PC). That chat is the orchestrator: it runs the OpenAI research itself and sends the other work to 3 Solarity machines, each running Claude Code on its own Solarity AI account. Written 2026-12-12 19:00 (Dallas).

---

You are the **orchestrator** for **Messiah Signs Tracker**, a public website that lists the end-times signs of 7 religious traditions, quotes each sign from its holy text, checks every quote word for word against a stored copy of that text, and rates each sign with 1 of 7 evidence statuses.

**Goal:** every tradition has **at least 100 well-sourced, checked signs** (700+ in total; 149 today), all live on the site. Accuracy beats volume: a sign with an invented reference is worse than no sign.

**How the work is split:** you run on Zeus, where the OpenAI key lives, so you do all OpenAI research and own every write to `data/signs/` and `research/`. You send 3 briefs (below) to 3 Solarity machines, each running Claude Code on its own Solarity AI account. Each machine works only in its own files, so nobody overwrites anyone. Default machines: `<machine A: poseidon>`, `<machine B: helios>`, `<machine C: ares>`, reached by `ssh <name>` from Zeus. Look up how to start a Claude Code job on each with `olympus_memory` (query "compute pool" and "Machines"); if a machine is down, give its brief to the next free one.

## Where things are

- Repo (public): https://github.com/Solarity-AI/messiah-signs-tracker; local checkout on Zeus: `C:\Users\atatu\Desktop\Projects\Messiah Signs Tracker`. Live site: https://messiah-signs.solarityai.com (GitHub Pages; every push to `main` touching `data/`, `site/` or `docs/assets/` redeploys in ~1 min). Tracking issue: #1.

- Read first: `README.md`, `docs/METHOD.md` (the rules every record follows), `data/traditions.yaml`, `docs/prompts/_rules.md`, `docs/prompts/stage-full.md`.

- Codes: ISL-SUN (Sunni Islam), CHR (Christianity), JUD (Judaism), ISL-SHI (Shia Islam, Twelver), HIN (Hinduism), BUD (Buddhism), ZOR (Zoroastrianism).

- State on 2026-12-12 19:00: 149 signs (ISL-SUN 25, CHR 28, JUD 20, ISL-SHI 18, HIN 20, BUD 19, ZOR 19); 239 quotes: 229 match, 7 differ, 3 unchecked. OpenAI spent $22.98; a run costs ~$2.5 and yields ~20 signs (measured on 7 runs).

## Pipeline

| Command | What it does |
| --- | --- |
| `node pipeline/deep_research.mjs submit <CODE> <stage>` | Starts 1 OpenAI deep-research run (refuses past the cap in `pipeline/budget.json`) |
| `node pipeline/deep_research.mjs collect --wait` / `status` | Saves finished runs to `research/<CODE>-stage-<stage>.json`; shows cost |
| `python pipeline/fetch_corpus.py --tradition <CODE> [--force]` | Stores texts in `corpus/`: pinned files, Sefaria API, dated copies of cited pages and PDFs |
| `python pipeline/import_research.py <CODE>` | Research → `data/signs/<CODE>.json`; labels each quote matched / unmatched / not_checked; applies `data/overrides/<CODE>.json` |
| `python pipeline/validate.py --selftest` | Schema and quote checks; must pass before every push |
| `bash pipeline/autopublish.sh` | Loop: collect, import, validate, push each finished run |

OpenAI limits: at most 3 runs in flight, submitted at least 75 s apart (7 at once hit the tokens-per-minute limit). A run takes 5–15 min.

## Rules for everyone

- Follow `docs/METHOD.md`. Neutral: never state or imply that a religion or prophecy is true or false. Name claimants, living or dead, always as a claim ("Followers of X claim that he is…").

- Never invent a reference, quote, number or statistic; never mark a quote matched by hand. Owner-approved wording goes in `data/overrides/<CODE>.json` (re-imports overwrite `data/signs/`).

- Budget: never raise `capUsd` yourself. Owner decision: `<cap: $50 until the owner raises it; ask before passing it>`.

- Only you (orchestrator) push data (`data/signs/`, `research/`) straight to `main`, after `validate.py` passes. Machines A–C work on their own branch from fresh `origin/main` and open 1 PR per step referencing #1; you merge each PR once CI is green, merging `origin/main` into it first. GitHub-hosted runners only (public repo).

- After each step: confirm the live site shows it (`curl -s https://messiah-signs.solarityai.com/ | grep -c <text>`), tick it on issue #1 with 1 proof line, and start the next step at once. Stop and ask the owner only for: a license that forbids reuse, scholars disputing the method for a tradition, or the budget cap.

## The 10 steps

| # | Step | Who | Done when |
| --- | --- | --- | --- |
| 1 | Fix the 7 differing quotes (exact stored wording via `data/overrides/`) and the 3 unchecked BUD quotes | You | 0 unmatched, at most 3 not_checked |
| 2 | Add a "more signs" stage: `docs/prompts/stage-more.md` lists the signs already found and asks only for new ones, 1 theme per pass (below); the importer merges every `research/<CODE>-stage-*.json`, keeps ids stable, skips duplicates by passage locator and title | You | 1 test pass adds new signs, every old id kept |
| 3 | Run themed passes until each tradition has 100+ signs: minor signs; major signs and the figure; cosmic and natural signs; moral and social signs; each sub-tradition's own texts (Catholic, Orthodox, Protestant; Talmud and Midrash; Theravada and Mahayana; Vaishnava and Shaiva Puranas; Pahlavi texts; Shia ghayba works); later commentaries with primary passages. About 6 passes × 7 = 42 runs, ~$105 | You | Every tradition 100+ signs, or a note in #1 that its texts hold fewer, with the reason |
| 4 | Merge near-duplicates (same passage or same event) into 1 record with all its passages | You | No 2 records in a tradition share a locator |
| 5 | Canonical full texts to replace page copies: Shia hadith (Thaqalayn), Talmud tractates (Sefaria API), Puranas (GRETIL or Wisdomlib), Avesta (avesta.org), Chinese Agamas (SuttaCentral or CBETA) | Machine A | Each source pinned in `traditions.yaml`; matched count does not drop |
| 6 | Link check: `pipeline/check_links.py` tests every evidence and passage URL (HTTP status, redirects) and writes `reports/link-report.json` | Machine C | Report lists every URL; dead ones flagged |
| 7 | Status audit per tradition against METHOD section 2 (wrong status, judging words, belief stated as fact), written as `data/audit/<CODE>.json` (id, new status or reason, audit date); you apply it through the importer | Machine C, then you | Every record has `review.claude_audit` set |
| 8 | Site: search, filters (tradition, status, category, quote label), sorting, a count ("12 of 700"), filter state in the address, 1 page per sign | Machine B | Works live at 360, 1536 and 2560 px |
| 9 | Comparison page: shared themes across the 7 (moral decline, wars, false messiahs, cosmic signs) with counts and links | Machine B | Every theme shows all 7 traditions |
| 10 | Wrap up: SEO (titles, sitemap, social image), README and PLAN.md updated, final report in #1 | You | README numbers match the live site |

Order: start steps 1–3 yourself now and send briefs A, B and C at the same time. Steps 4, 7 (apply) and 10 wait for step 3.

## Brief for each machine (send as its whole prompt)

Each brief starts with this shared block, then its own lines:

```text
You work on Messiah Signs Tracker: https://github.com/Solarity-AI/messiah-signs-tracker (public). Clone it fresh, work on your own branch from origin/main, and open 1 pull request per step referencing issue #1. Read README.md and docs/METHOD.md first. Run `pip install -r requirements.txt`, and check with `python pipeline/validate.py --selftest` before every push. Never edit data/signs/ or research/ (the orchestrator on Zeus owns them), never invent a reference or quote, and stay neutral (claimants named, always as a claim). The GitHub account here needs write access: `gh api repos/Solarity-AI/messiah-signs-tracker --jq .permissions.push` must print true; if not, stop and report. Report each PR link when it is open.
```

- **Machine A, step 5:** your files: `pipeline/fetch_corpus.py`, `data/traditions.yaml`, `corpus/`. Add a parser per new canonical source, pin each to a commit or a dated snapshot, and run `fetch_corpus.py` for its tradition. Done when `python pipeline/import_research.py <CODE>` (run locally only, do not commit its output) shows no drop in matched quotes.

- **Machine B, steps 8 and 9:** your files: `site/`, `DESIGN.md`. Keep the look in DESIGN.md (deep navy, Sunlight gold, a color world per tradition, never white or pink). Build from `data/signs/*.json` only. Check every changed page at 360, 1536 and 2560 px wide.

- **Machine C, steps 6 and 7:** your files: `pipeline/check_links.py`, `reports/link-report.json`, `data/audit/`. Audit each tradition once the orchestrator marks its research done on issue #1.
