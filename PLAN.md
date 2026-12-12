# Messiah Signs Tracker: plan v3

Status: approved 2026-12-12 17:37; phase 0 running · updated 2026-12-12 18:05 (Dallas) on Zeus by Claude Code.

Owner answers (2026-12-12): site at messiah-signs.solarityai.com · OpenAI cap $50 · Claude alone checks quotes · statuses, traditions and prompts rebuilt as new decisions (the v2 zip was not found) · source texts committed to the repo (legal advice received).

Built from the cloud-chat handoff text and the owner's answers of 2026-12-12.

Plan v2 (`PLAN.md`), `DEEP-RESEARCH-PROMPTS.md` and `build_prompts.py` from `end-times-signs-tracker.zip` are not on this PC (searched Downloads, Desktop, Documents, OneDrive and all chat transcripts on 2026-12-12).

So this plan does not copy v2. The 7 traditions, the 7 statuses, the record schema and the 4 stage prompts stay `<from v2>` placeholders until the zip is found; phase 0 merges them in.

## 1. One-minute summary

```text
 OpenAI deep research (API, run by Claude)      Open holy texts (Sefaria, SuttaCentral, Bible DBs, hadith, Quran)
              │  candidate signs + references               │  pinned and committed
              ▼                                             ▼
        raw/ JSON ──► Claude checks every quote word for word ──► data/ records (schema-checked)
                                                              │
                                    owner sign-off per tradition
                                                              ▼
                        Static site (Astro) ──► GitHub Pages ──► messiah-signs.solarityai.com
```

| Item | Decision |
| --- | --- |
| Name and repo | Messiah Signs Tracker · public `Solarity-AI/messiah-signs-tracker` |
| Stance | Neutral evidence audit |
| Data | OpenAI deep research by API (no pastes), then Claude checks every quote |
| Scope | All 7 traditions, Sunni Islam (ISL-SUN) first |
| Review | Claude audit plus owner sign-off; scholars later |
| Hosting | GitHub Pages at messiah-signs.solarityai.com (Cloudflare DNS) |
| OpenAI cost | Hard cap $50 (`pipeline/budget.json`): 2 stages × 7 traditions = 14 runs, ~$1.5–3.5 each |

## 2. Five-minute summary

### 2.1 How a sign gets onto the site

| Step | Who | Gate |
| --- | --- | --- |
| 1. Find candidate signs | OpenAI deep research, 4 stages per tradition | Valid JSON, every sign has a reference |
| 2. Fetch the source text | `pipeline/fetch_corpus.py` | Source license allows reuse |
| 3. Match each quote | `pipeline/check_quotes.py` | Exact or normalized match, else rejected |
| 4. Give a status | Claude, by the method in `docs/METHOD.md` | 1 of the 7 statuses, with evidence |
| 5. Sign off | Owner | Per tradition, before it goes live |
| 6. Publish | CI builds and deploys | Schema check and build pass |

### 2.2 Architecture

| Part | What it is |
| --- | --- |
| `schemas/` | JSON Schema for a tradition, a sign and a status |
| `data/traditions.yaml` | The 7 traditions, their texts and license notes |
| `data/signs/<TRAD>.json` | Checked records only; `raw/` keeps unverified AI output |
| `pipeline/` | Python: fetch corpora, run deep research, check quotes, validate |
| `site/` | Astro static site: 1 page per tradition, 1 per sign, a comparison table |
| `.github/workflows/` | Validate plus build on PRs; deploy Pages on `main` |

### 2.3 Why these choices

| Choice | Why | Runner-up |
| --- | --- | --- |
| GitHub Pages + subdomain | Free for a public repo, no server, DNS already on Cloudflare | Cloudflare Pages: same cost, 1 more account to wire |
| GitHub-hosted CI runners | Free on public repos; self-hosted runners on a public repo let fork PRs run code on my machines | Self-hosted Poseidon runners |
| Corpora committed, pinned to a commit with SHA-256 | Owner decision after legal advice; makes every check reproducible | Fetch at build |
| Own runner config and ledger | The Deep-Research runner appends engineering rules and shares the hourly top-up budget | Reuse it as is |

### 2.4 Risks

