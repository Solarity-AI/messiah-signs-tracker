# Messiah Signs Tracker

## 1. One-minute summary

```text
Primary passages → dated or pinned texts → checked catalog → public tracker
```

The site publishes 550 records across 7 traditions. 4 traditions currently reach the target of 100 records. A sign can have multiple primary passages. Distinct events grouped at a shared location retain their own explanations and historical assessments.

| Tradition | Published records | To reach 100 |
| --- | ---: | ---: |
| Sunni Islam | 100 | 0 |
| Christianity | 100 | 0 |
| Judaism | 100 | 0 |
| Shia Islam (Twelver) | 100 | 0 |
| Hinduism | 64 | 36 |
| Buddhism | 53 | 47 |
| Zoroastrianism | 33 | 67 |

Paid research has stopped at the current $50 cap. The ledger records $70.944611 in earlier charges across the project, including 102 completed themed passes. The historical opening balance adjustment of $12.460790 and a $5 reservation for a failed request with unknown usage bring the total counted toward the cap to $88.405401.

At the handoff estimate of 20 additional records per run and $2.50 per run, Hinduism would need 2 runs ($5.00), Buddhism 3 ($7.50) and Zoroastrianism 4 ($10.00). Those 9 runs ($22.50) assume new eligible primary passages become available. The other 4 traditions meet the target.

| Tradition | Known resumed charges (USD) | All known charges (USD) |
| --- | ---: | ---: |
| Sunni Islam | 11.384579 | 17.075185 |
| Christianity | 5.839740 | 9.971536 |
| Judaism | 2.460266 | 7.469072 |
| Shia Islam (Twelver) | 4.575496 | 14.702052 |
| Hinduism | 3.600284 | 8.802402 |
| Buddhism | 4.058598 | 8.365244 |
| Zoroastrianism | 1.486438 | 4.559120 |
| Total | 33.405401 | 70.944611 |

| Tradition | Unpriced failed requests | Reservation held (USD) |
| --- | ---: | ---: |
| Judaism | 1 | 5.00 |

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

Four traditions reached 100 records. For Buddhism, Hinduism and Zoroastrianism, all 6 research themes exhausted the eligible excerpts in the registered editions. The [source coverage report](reports/research-coverage.json) lists the editions and counts for each theme.
