<p align="center"><a href="https://solarityai.com"><img src="docs/assets/solarity-ai-logo.png" alt="Solarity AI" height="44"></a></p>

# Messiah Signs Tracker

**Live demo:** https://messiah-signs.solarityai.com/

<!-- solarity-loc:start -->
![~4,000 lines of code](.github/badges/lines-of-code.svg)
<!-- solarity-loc:end -->

Compare the end-times signs described by 7 religious traditions. Each record identifies its primary passages, displays its quotation checks and explains the evidence status of the event. Beliefs and claimed identifications are attributed to their sources.

[Browse the tracker](https://messiah-signs.solarityai.com/) · [Search the signs](https://messiah-signs.solarityai.com/signs.html) · [Compare traditions](https://messiah-signs.solarityai.com/compare.html)

## Start with 1 command

```sh
./start.sh
```

On a fresh clone it checks every record and quotation, builds the site and serves it at http://127.0.0.1:8000/. It needs [uv](https://docs.astral.sh/uv/getting-started/installation/), which fetches Python and the 3 libraries. `./start.sh --check` does the same, loads the main pages once and stops.

[What is proven, and what is not](docs/what-is-proven.md): each claim with its check.

## Current catalog

The live catalog contains **700 records**. Across their cited passages, 926 quotations match the stored text, 0 differ and 3 are unchecked.

The quotation label measures the wording. The evidence status describes the event. For records that share a passage, the site preserves the individual assessments.

| Tradition | Published records | To reach 100 |
| --- | ---: | ---: |
| Sunni Islam | 100 | 0 |
| Christianity | 100 | 0 |
| Judaism | 100 | 0 |
| Shia Islam (Twelver) | 100 | 0 |
| Hinduism | 100 | 0 |
| Buddhism | 100 | 0 |
| Zoroastrianism | 100 | 0 |

The [third research round](research/round-3) added 150 records.

366 of 700 records have a returned status audit covering the complete record. [Tracking issue and remaining coverage](https://github.com/Solarity-AI/messiah-signs-tracker/issues/1)

## How the catalog is built

The [method](docs/METHOD.md) defines the 7 statuses and the quotation checks. The [source list](data/traditions.yaml) identifies editions and reuse terms. The [research outputs](research/) contain proposals, and the [published records](data/signs/) contain the imported results. The [project plan](PLAN.md) describes the research, publishing and review workflow.

## License

Free to download and use, personally or inside your organization, under the [Solarity AI Use License](LICENSE). Selling, redistributing or publishing modified versions needs written permission from Solarity AI LLC.

Quoted religious texts come from the pinned sources in [data/traditions.yaml](data/traditions.yaml) and keep their own terms.

---
Made by [Solarity AI](https://solarityai.com) · Always Better.
© 2026 Solarity AI LLC. Solarity AI™ and the Solarity AI logo are trademarks of Solarity AI LLC. Free to use under the [Solarity AI Use License](LICENSE); see [TRADEMARKS.md](TRADEMARKS.md).