| Risk | Guard |
| --- | --- |
| A quote is invented or wrong | No record without a word-for-word match in the source |
| A source's license is questioned | Owner has legal advice (2026-12-12); each source's terms are noted in traditions.yaml |
| A record names a living person as a claimed messiah | Pipeline flags it; stop and ask the owner |
| The site reads as taking sides | METHOD.md wording rules plus a neutrality check per tradition |
| A religious site under the Solarity brand | Review point 3: subdomain or github.io address |

## 3. Agent spec (for a fresh agent)

### 3.1 Context

- Owner: Solarity AI (GitHub org `Solarity-AI`, GitHub Free plan, no branch protection).

- Local folder: `C:\Users\atatu\Desktop\Projects\Messiah Signs Tracker` on Zeus (Windows 11).

- OpenAI key file: `%USERPROFILE%\.config\deep-research\openai.key`. Never print, copy or commit it.

- Reference runner to adapt: `C:\Users\atatu\Desktop\Projects\Deep-Research\run-research.mjs` (Responses API, `web_search`, background mode, cost ledger).

- DNS for `solarityai.com` is on Cloudflare (nameservers autumn/brian.ns.cloudflare.com, checked 2026-12-12).

- Rules: never invent a reference, quote or statistic; never state or imply that a religion is true or false; stop and ask on a license that forbids reuse, a living person named as a claimed messiah, or a dispute about the method itself.

### 3.2 Phases

| Phase | Outcome | Done when | Size |
| --- | --- | --- | --- |
| 0. Setup | Repo, issue 1, v2 files merged, schemas, METHOD.md, traditions.yaml, fetch_corpus.py, license table | `python pipeline/validate.py` passes; `fetch_corpus.py --tradition ISL-SUN` downloads and hashes its texts; every source has a license row | M |
| 1. API runner | `pipeline/deep_research.mjs`: submit, collect, own `ledger.csv`, own budget cap | 1 pilot run (ISL-SUN stage 1) finishes and its cost is in the ledger | S |
| 2. ISL-SUN data | Stages 1–4 run, quotes checked, statuses given | Every record in `data/signs/ISL-SUN.json` has a matched quote; rejected ones listed in `raw/ISL-SUN-rejected.json` | M |
| 3. Site v1 | Astro site with ISL-SUN, method page, sources page | `npm run build` passes; the Pages URL returns 200 | M |
| 4. Domain | Subdomain points at Pages with HTTPS | `curl -I https://<subdomain>` returns 200 | S |
| 5. Other 6 traditions | Phase 2 repeated per tradition, 2 at a time | Each tradition passes the phase 2 check plus owner sign-off | L |
| 6. Comparison | Cross-tradition table and filters | The table shows all 7 traditions from data, no hand-typed rows | S |

Order: 0 → 1 → 2 → 3 → 4; phase 5 starts after the ISL-SUN pilot proves the method; 6 after 5.

Parallel: phase 3 (site) can run beside phase 2 using a fixture file; in phase 5, 2 traditions at a time (different `data/signs/` files).

### 3.3 Checks

- Quote check: normalize Unicode (NFC), whitespace and diacritics only; anything else that differs is a mismatch.

- Every record carries: source work, edition or translation, chapter and verse (or hadith number), the source URL, the corpus file hash, the status and its evidence.

- CI: `validate` (schema plus quote-hash check) and `build` on every PR; `deploy` on `main` only. GitHub-hosted runners only.

- Budget: the runner refuses a submit when the ledger total plus in-flight reserve would pass the cap in `pipeline/budget.json` (default `<cap: $250>`).

### 3.4 Decisions rebuilt on 2026-12-12 (the v2 zip was not found)

- 7 traditions, in build order: ISL-SUN, CHR, JUD, ISL-SHI, HIN, BUD, ZOR (`data/traditions.yaml`).

- 7 statuses: documented, partial, trend, disputed, not_observed, after_other_signs, not_testable (`docs/METHOD.md` section 2).

- 2 research stages per tradition instead of 4, to fit the $50 cap: stage 1 lists signs with locators only, and the script pulls the exact text from the pinned corpus, so the AI never types a quote; stage 2 finds evidence and proposes a status (`docs/prompts/`).

- The shared rules live once in `docs/prompts/_rules.md` and are appended to every stage, so they stay identical.
