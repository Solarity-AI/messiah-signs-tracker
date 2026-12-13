<p align="center"><a href="https://solarityai.com"><img src="docs/assets/solarity-ai-logo.png" alt="Solarity AI" height="44"></a></p>

# Messiah Signs Tracker

<!-- solarity-loc:start -->
![~3,400 lines of code](.github/badges/lines-of-code.svg)
<!-- solarity-loc:end -->

Compare the end-times signs described by 7 religious traditions. Each record identifies its primary passages, displays its quotation checks and explains the evidence status of the event. Beliefs and claimed identifications are attributed to their sources.

[Browse the tracker](https://messiah-signs.solarityai.com/) · [Search the signs](https://messiah-signs.solarityai.com/signs.html) · [Compare traditions](https://messiah-signs.solarityai.com/compare.html)

## Current catalog

The live catalog contains **459 records**. Across their cited passages, 666 quotations match the stored text, 0 differ and 3 are unchecked. The quotation label measures the wording. The evidence status describes the event. For records that share a passage, the site preserves the individual assessments.

| Tradition | Published records | To reach 100 |
| --- | ---: | ---: |
| Sunni Islam | 66 | 34 |
| Christianity | 63 | 37 |
| Judaism | 89 | 11 |
| Shia Islam (Twelver) | 100 | 0 |
| Hinduism | 56 | 44 |
| Buddhism | 52 | 48 |
| Zoroastrianism | 33 | 67 |

The project ledger records $52.49 in known charges. The $100 cap includes the owner’s $50 opening balance and $14.95 in known resumed charges. A further $5.00 remains reserved for 1 failed request without reported usage. The total counted toward the cap is $69.95. 366 of 459 records have a returned status audit covering the complete record. [Research ledger](research/ledger.csv) · [Tracking issue and remaining coverage](https://github.com/Solarity-AI/messiah-signs-tracker/issues/1)

## How the catalog is built

The [method](docs/METHOD.md) defines the 7 statuses and the quotation checks. The [source list](data/traditions.yaml) identifies editions and reuse terms. The [research outputs](research/) contain proposals, and the [published records](data/signs/) contain the imported results. The [project plan](PLAN.md) describes the research, publishing and review workflow.

Run these checks from the repository root with Python, Node.js and the provided dependencies.

```sh
python -m pip install -r requirements.txt
python pipeline/validate.py --selftest --unique-locators
python site/build.py
```

## License

Free to download and use, personally or inside your organization, under the [Solarity AI Use License](LICENSE). Selling, redistributing or publishing modified versions needs written permission from Solarity AI LLC.

Quoted religious texts come from the pinned sources in [data/traditions.yaml](data/traditions.yaml) and keep their own terms.

---
Made by [Solarity AI](https://solarityai.com) · Always Better.
© 2026 Solarity AI LLC. Solarity AI™ and the Solarity AI logo are trademarks of Solarity AI LLC. Free to use under the [Solarity AI Use License](LICENSE); see [TRADEMARKS.md](TRADEMARKS.md).
