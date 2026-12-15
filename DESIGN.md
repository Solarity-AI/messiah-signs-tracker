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

- Data pages: a page whose list or table can grow past about 20 items ships with every data operation that fits its data: search, filters, sorting, grouping, paging or "show more", a count ("12 of 340"), bulk actions and filter state kept in the address; check this whenever such a page is built or changed.

## Pages

| Page | What it holds |
| --- | --- |
| `index.html` | Hero, the 7 tradition worlds, the status legend |
| `signs.html` | All signs: search, 4 filters, sorting, a count ("12 of 149"), filter state in the address |
| `sign/<id>.html` | 1 page per sign, in its tradition's color world, with previous and next links |
| `compare.html` | Shared themes across the 7 traditions, with counts and links |
| `method.html` | The rules, from docs/METHOD.md |

## All signs page

- Every sign is in the HTML, so the page reads without JavaScript; `site/app.js` only hides, shows and reorders rows.

- The address holds the filters (`?q=&tradition=&status=&category=&check=&sort=`); an unknown value is ignored.

- Each row: a left bar in its tradition's accent, the title, then status and quote-check chips and 2 numbers (quotes, sources).

- Search ignores case and accents ("sankha" finds "Saṅkha").

- Long source names and links wrap inside their card; only the top menu keeps its links on 1 line.

## Compare page

- 1 collapsible card per theme. Closed, it shows the theme, its sign count, "in N of 7 traditions" and 7 tiles, 1 per tradition in its color world; a 0 tile is dashed, never hidden.

- Open, it shows 1 column per tradition with each sign linked to its page and its status chip.

- Themes come from fixed word rules in `site/build.py` (`THEMES`), shown under each theme; no hand-picked sign IDs.

- The page says a shared theme is a likeness in wording only, never agreement or fulfilment.
