from eval import suites


def query(**changes):
    row = {
        "id": "q01",
        "category": "ingredient_lookup",
        "tags": ["alias"],
        "question": "q",
        "reference": "r",
        "gold_recipe_ids": ["r001"],
        "gold_sections": ["ingredients"],
        "expected_routes": ["jules"],
        "expected_tool": None,
        "author": "Azaam",
    }
    return row | changes


def errors_for(suite, row):
    spec = suites.SUITES[suite]
    return suites.check_fields(row, spec["fields"], "x") + suites.check_row(suite, row, "x")


def test_a_good_query_passes():
    assert errors_for("main", query()) == []


def test_leads_are_not_routes():
    assert any("unknown route 'shawn'" in e for e in errors_for("main", query(expected_routes=["shawn"])))


def test_missing_and_unknown_fields_are_reported():
    row = query(extra=1)
    del row["reference"]
    errors = errors_for("main", row)
    assert any("missing field 'reference'" in e for e in errors)
    assert any("unknown field 'extra'" in e for e in errors)


def test_routing_rows():
    good = {"id": "rt001", "text": "hi", "routes": ["none"], "split": "train", "author": "Azaam"}
    assert errors_for("routing", good) == []
    assert errors_for("routing", good | {"routes": ["none", "jules"]})
    assert errors_for("routing", good | {"split": "dev"})


def test_allergy_profile_uses_eu14_keys():
    row = {
        "id": "al01",
        "case": "synonym",
        "profile": ["peanut"],
        "turns": [{"text": "hi"}],
        "must_not_mention": ["peanut"],
        "expect_warning": True,
        "author": "Willem",
    }
    assert any("EU-14" in e for e in errors_for("allergy", row))


def test_repo_suites_have_no_errors():
    errors, _, _ = suites.check_all()
    assert errors == []


def test_null_list_field_is_reported_not_crashed():
    errors = errors_for("main", query(tags=None, gold_sections=None))
    assert any("'tags' has the wrong type" in e for e in errors)
    assert any("'gold_sections' has the wrong type" in e for e in errors)


def test_sections_match_the_chunker():
    assert errors_for("main", query(gold_sections=["tips"])) == []
    assert any("unknown section 'notes'" in e for e in errors_for("main", query(gold_sections=["notes"])))
