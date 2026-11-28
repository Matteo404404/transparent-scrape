from transparent_scrape.core.tags import tag_evidence, tag_text


def test_evidence_names_field_and_term():
    ev = tag_evidence({"name": "Example Defence Industry Association", "goals": "We represent arms export controls experts."})
    assert ev["defense"][0] == {"field": "name", "term": "Defence Industry", "excerpt": "Example Defence Industry Association"}


def test_known_noise_is_not_tagged():
    # justice and technology experts: "security" alone is not a defence term
    assert "defense" not in tag_evidence({"goals": "a better justice system and safeguarding digital security"})
    assert "fossil_fuels" not in tag_evidence({"goals": "cutting greenhouse gas emissions and promoting olive oil"})
    assert "finance" not in tag_evidence({"name": "European Food Banks Federation"})
    assert "agriculture" not in tag_evidence({"goals": "food safety for consumers"})


def test_no_rule_on_religion():
    assert tag_text("Jewish community centre") == []


def test_tag_text_still_works():
    assert tag_text("Natural gas producers", None) == ["fossil_fuels"]
