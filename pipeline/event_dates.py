# SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
# SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
"""Event dates of evidence items: the rules that check them and the text the site shows.

An evidence item's "event_date" says when the event it documents happened, only as its note or its cited page
states it (docs/METHOD.md section 3.6). Shape: schemas/sign.schema.json, $defs.event_date.
"""
from __future__ import annotations

import re
import unicodedata

PRECISIONS = ("day", "month", "year", "decade", "century", "era")
_DATE = re.compile(r"^(-?)(\d{1,4})(?:-(\d{2})(?:-(\d{2}))?)?$")
_PARTS = {"year": 1, "decade": 1, "century": 1, "era": 1, "month": 2, "day": 3}
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December")
_BCE = re.compile(r"\bB\.?\s?C\.?(?:\s?E\.?)?(?![a-z])", re.IGNORECASE)
NOT_STATED = "date not stated"
NOT_CHECKED = "date not checked yet"


def _squash(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("–", "-").replace("—", "-")
    return " ".join(text.replace("­", "").split()).casefold()


def _parse(value: str) -> tuple[int, int | None, int | None] | None:
    m = _DATE.match(value or "")
    if not m or int(m[2]) == 0:
        return None
    year = -int(m[2]) if m[1] else int(m[2])
    month, day = (int(m[3]) if m[3] else None), (int(m[4]) if m[4] else None)
    if month is not None and not 1 <= month <= 12 or day is not None and not 1 <= day <= 31:
        return None
    return year, month, day


def quotes_of(ed: dict) -> list[str]:
    """stated_as is 1 exact quote, or up to 3 when the start and the end are stated apart in the same source."""
    value = ed.get("stated_as", "")
    return [value] if isinstance(value, str) else list(value)


def check_event_date(ed: dict, note_texts: tuple[str, ...], url: str) -> list[str]:
    """Rules a JSON schema cannot express. note_texts: the sign's status_reason and the item's claim."""
    if ed.get("not_stated"):
        return []
    errors = []
    source = ed.get("from")
    if source not in ("note", url):
        errors.append(f'"from" must be "note" or this item\'s own URL, not {source!r}')
    pieces = quotes_of(ed)
    stated = " … ".join(pieces)
    if source == "note" and not all(any(_squash(q) in _squash(t) for t in note_texts if t) for q in pieces):
        errors.append("stated_as is not in the note or the claim word for word")
    precision = ed.get("precision")
    if precision == "era" and not ed.get("label"):
        errors.append("an era needs its label")
    if not ed.get("start") and not ed.get("points") and not ed.get("other_calendars") and precision != "era":
        errors.append("a stated date needs a CE start, points or another calendar")
    if ed.get("points") and ("start" in ed or "end" in ed):
        errors.append("points (separate events) replace start and end")
    parsed = {}
    fields = [("start", ed.get("start"), precision), ("end", ed.get("end"), ed.get("end_precision", precision))]
    fields += [(f"points[{i}]", v, precision) for i, v in enumerate(ed.get("points", []))]
    for key, raw, prec in fields:
        if raw is None:
            continue
        value = _parse(raw)
        if value is None:
            errors.append(f"{key} {raw!r} is not a valid YYYY, YYYY-MM or YYYY-MM-DD date")
            continue
        if prec in _PARTS and len(str(raw).lstrip("-").split("-")) != _PARTS[prec]:
            errors.append(f"{key} {raw!r} does not fit precision {prec}")
        if prec in ("day", "month", "year", "decade") and str(abs(value[0])) not in re.findall(r"\d+", stated):
            errors.append(f"{key} year {abs(value[0])} is not written in stated_as (no derived dates)")
        if value[0] < 0 and not _BCE.search(stated):
            errors.append(f"{key} is BCE but stated_as never says BC or BCE (no inferred eras)")
        parsed[key] = value
    if "end" in ed and "start" not in ed:
        errors.append("end needs a start")
    if "start" in parsed and "end" in parsed and (parsed["end"][0], parsed["end"][1] or 0, parsed["end"][2] or 0) < \
            (parsed["start"][0], parsed["start"][1] or 0, parsed["start"][2] or 0):
        errors.append("end is before start")
    return errors


def _era(year: int) -> str:
    return "BCE" if year < 0 else "CE"


def _one(value: str, precision: str) -> tuple[str, str]:
    year, month, day = _parse(value)
    y = abs(year)
    if precision == "decade":
        text = f"{y - y % 10}s"
    elif precision == "century":
        n = (y + 99) // 100 if year < 0 else y // 100 + 1
        suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
        text = f"{n}{suffix} century"
    elif precision == "day" and day:
        text = f"{day} {_MONTHS[month - 1]} {y}"
    elif precision in ("day", "month") and month:
        text = f"{_MONTHS[month - 1]} {y}"
    else:
        text = str(y)
    return text, _era(year)


def format_event_date(ed: dict | None) -> str:
    """'747–749 CE', 'c. 1900 CE', '1918, 1957, 1968 CE', '15 June 747 – 749 CE · 129–132 AH', 'date not stated'."""
    if not ed:
        return NOT_CHECKED
    if ed.get("not_stated"):
        return NOT_STATED if ed.get("checked") else NOT_CHECKED
    prec = ed.get("precision", "year")
    parts = []
    if ed.get("points"):
        shown = [_one(v, prec) for v in ed["points"]]
        if len({era for _, era in shown}) == 1:
            parts.append(", ".join(t for t, _ in shown) + f" {shown[0][1]}")
        else:
            parts.append(", ".join(f"{t} {era}" for t, era in shown))
    elif ed.get("start"):
        a, ea = _one(ed["start"], prec)
        if ed.get("end"):
            b, eb = _one(ed["end"], ed.get("end_precision", prec))
            if a == b and ea == eb:
                ce = f"{a} {ea}"
            else:
                dash = " – " if " " in a or " " in b else "–"
                ce = f"{a}{dash}{b} {eb}" if ea == eb else f"{a} {ea} – {b} {eb}"
        else:
            ce = f"{a} {ea}"
        parts.append(ce)
    elif ed.get("label"):
        parts.append(ed["label"])
    parts += [f'{c["text"]} {c["calendar"]}' for c in ed.get("other_calendars", [])]
    text = " · ".join(parts)
    if ed.get("time"):
        text += f', {ed["time"]}'
    # A named period already carries its own vagueness ("approximately", "the Northern Wei period").
    return ("c. " if ed.get("circa") and (ed.get("start") or ed.get("points")) else "") + text
