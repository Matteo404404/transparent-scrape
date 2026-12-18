# transparent-scrape

A Python toolkit and CLI (`tscrape`) to fetch, parse and store public datasets.

![Architecture: the tscrape CLI or euparl fetch runs source modules that use the core library to download EU data into data/raw and parse it into data/parsed, which eu-parl-observatory reads](docs/diagram.png)
*How it works, as of 17 Dec 2026. Source: [docs/diagram.html](docs/diagram.html).*

It downloads pages and APIs with retries and rate limits, keeps a predictable `raw/` + `parsed/` tree and writes JSON. It has no website, no database and no editorial layer.

It ships with an EU pack (Transparency Register, European Parliament MEP data, Commission meetings, europarty funding and more). That pack feeds [eu-parl-observatory](https://github.com/Matteo404404/eu-parl-observatory), whose site is at [matteo404404.github.io/eu-parl-observatory](https://matteo404404.github.io/eu-parl-observatory/). For other domains, import `transparent_scrape.core` and add your own modules; the EU code is optional. See [docs/GENERIC.md](docs/GENERIC.md).

## Install

```bash
git clone https://github.com/Matteo404404/transparent-scrape.git
cd transparent-scrape
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

```bash
pip install -e "../transparent-scrape"   # from another repo
```

Requires Python 3.11 or newer.

## Quick start (any site)

```bash
# one URL → file
tscrape get "https://example.com/listings" --out data/raw/housing/page.html

# JSON API
tscrape get "https://api.example.com/prices" --json --out data/raw/market/prices.json
```

```python
from pathlib import Path
from transparent_scrape import base_paths
from transparent_scrape.core.http import get_text
from transparent_scrape.core.html import parse_html, xpath_all, text_of
from transparent_scrape.core.storage import save_parsed

paths = base_paths(Path("data"))
html = get_text("https://example.com/listings")
doc = parse_html(html)
# ... xpath your DOM, save_parsed(paths["parsed"], "housing/listings.json", {...})
```

Example module: [examples/scrape_listings.py](examples/scrape_listings.py).

## Quick start (EU pack)

```bash
tscrape run --out data --sources ep,lobby,ec_meetings --no-pdf
tscrape sources list --pack eu
tscrape audit --out data
```

Point `--out` at another repo's `data/` folder:

```bash
export DATA_ROOT="/path/to/eu-parl-observatory/data"
tscrape postprocess --out "$DATA_ROOT" --conflict-pdfs
```

## Source modules (EU pack)

| Module | CLI | What it ingests |
|--------|-----|-----------------|
| `ep_api` | `tscrape ep fetch` | EP Open Data API v2 MEP roster + enrichment |
| `lobby_register` | `tscrape lobby fetch/parse` | EU Transparency Register XML |
| `wmm` | `tscrape wmm batch` | Where's My MEP profiles |
| `meps_declarations` | `tscrape declarations …` | Conflict-of-interest dossier API + PDFs |
| `ep_declarations` | `tscrape ep-declarations …` | Financial declaration PDFs |
| `ep_dpi` | `tscrape ep-declarations structure` | Private-interest and event declarations into fields (offline) |
| `ep_meetings` | `tscrape ep-meetings fetch` | MEP meetings with interest representatives (EP pages, resumable) |
| `ec_meetings` | `tscrape ec-meetings fetch` | Commission lobby meeting logs |
| `appf` | `tscrape appf fetch` | Europarty funding (APPF) |
| `opensanctions` | `tscrape opensanctions fetch` | OpenSanctions `eu_meps` bulk |
| `howtheyvote` | `tscrape howtheyvote fetch` | Current-term turnout and group loyalty (ODbL) |
| `parltrack` | `tscrape parltrack status`, `tscrape parltrack meps` | MEP index + dump freshness (ODbL) |
| `epdb` | `tscrape epdb status` | Council/EP vote API probe |
| `integrity_watch` | `tscrape integrity-watch status` | Integrity Watch datahub probe |

Full reference: [docs/MODULES.md](docs/MODULES.md).

## Core library

| Component | Use for |
|-----------|---------|
| `core.http` | Retrying downloads, JSON GET, custom User-Agent |
| `core.html` | Parse static HTML (lxml xpath) |
| `core.storage` | JSON IO, `parsed/manifest.json` |
| `core.rate_limit` | Polite scraping (`RateLimiter`) |
| `core.pdf` | PDF text via pdfplumber |
| `core.tags` | Keyword tagging on free text |
| `core.paths.base_paths` | `{root, raw, parsed}` only |

Add a source: [docs/EXTENDING.md](docs/EXTENDING.md) · [docs/GENERIC.md](docs/GENERIC.md).

## Output layout

```text
data/
  raw/              # bytes as fetched
  parsed/           # normalised JSON
    manifest.json
```

[docs/DATA_LAYOUT.md](docs/DATA_LAYOUT.md)

## What this package does not do

- Headless browser (JS-heavy SPAs need Playwright elsewhere)
- Criminal allegations or editorial scoring (EU observatory adds curation downstream)
- Guaranteed completeness or a production database

Known issues (checked 2026-11-28): the APPF files and the EP MEP pages answer HTTP 403 to scripted requests. `tscrape appf fetch` and `tscrape ep-meetings fetch` stop with that error; files saved by hand can be read with `tscrape appf import` and `tscrape ep-meetings import`. Since 2026-11-30 the Parltrack dumps listing page answers 502, so `tscrape parltrack status` fails; the dump files, and with them `tscrape parltrack meps`, still work. `tscrape sources check` (weekly in CI) reports sources that fail or move.

## Tests

```bash
pytest           # offline, uses tests/fixtures
pytest -m live   # hits real endpoints; can fail when a publisher moves a file
```

## Documentation

| Doc | Contents |
|-----|----------|
| [docs/GENERIC.md](docs/GENERIC.md) | Housing, markets, any domain |
| [docs/EXTENDING.md](docs/EXTENDING.md) | Add fetchers |
| [docs/MODULES.md](docs/MODULES.md) | EU module CLI |
| [docs/DATA_LAYOUT.md](docs/DATA_LAYOUT.md) | File naming |
| [docs/SOURCES.md](docs/SOURCES.md) | EU official URLs |

## License

MIT — see [LICENSE](LICENSE). Respect each publisher's terms and robots.txt.
