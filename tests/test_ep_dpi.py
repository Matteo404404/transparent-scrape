from pathlib import Path

import pytest

from transparent_scrape.sources import ep_dpi

FIX = Path(__file__).parent / "fixtures"


def test_english_dpi_sections_and_amounts() -> None:
    dpi = ep_dpi.parse_dpi_text((FIX / "dpi_en.txt").read_text(encoding="utf-8"))
    prev = dpi["previous_occupations"]
    assert len(prev) == 3
    lecturer = prev[1]
    assert lecturer["amount"] == 1250.5 and lecturer["currency"] == "EUR" and lecturer["period"] == "monthly"
    assert lecturer["text"] == "Lecturer at the Example University of Applied Sciences"
    assert lecturer["source_line"].startswith("2. Lecturer at the Example University of 1.250,50 EUR Monthly")
    assert prev[2]["unpaid"] is True and prev[2]["text"] == "Member of the board of Example Party"
    paid = dpi["paid_outside_activities"]
    assert paid[0]["amount"] == 6000 and paid[0]["period"] == "yearly"
    memberships = dpi["memberships_and_other_activities"]
    assert memberships[1]["period"] == "per_session"
    # in holdings an X is a column mark, not "no income"
    assert dpi["holdings"][0]["unpaid"] is False
    support = dpi["third_party_support"]
    assert len(support) == 1 and "Example Industry Association" in support[0]["text"]
    assert dpi["other_interests"] == []
    assert dpi["additional_information"][0]["text"] == "Income from the column is donated to charity."
    assert dpi["declared_on"] == "2024-06-26"


def test_german_dpi_same_rules() -> None:
    dpi = ep_dpi.parse_dpi_text((FIX / "dpi_de.txt").read_text(encoding="utf-8"))
    assert dpi["previous_occupations"][0]["period"] == "yearly"
    assert dpi["previous_occupations"][0]["text"] == "Vorsitzende Beispielverband für Landschaftspflege"
    assert dpi["paid_outside_activities"] == []
    assert dpi["memberships_and_other_activities"][0]["amount"] == 4100
    assert dpi["third_party_support"] == [] and dpi["holdings"] == []
    assert dpi["declared_on"] == "2026-04-30"


def test_unreadable_text_is_rejected() -> None:
    assert ep_dpi.parse_dpi_text("(cid:5)(cid:6)(cid:7)") is None


@pytest.mark.parametrize(
    "text,value,cur",
    [
        ("4 100 EUR", 4100, "EUR"),
        ("1,500.00 €", 1500, "EUR"),
        ("2.000 EUR", 2000, "EUR"),
        ("3500 PLN", 3500, "PLN"),
        ("no money", None, None),
        ("Calle de la princesa 2, 28008 2000 EUR monatlich", 2000, "EUR"),
        ("lektor alates sügis 2023 500 EUR Kord kuus", 500, "EUR"),
        ("11200 EUR monatlich", 11200, "EUR"),
    ],
)
def test_parse_amount(text, value, cur) -> None:
    v, c, _ = ep_dpi.parse_amount(text)
    assert v == value and c == cur


def test_period_needs_one_clear_kind() -> None:
    assert ep_dpi.classify_period("monatlich") == "monthly"
    assert ep_dpi.classify_period("rocznie") == "yearly"
    assert ep_dpi.classify_period("monthly or yearly") is None
    assert ep_dpi.classify_period("") is None


def test_attendance_declaration() -> None:
    dat = ep_dpi.parse_dat_text((FIX / "dat_en.txt").read_text(encoding="utf-8"))
    assert dat["attended_from"] == "2025-09-17" and dat["attended_to"] == "2025-09-18"
    assert dat["declared_on"] == "2025-10-01"
    assert dat["third_party_register_ids"][0]["register_id"] == "288119192442-46"
    assert "288119192442-46" in dat["third_party_register_ids"][0]["source_line"]


def test_structure_mep_uses_latest_readable_dpi() -> None:
    en = (FIX / "dpi_en.txt").read_text(encoding="utf-8")
    fin = {
        "mep_id": "1",
        "declarations": [
            {"doc_id": "a_1700000000000", "pdf_url": "https://x/mep-documents/DPI/10/a.pdf", "pdf_text": en},
            {"doc_id": "b_1800000000000", "pdf_url": "https://x/mep-documents/DPI/10/b.pdf", "pdf_text": "(cid:1)"},
            {"doc_id": "c", "pdf_url": "https://x/mep-documents/DAT/10/c.pdf", "pdf_text": (FIX / "dat_en.txt").read_text(encoding="utf-8")},
        ],
    }
    out = ep_dpi.structure_mep(fin)
    assert out["dpi"]["pdf_url"].endswith("a.pdf")
    assert out["dpi"]["is_latest_filed"] is False and out["dpi_unreadable_newer"] == 1
    assert len(out["attendance"]) == 1
