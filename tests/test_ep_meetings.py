from pathlib import Path

from transparent_scrape.sources import ep_meetings

FIXTURE = Path(__file__).parent / "fixtures" / "ep_meetings_page.html"


def test_parse_meetings_page() -> None:
    rows = ep_meetings.parse_meetings_html(FIXTURE.read_text(encoding="utf-8"))
    assert len(rows) == 2
    first, second = rows
    assert first["date"] == "2026-11-17"
    assert first["capacity"] == "Shadow rapporteur"
    assert first["procedures"] == ["2026/0068(COD)"]
    assert first["committees"] == ["ITRE"]
    assert first["attendees"] == [{"name": "Example Steel Federation", "register_id": None}]
    assert second["location"] == "Online"
    assert second["procedures"] == []
    assert second["attendees"] == [{"name": "Example Chemicals Company", "register_id": "433904133145-65"}]


def test_empty_page_has_no_meetings() -> None:
    assert ep_meetings.parse_meetings_html("<html><body></body></html>") == []


def test_batch_resumes_from_saved_pages(tmp_path: Path, monkeypatch) -> None:
    # one MEP whose single page is already on disk: no network call is made
    page = tmp_path / "raw" / "ep_meetings" / "1" / "p0.html"
    page.parent.mkdir(parents=True)
    page.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(ep_meetings, "_get", lambda url: (_ for _ in ()).throw(AssertionError(url)))
    result = ep_meetings.fetch_batch(tmp_path / "parsed", tmp_path / "raw", mep_ids=["1"])
    assert result["fetched_now"] == 1 and result["meps_collected"] == 1
    again = ep_meetings.fetch_batch(tmp_path / "parsed", tmp_path / "raw", mep_ids=["1"])
    assert again["skipped"] == 1 and again["fetched_now"] == 0


def test_import_saved_pages(tmp_path: Path) -> None:
    saved = tmp_path / "saved"
    saved.mkdir()
    page = FIXTURE.read_text(encoding="utf-8")
    (saved / "101039_page1.html").write_text(page, encoding="utf-8")
    (saved / "copy.html").write_text(page.replace("<body>", '<body data-x="memberId=101039">'), encoding="utf-8")
    (saved / "unknown.html").write_text(page, encoding="utf-8")
    meta = ep_meetings.import_saved(saved, tmp_path / "parsed")
    assert meta == {"imported_meps": 1, "skipped_files": ["unknown.html"]}
    import json

    out = json.loads((tmp_path / "parsed" / "ep_meetings" / "101039.json").read_text(encoding="utf-8"))
    assert out["meeting_count"] == 2  # same meetings in two files are kept once
    assert sorted(out["imported_from"]) == ["101039_page1.html", "copy.html"]


def test_batch_stops_after_refusals(tmp_path: Path, monkeypatch) -> None:
    calls = []

    def refuse(url: str) -> tuple[int, str]:
        calls.append(url)
        return 403, ""

    monkeypatch.setattr(ep_meetings, "_get", refuse)
    monkeypatch.setattr(ep_meetings.time, "sleep", lambda s: None)
    result = ep_meetings.fetch_batch(
        tmp_path / "parsed", tmp_path / "raw", mep_ids=["1", "2", "3", "4", "5"], max_consecutive_errors=3
    )
    assert len(calls) == 3
    assert "HTTP 403" in result["stop_reason"]
    assert result["meps_collected"] == 0
