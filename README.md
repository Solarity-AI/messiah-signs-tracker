<p align="center"><a href="https://solarityai.com"><img src="docs/assets/solarity-ai-logo.png" alt="Solarity AI" height="44"></a></p>

# Messiah Signs Tracker

<!-- solarity-loc:start -->
![~2,800 lines of code](.github/badges/lines-of-code.svg)
<!-- solarity-loc:end -->

A neutral, source-checked comparison of the end-times signs of 7 religious traditions: Sunni Islam, Christianity, Judaism, Shia Islam, Hinduism, Buddhism and Zoroastrianism.

Every sign quotes its primary text word for word, and every quote is checked by a script against a pinned copy of that text. Each sign gets 1 of 7 evidence-based statuses. The site never states or implies that any religion is true or false.

Status: phase 0 (data rules and pipeline). The site goes live at https://messiah-signs.solarityai.com in phase 3.

## How it works

| Folder | What it holds |
| --- | --- |
| [docs/METHOD.md](docs/METHOD.md) | The rules: stance, the 7 statuses, sources, wording |
| [data/traditions.yaml](data/traditions.yaml) | The 7 traditions and their pinned source texts |
| `data/signs/` | Checked sign records, 1 file per tradition |
| `corpus/` | The pinned source texts, by locator |
| `research/` | Unverified AI research output and its cost ledger |
| [pipeline/](pipeline) | Fetch texts, run research, check every quote |

## Run the checks

```bash
pip install -r requirements.txt
python pipeline/fetch_corpus.py --tradition ISL-SUN
python pipeline/validate.py --selftest
```

## License

Free to download and use, personally or inside your organization, under the [Solarity AI Use License](LICENSE). Selling, redistributing or publishing modified versions needs written permission from Solarity AI LLC.

Quoted religious texts come from the pinned sources in [data/traditions.yaml](data/traditions.yaml) and keep their own terms.

---
Made by [Solarity AI](https://solarityai.com) · Always Better.
© 2026 Solarity AI LLC. Solarity AI™ and the Solarity AI logo are trademarks of Solarity AI LLC. Free to use under the [Solarity AI Use License](LICENSE); see [TRADEMARKS.md](TRADEMARKS.md).
