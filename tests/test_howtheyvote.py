import gzip
from pathlib import Path

from transparent_scrape.sources import howtheyvote

FIXTURES = Path(__file__).parent / "fixtures"


def _gz(src: Path, dest: Path) -> Path:
    with gzip.open(dest, "wt", encoding="utf-8") as handle:
        handle.write(src.read_text(encoding="utf-8"))
    return dest


def test_term_stats_from_fixture(tmp_path: Path) -> None:
    member_votes = _gz(FIXTURES / "htv_member_votes.csv", tmp_path / "member_votes.csv.gz")
    votes = _gz(FIXTURES / "htv_votes.csv", tmp_path / "votes.csv.gz")

    stats, vote_count = howtheyvote.compute_term_stats(member_votes, votes)

    # vote 1 is from the previous term and is ignored
    assert vote_count == 3
    # vote 102 is a 1-1 tie inside PPE: no majority, so it is not compared
    assert stats["10"]["with_group"] == 2 and stats["10"]["against_group"] == 0
    assert stats["10"]["group_loyalty"] == 1.0
    assert stats["12"]["against_group"] == 1 and stats["12"]["group_loyalty"] == 0.5
    assert stats["11"]["did_not_vote"] == 1 and stats["11"]["turnout"] == round(2 / 3, 4)
    # non-attached: turnout yes, loyalty never
    assert stats["20"]["turnout"] == round(2 / 3, 4)
    assert stats["20"]["group_loyalty"] is None


def test_ranking_excludes_non_attached_and_small_samples() -> None:
    by_mep = {
        "1": {"votes_cast": 900, "group_loyalty": 0.80, "group_code": "PPE"},
        "2": {"votes_cast": 900, "group_loyalty": None, "group_code": "NI"},
        "3": {"votes_cast": 10, "group_loyalty": 0.10, "group_code": "S&D"},
        "4": {"votes_cast": 800, "group_loyalty": 0.95, "group_code": "RENEW"},
    }
    payload = howtheyvote.build_payload(by_mep, {}, 1000)
    assert [r["mep_id"] for r in payload["lowest_loyalty"]] == ["1", "4"]
    assert payload["since"] == howtheyvote.TERM_10_START
