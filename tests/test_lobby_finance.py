from pathlib import Path

from transparent_scrape.sources import lobby_register

FIXTURE = Path(__file__).parent / "fixtures" / "lobby_organisations_sample.xml"


def _by_id() -> dict[str, dict]:
    return {o["register_id"]: o for o in lobby_register.load_organizations(FIXTURE)}


def test_ngo_budget_grants_and_funding() -> None:
    org = _by_id()["111111111111-01"]
    fin = org["finance"]
    assert fin["kind"] == "non_commercial"
    assert fin["period_start"] == "2024-01-01"
    assert fin["total_budget_eur"] == {"min": 1260031, "max": 1260031}
    assert [g["name"] for g in fin["eu_grants"]] == ["EU LIFE", "EU AID"]
    assert fin["eu_grants_total_eur"] == 82484 + 56299
    assert fin["funding_sources"] == ["Donations", "EU funding"]
    assert fin["contributions"][0]["amount_eur"]["max"] == 58586
    assert fin["lobby_costs_eur"] is None
    assert org["staff_persons"] == 8 and org["staff_fte"] == 0.8
    assert org["member_of"] == "European Environmental Bureau"
    assert org["has_members"] == "" and org["intergroups"] == ""
    assert org["registration_date"] == "2023-02-17"


def test_consultancy_clients_and_revenue() -> None:
    fin = _by_id()["222222222222-02"]["finance"]
    assert fin["kind"] == "consultancy"
    assert fin["revenue_eur"] == {"min": 60000, "max": 199999}
    assert fin["clients"][0] == {"name": "Client One", "amount_eur": {"min": None, "max": 10000}}
    assert fin["eu_grants"] == [] and fin["eu_grants_total_eur"] is None


def test_own_interest_costs_and_intermediaries() -> None:
    org = _by_id()["333333333333-03"]
    fin = org["finance"]
    assert fin["kind"] == "own_interests"
    assert fin["lobby_costs_eur"] == {"min": 100000, "max": 199999}
    assert fin["intermediaries"][0]["name"] == "Example Public Policy"
    assert org["intergroups"] == "Intergroup on Example Affairs"
    # existing field keeps working
    assert org["budget_max_eur"] == 199999
