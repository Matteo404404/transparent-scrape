# Source modules reference

CLI entry point: `tscrape`. Default data root: `data/` (override with `--out`).

---

## `ep_api` — European Parliament Open Data

| | |
|--|--|
| **CLI** | `tscrape ep fetch`, `tscrape ep enrich` |
| **API** | `https://data.europarl.europa.eu/api/v2` |
| **Raw** | (API only; optional profile HTML in other modules) |
| **Parsed** | `parsed/meps/term_{n}.json`, `parsed/meps/{id}.json` |

Fetches term roster, then optional per-MEP enrichment (group, country, committees, mandate).

---

## `lobby_register` — EU Transparency Register

| | |
|--|--|
| **CLI** | `tscrape lobby fetch`, `tscrape lobby parse` |
| **URLs** | Daily XML exports (organisations + accredited persons) |
| **Raw** | `raw/lobby_organisations.xml`, `raw/lobby_accredited.xml` |
| **Parsed** | `parsed/lobby/organizations.json`, `parsed/lobby/accredited.json` |

Applies `core.tags` keyword classification on declared goals/interests. Each organisation also gets a `finance` block from the latest closed financial year (lobbying costs, total budget, revenue, EU grants, funding sources, contributions, clients, intermediaries; amounts as `{"min", "max"}` in EUR, equal when exact) and `staff_persons`, `staff_fte`, `member_of`, `has_members`, `intergroups`, `registration_date`, `last_update`. All self-declared.

---

## `wmm` — Where's My MEP

| | |
|--|--|
| **CLI** | `tscrape wmm fetch <id>`, `tscrape wmm batch`, `tscrape wmm show <id>` |
| **Site** | https://www.whatsmymep.com |
| **Parsed** | `parsed/wmm/{mep_id}.json` |

Outside activities, meetings, income bands. Rate-limited (~1 req/s).

---

## `meps_declarations` — Conflict-of-interest dossiers

| | |
|--|--|
| **CLI** | `tscrape declarations fetch`, `tscrape declarations refresh-pdfs` |
| **API** | `/meps-declarations?person-id=…` |
| **Raw** | `raw/declarations/DCI-*.pdf` |
| **Parsed** | `parsed/declarations/conflicts/{mep_id}.json` |

`refresh-pdfs` downloads PDFs for rows missing text only (no API re-fetch).

---

## `ep_declarations` — Financial interest PDFs

| | |
|--|--|
| **CLI** | `tscrape ep-declarations fetch` |
| **Raw** | `raw/declarations/financial/{mep_id}/*.pdf` |
| **Parsed** | `parsed/declarations/financial/{mep_id}.json` |

Largest disk footprint (~1.4 GB for full term). Use `--no-pdf` to skip in `tscrape run`.

---

## `ep_meetings` — MEP meetings with interest representatives

| | |
|--|--|
| **CLI** | `tscrape ep-meetings fetch [--limit N] [--ids a,b] [--force]` |
| **URL** | `https://www.europarl.europa.eu/meps/standalone-views/en/loadmore-meetings?meetingType=PAST&memberId={id}&termId=10&page={n}&pageSize=10` |
| **Raw** | `raw/ep_meetings/{mep_id}/p{n}.html` |
| **Parsed** | `parsed/ep_meetings/{mep_id}.json` |

Date, title, location, capacity, procedure references, committees and attendees, with the register id when the EP page links one. ~1 request/s, resumable (collected MEPs and saved pages are skipped), stops after 3 errors in a row. On 2026-11-28 the EP CDN answered HTTP 403 to this client, so nothing is collected yet.

---

## `ec_meetings` — Commission transparency meetings

| | |
|--|--|
| **CLI** | `tscrape ec-meetings fetch --dataset 2429` |
| **Raw** | `raw/ec_meetings_{dataset}.xml` |
| **Parsed** | `parsed/ec_meetings/{dataset}.json` |

Dataset `2429` is the standard lobby meeting log. Additional dataset IDs can be added.

---

## `appf` — Europarty funding

| | |
|--|--|
| **CLI** | `tscrape appf fetch --year 2024`, `--years 2020,2021,…` |
| **Raw** | `raw/appf_parties_{year}.xlsx` (+ JSON sidecar) |
| **Parsed** | `parsed/appf/parties_{year}.json` |

Party-level contributions and donations, not per-MEP.

---

## `opensanctions` — PEP bulk enrichment

| | |
|--|--|
| **CLI** | `tscrape opensanctions fetch` |
| **URL** | OpenSanctions `eu_meps` dataset export |
| **Parsed** | `parsed/opensanctions/eu_meps.json` |

