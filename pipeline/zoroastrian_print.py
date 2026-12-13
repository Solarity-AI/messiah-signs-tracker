# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Build verse-indexed corpora from independently transcribed original print scans.

These passages reproduce public-domain printed text. Each row records the original section
and the printed page on which the entire selected passage appears. Italics,
line breaks and superscript footnote calls are not part of the quoted wording.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess

# E. W. West, Pahlavi Texts, Part I, Sacred Books of the East V, Clarendon Press,
# Oxford, 1880, Bundahis chapter XXX. Extracts independently transcribed from
# the digitized printed pages, without using a later electronic edition.
BUNDAHIS = [
    (1, 120, "On the nature of the resurrection and future existence it says in revelation"),
    (2, 121, "the strength of appetite (âz) will thus diminish, when men will remain three days and nights in superabundance (sîrîh) through one taste of consecrated food."),
    (3, 121, "and for ten years before Sôshyans comes they remain without food, and do not die."),
    (4, 121, "After Sôshyans comes they prepare the raising of the dead"),
    (5, 122, "each one of them, when created by me, was herein more difficult than causing the resurrection"),
    (6, 123, "one will demand the bone from the spirit of earth, the blood from the water, the hair from the plants, and the life from fire"),
    (7, 123, "whoever is righteous and whoever is wicked, every human creature, they rouse up from the spot where its life departs."),
    (8, 123, "Afterwards, when all material living beings assume again their bodies and forms, then they assign (barâ yehabûnd) them a single class."),
    (9, 123, "so that the soul and body will know that this is my father, and this is my mother, and this is my brother, and this is my wife"),
    (10, 123, "in that assembly every one sees his own good deeds and his own evil deeds"),
    (11, 124, "if he who is righteous did not inform him, then it is necessary for him to suffer shame accordingly in that assembly"),
    (12, 124, "Afterwards, they set the righteous man apart from the wicked"),
    (13, 124, "Three days and nights they inflict punishment bodily in hell"),
    (14, 124, "the tears of every one, thereupon, run down unto his legs."),
    (15, 125, "they suffer, every one for his own deeds, and weep, the righteous for the wicked, and the wicked about himself"),
    (16, 125, "undergo a punishment no other men undergo"),
    (17, 125, "fifteen men and fifteen damsels, will come to the assistance of Sôshyans."),
    (18, 125, "the distress of the earth becomes such-like as that of a sheep when a wolf falls upon it."),
    (19, 125, "melt the metal of Shatvaîrô, in the hills and mountains, and it remains on this earth like a river."),
    (20, 126, "Then all men will pass into that melted metal and will become pure"),
    (21, 126, "Afterwards, with the greatest affection, all men come together, father and son and brother and friend ask one another thus"),
    (22, 126, "The first soul the body sees, it enquires of it with those words"),
    (23, 126, "All men become of one voice and administer loud praise to Aûharmazd and the archangels."),
    (24, 126, "among those by whom the dead are prepared, it is not necessary that any effort be made."),
    (25, 126, "and all men become immortal for ever and everlasting."),
    (26, 126, "whoever has been the size of a man, they restore him then with an age of forty years"),
    (27, 127, "give every man the reward and recompense suitable to his deeds"),
    (28, 127, "the heavenly angels provide him the use of his clothing."),
    (29, 128, "Afterwards, Aûharmazd seizes on the evil spirit"),
    (30, 129, "by the passage through which he rushed into the sky he runs back to gloom and darkness."),
    (31, 129, "the stench and pollution which were in hell are burned in that metal, and it (hell) becomes quite pure."),
    (32, 129, "the renovation arises in the universe by his will, and the world is immortal for ever and everlasting."),
    (33, 129, "this earth becomes an iceless, slopeless plain"),
]


# James Darmesteter, The Zend-Avesta, Part II: The Sîrôzahs, Yasts, and Nyâyis,
# Sacred Books of the East XXIII, Oxford: Clarendon Press, 1883, pp. 307–308.
# Only the explicitly prospective passages of the concluding Zamyâd Yast occur here.
ZAMYAD = [
    (89, 307, "when the dead will rise, when life and immortality will come, and the world will be restored at its wish"),
    (90, 307, "When the creation will grow deathless,—the prosperous creation of the Good Spirit,—and the Drug shall perish"),
    (92, 307, "When Astvat-ereta shall rise up from Lake Kãsava, a friend of Ahura Mazda"),
    (94, 308, "he shall look upon the whole living world with the eye of plenty, and his look shall deliver to immortality the whole of the living creatures."),
    (95, 308, "the friends of Astvat-ereta, who are fiend-smiting, well-thinking, well-speaking, well-doing, following the good law, and whose tongues have never uttered a word of falsehood."),
    (96, 308, "The evil-doing Angra Mainyu bows and flees, becoming powerless."),
]

# The source digest pins the precise volume from which the corresponding rows were read.
# The offset maps printed page numbers to the physical leaf in the Commons viewer.
EDITIONS = {
    "bundahis-west-1880": (
        "6b286603dc2c95dd4b53940d04adee91b8a85537f5484deb63b5fcf7135e4fff",
        "Bundahis XXX.", 5, 80, BUNDAHIS,
    ),
    "zamyad-yasht-darmesteter-1883": (
        "1eeab73ceb52468930f2f24b2145e60645f6ce5ad017ad88ffe3de59a5e6df61",
        "Yasht 19.", 23, 18, ZAMYAD,
    ),
}


def build(source: dict, body: bytes) -> dict:
    digest, prefix, volume, offset, sections = EDITIONS[source["id"]]
    if source["commit"] != "sha256-" + digest or hashlib.sha256(body).hexdigest() != digest:
        raise ValueError(f"{source['id']}: original scan checksum differs from the transcribed edition")
    description = f"https://commons.wikimedia.org/wiki/File:Sacred_Books_of_the_East_-_Volume_{volume}.djvu"
    return {
        "source_id": source["id"], "work": source["work"], "repo": source["repo"],
        "commit": source["commit"], "path": source["path"], "raw_sha256": digest,
        "license": source["license"],
        "entry_urls": {f"{prefix}{number}": f"{description}?page={page + offset}" for number, page, _ in sections},
        "entries": {f"{prefix}{number}": [text] for number, _, text in sections},
    }


def fetch(source: dict, target: Path, scan_path: Path | None = None) -> int:
    # curl uses the native certificate store on Windows. A fresh scan must match the edition's digest.
    body = scan_path.read_bytes() if scan_path else subprocess.run(
        ["curl", "--proto", "=https", "--proto-redir", "=https", "--fail", "--location", "--silent",
         "--show-error", "--max-time", "120", source["path"]],
        check=True, stdout=subprocess.PIPE,
    ).stdout
    corpus = build(source, body)
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(corpus, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(corpus["entries"])
