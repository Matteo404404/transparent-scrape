import json
from pathlib import Path

from transparent_scrape.core.paths import data_relative, fix_stored_paths


def test_data_relative():
    assert data_relative("/home/x/VS files/proj/data/raw/declarations/A.pdf") == "raw/declarations/A.pdf"
    assert data_relative("raw/a.pdf") == "raw/a.pdf"


def test_fix_stored_paths(tmp_path: Path):
    f = tmp_path / "declarations" / "1.json"
    f.parent.mkdir()
    f.write_text(json.dumps({"declarations": [{"pdf_path": "/old/place/data/raw/declarations/A.pdf", "x": 1}], "xlsx_path": "raw/b.xlsx"}))
    assert fix_stored_paths(tmp_path) == 1
    data = json.loads(f.read_text())
    assert data["declarations"][0]["pdf_path"] == "raw/declarations/A.pdf" and data["xlsx_path"] == "raw/b.xlsx"