Index by MEP id for citizenship/topic enrichment. Not an accusation source.

---

## `integrity_watch` — Integrity Watch EU probe

| | |
|--|--|
| **CLI** | `tscrape integrity-watch status` |
| **Parsed** | `parsed/integrity_watch/status.json` |

Checks datahub availability; full ingest when API is stable.

---

## `howtheyvote` — HowTheyVote.eu roll-call exports

| | |
|--|--|
| **CLI** | `tscrape howtheyvote fetch` |
| **License** | ODbL 1.0 |
| **Raw** | `raw/howtheyvote/*.csv.gz` |
| **Parsed** | `parsed/howtheyvote/voting_summary.json` |

Current-term (since 2024-07-16) turnout and group loyalty per MEP. Turnout = votes cast / roll-call votes listed; group loyalty = votes with the group majority / votes where the group had one (ties give no majority). Non-attached (NI) members get no loyalty. `lowest_loyalty` lists MEPs with at least 500 votes cast. With CSVs already in `raw/howtheyvote/`, `fetch` recomputes without downloading.

---

## `parltrack` — Parltrack dumps

| | |
|--|--|
| **CLI** | `tscrape parltrack status`, `tscrape parltrack meps` |
| **License** | ODbL 1.0 |
| **Raw** | `raw/parltrack/ep_meps.json.zst` |
| **Parsed** | `parsed/parltrack/meps_index.json`, `parsed/parltrack/dumps_status.json` |

Requires `zstd` on PATH for MEP index decompress.

Since 2026-11-30 the dumps listing page answers 502: `status` fails, `meps` still downloads the dump file.

---

## `epdb` — EPDB vote API probe

| | |
|--|--|
| **CLI** | `tscrape epdb status` |
| **Parsed** | `parsed/epdb/status.json` |

Probes `api.epdb.eu` reachability. Full vote ingest deferred until stable documented endpoints.

---

## Health check

```bash
tscrape audit --out data
tscrape sources list -v
```

`audit` reports conflict PDF coverage, missing APPF years, and which parsed JSON files exist.

---

## Orchestration

### `tscrape run`

```bash
tscrape run --out data \
  --sources ep,lobby,appf,ec_meetings \
  --term 10 \
  --no-pdf
```

### `tscrape postprocess`

Incremental backfill after a heavy run:

```bash
tscrape postprocess --out data \
  --appf-years 2020,2021,2022,2023,2024 \
  --conflict-pdfs \
  --conflict-pdf-limit 500
```

Flags: `--enrich-mandates`, `--force`, `--no-pdf`.

---

## Python API

```python
from pathlib import Path
from transparent_scrape.core.pipeline import RunOptions, run_sources

run_sources(
    Path("data"),
    ["ep", "lobby", "appf"],
    options=RunOptions(term=10, extract_pdf=False),
)
```

Individual modules are importable, e.g. `from transparent_scrape.sources import lobby_register`.


---

## Offline parsing and maintenance commands

| Command | What it does |
|--|--|
| `tscrape ep-declarations structure --out data` | Reads the DPI and DAT PDF text already downloaded and writes `parsed/declarations/structured/{mep_id}.json`: sections (A)-(G) of the latest readable declaration of private interests (items with amount, currency, period and the exact source line) and every event-attendance declaration (dates, register ids). Sections and items are found by letter and number, so one rule set covers all languages. |
| `tscrape ep-meetings import FOLDER --out data` | Parses meeting pages saved by hand; MEP id from the page or the file name. |
| `tscrape appf import FILE --year YYYY --out data` | Parses an APPF spreadsheet downloaded by hand. |
| `tscrape paths fix --out data` | Rewrites absolute `*_path` values in parsed JSON to paths relative to the data folder. New files are written that way already. |
| `tscrape sources check` | Reads only the response headers of each source and reports failures and moves; run weekly by `.github/workflows/source-check.yml`. Sources known to refuse scripted requests accept 403 as expected. |

## HTTP rules (`core.http`)

- Retries only on 429 and 5xx, waiting the server's Retry-After (at most 120 s) or 1, 2, 4 s; any other 4xx fails at once.
- `download()` keeps the ETag and Last-Modified of each file in `<file>.http.json` and sends them back, so an unchanged file is not downloaded again.
- Files are written to `<file>.part` and renamed when complete.

## Topic tags (`core.tags`)

`tag_evidence(fields)` returns, per tag, the field, the matched words and an excerpt. Rules run on name, acronym, goals and followed EU files only, use phrases rather than short words, exclude known false friends, and contain no terms about religion or origin. `lobby_register` stores the result as `tag_evidence` on each organisation.
