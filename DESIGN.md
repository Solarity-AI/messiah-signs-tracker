# Design: Messiah Signs Tracker

## Direction

Calm, scholarly and neutral: a night-sky canvas, never a white page. Solarity brand: navy leads, 1 warm gold (Sunlight `#FFD166`) for highlights, Newsreader for headings, Manrope for text. Never pink or magenta.

## Color worlds

Each tradition is its own color world: a gradient panel, a round emblem, big numbers on solid tiles. Colors live in `site/build.py` (`WORLDS`); none implies a ranking.

## Patterns

- Every tradition and sign is a collapsible card: closed, it shows the name, 2 numbers and a state chip; open, the quotes, evidence and sources.

- Status = icon + word chip, 1 color per status (`site/style.css`).

- Showpiece: the hero with its 4 big numbers.

- Generous spacing: 88 px between sections, 20 px between cards.
