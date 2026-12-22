# What is proven

Each claim about this tracker, with its proof. `./start.sh --check` runs the checks on a fresh clone, and [GitHub Actions](https://github.com/Solarity-AI/messiah-signs-tracker/actions/workflows/validate.yml) runs them on every change to the data or the site.

The checks prove that a quotation matches its stored source text. They say nothing about whether a belief is true.

| Claim | Proof | State |
| --- | --- | --- |
| The catalog holds 700 records, 100 for each of 7 traditions | `./start.sh --check` counts them; the README table gives the split | proven |
| 926 quotations match the stored text word for word, and 3 are unchecked | `pipeline/validate.py` compares every quotation marked "matched" with its pinned text in `corpus/` and fails on a difference; `./start.sh --check` prints both counts | proven |
| 366 of 700 records have a status audit | `./start.sh --check` counts the records with an audit date | proven |
| Every record follows the same data rules and has its own ID | `schemas/` and `pipeline/validate.py --selftest --unique-locators` | proven |
| Every source text is fixed to 1 version | `pipeline/validate.py` rejects a quotation whose source is not pinned; the versions are in `data/traditions.yaml` | proven |
| The published site is built from these records | the [pages workflow](https://github.com/Solarity-AI/messiah-signs-tracker/actions/workflows/pages.yml) runs the same check and build before each publish | proven |

## Not proven yet

| Claim | What is missing | State |
| --- | --- | --- |
| The evidence status of each event is right | It is a judgment from the listed sources; 334 of 700 records have no status audit yet, and no scholar has signed off the audited ones | not proven |
| The 3 unchecked quotations match their sources | Their source text is not stored; the site labels them as unchecked | not proven |
| The comparison is neutral | No outside reader from each tradition has reviewed it, so the site names it as an aim only | not proven |
| The 100 records of a tradition are its most important signs | No measure ranks the signs of a tradition | not proven |
