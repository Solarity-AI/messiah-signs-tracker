# Messiah Signs Tracker

## 1. One-minute summary

```text
Primary passages → dated or pinned texts → checked catalog → public tracker
```

The site publishes 426 records across 7 traditions. 0 traditions currently reach the target of 100 records. A sign can have multiple primary passages. Distinct events grouped at a shared location retain their own explanations and historical assessments.

| Tradition | Published records | To reach 100 |
| --- | ---: | ---: |
| Sunni Islam | 54 | 46 |
| Christianity | 61 | 39 |
| Judaism | 89 | 11 |
| Shia Islam (Twelver) | 82 | 18 |
| Hinduism | 56 | 44 |
| Buddhism | 52 | 48 |
| Zoroastrianism | 32 | 68 |

The project ledger records $47.14. The owner counted $50 toward the $100 cap when research resumed. With $9.60 in subsequent charges, $59.60 counts toward the cap. The ledger includes 45 completed themed passes.

| Tradition | Resumed research (USD) | All ledger entries (USD) |
| --- | ---: | ---: |
| Sunni Islam | 1.944268 | 7.634874 |
| Christianity | 1.470182 | 5.601978 |
| Judaism | 1.699222 | 6.708028 |
| Shia Islam (Twelver) | 2.277798 | 12.404354 |
| Hinduism | 0.635258 | 5.837376 |
| Buddhism | 0.845462 | 5.152108 |
| Zoroastrianism | 0.727102 | 3.799784 |
| Total | 9.599292 | 47.138502 |

## 2. Five-minute summary

```text
OpenAI proposes records ──→ research/
Pinned editions         ──→ corpus/       ──→ passage checks
Editorial corrections   ──→ data/overrides/ ─┐
Returned status audits  ──→ data/audit/     ─┴→ importer → data/signs/ → GitHub Pages
```

Each themed pass receives a catalog of known events and excerpts from named editions. A paid request reserves its cost before submission. Input is counted with the provider, output is bounded, and the runner records actual usage when it collects the response. The project uses 75-second submission spacing and a ceiling of 3 open runs.

The importer distinguishes a match to a specific passage from a hit elsewhere in a book. For newly proposed signs, passages without the required match stay in the research output. The earlier catalog includes 3 Buddhist quotations with known verse numbers and no reusable stored English edition. Their public label is unchecked.

The site offers [search and filters](https://messiah-signs.solarityai.com/signs.html), [cross-tradition comparisons](https://messiah-signs.solarityai.com/compare.html) and individual sign pages. Evidence ratings express the project's published method and never settle a religious claim. 366 complete records have a returned audit. Owner sign-off is recorded separately.

The [original approved plan](https://github.com/Solarity-AI/messiah-signs-tracker/blob/34dec25dc6b32f0b25fc118d1b9bf350894dacc7/PLAN.md) records the earlier scope and owner decisions.

## 3. Agent implementation and verification

1. Read [the method](docs/METHOD.md), [source registry](data/traditions.yaml) and [stage prompts](docs/prompts). Treat every AI research result as a proposal until its source, location and quotation have been checked.

2. Install dependencies with `python -m pip install -r requirements.txt`. The checked-in corpora support reproducible imports. When fetching an approved edition, use `python pipeline/fetch_corpus.py --tradition CODE`. Check its pin, attribution and reuse terms before publishing it.

3. Inspect `node pipeline/deep_research.mjs status` and [the budget configuration](pipeline/budget.json) before any newly authorized paid cycle. The Windows runner reads the key from the profile's configured research key file. Use one coordinator checkout for paid operations. Preserve unresolved reservations and reconcile their original response IDs.

4. Inspect `node pipeline/deep_research.mjs prompt CODE more-major` for an example. The stages cover preliminary signs, principal figures, cosmic and natural events, social changes, individual schools and commentaries. Repeated stages carry separate ledger entries. Collect accepted requests with `node pipeline/deep_research.mjs collect --wait`.

5. Rebuild a tradition with `python pipeline/import_research.py CODE`. Keep textual corrections and reviewed event merges in [overrides](data/overrides). Apply dated [status audit files](schemas/audit.schema.json) through the same importer. Publish audit dates only for returned reviews.

6. Run `python pipeline/validate.py --selftest --unique-locators`, `python -m unittest discover -s pipeline -p test_import_research.py` and `node --test pipeline/test_deep_research.mjs` for the corresponding data or pipeline changes. The [link checker](pipeline/check_links.py) records HTTP outcomes separately from passage verification.

7. Build with `python site/build.py`. The Python builder writes static pages to `site/dist/`. GitHub-hosted checks validate pull requests, and GitHub Pages deploys changes to the data, site or assets on main. Compare the homepage's 7 counts to the catalog and check the sitemap, social preview and individual sign links after a release.
