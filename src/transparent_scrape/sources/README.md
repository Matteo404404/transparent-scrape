# Source modules

**Bundled EU pack** (`pack=eu` in `registry.py`). Custom sources for housing, markets, etc. usually live in **your repo**; see [../docs/GENERIC.md](../../../docs/GENERIC.md).

One Python file per public dataset. Each module should:

1. Download to `raw/` (or call a JSON API)
2. Parse to `parsed/`
3. Update `manifest.json`
4. Document its URL in `docs/SOURCES.md`

| Module | Institution |
|--------|-------------|
| `ep_api.py` | European Parliament Open Data |
| `lobby_register.py` | EU Transparency Register |
| `wmm.py` | Where's My MEP |
| `meps_declarations.py` | EP conflict-of-interest declarations |
| `ep_declarations.py` | EP financial interest PDFs |
| `ep_meetings.py` | EP MEP pages: declared meetings with interest representatives |
| `ec_meetings.py` | European Commission meeting logs |
| `appf.py` | Europarty funding (APPF) |
| `opensanctions.py` | OpenSanctions eu_meps |
| `integrity_watch.py` | Integrity Watch EU |
| `howtheyvote.py` | HowTheyVote.eu roll-call exports (ODbL) |
| `parltrack.py` | Parltrack bulk dumps (ODbL) |
| `epdb.py` | EPDB Council/EP vote API probe |

Add new files here and register in `__init__.py`. See [../docs/EXTENDING.md](../../../docs/EXTENDING.md).
