import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from psychef.recipe import Recipe
from psychef.validate import (
    check_quotas,
    check_recipe,
    diet_conflicts,
    duplicate_titles,
    load_allergen_terms,
    load_recipes,
    match_terms,
    recipe_allergens,
)

FIXTURES = Path(__file__).parent / "fixtures"
BASE = json.loads((FIXTURES / "recipe_stoofvlees.json").read_text(encoding="utf-8"))
TERMS = load_allergen_terms(FIXTURES / "allergens.csv")
QUOTAS = {
    "min_cuisines": 2,
    "min_vegetarian": 1,
    "min_vegan": 1,
    "min_gluten_free": 1,
    "min_baking": 1,
    "min_quick": 1,
    "quick_max_min": 20,
    "min_long": 1,
    "long_min_min": 90,
    "min_us_units": 1,
    "min_near_duplicate_pairs": 3,
    "min_using_pantry": 1,
}


def make(**changes):
    data = copy.deepcopy(BASE)
    data.update(changes)
    return data


def with_ingredients(*items, **changes):
    ingredients = [{"qty": 1, "unit": "g", "item": item, "prep": None} for item in items]
    return Recipe.model_validate(make(ingredients=ingredients, **changes))


def allergens_of(*items):
    return set(recipe_allergens(with_ingredients(*items), TERMS))


def test_fixture_recipe_is_valid():
    recipe = Recipe.model_validate(BASE)
    assert check_recipe(recipe, TERMS) == ([], [])


def test_peanut_butter_is_peanuts_not_milk():
    assert allergens_of("smooth peanut butter") == {"peanuts"}


def test_butter_alone_is_milk():
    assert allergens_of("unsalted butter") == {"milk"}


def test_look_alike_marked_none_is_safe():
    assert allergens_of("cocoa butter", "coconut milk") == set()


def test_plurals_match():
    assert allergens_of("flaked almonds") == {"tree_nuts"}
    assert allergens_of("eggs") == {"eggs"}


def test_one_term_can_carry_two_allergens():
    assert allergens_of("worcestershire sauce") == {"fish", "gluten"}


def test_word_boundaries_stop_partial_words():
    assert match_terms("eggplant and butternut squash", ["egg", "butter"]) == []


def test_prep_is_scanned_too():
    data = make(ingredients=[{"qty": 1, "unit": "tbsp", "item": "oil", "prep": "or melted butter"}])
    assert set(recipe_allergens(Recipe.model_validate(data), TERMS)) == {"milk"}


def test_missing_allergen_tag_is_an_error():
    recipe = with_ingredients("peanut butter", allergens=[])
    errors, _ = check_recipe(recipe, TERMS)
    assert any("'peanuts' found in (peanut butter)" in e for e in errors)


def test_extra_allergen_tag_is_an_error():
    recipe = with_ingredients("salt", allergens=["sesame"])
    errors, _ = check_recipe(recipe, TERMS)
    assert any("lists 'sesame'" in e for e in errors)


def test_without_allergen_csv_only_tags_are_checked():
    recipe = with_ingredients("peanut butter", allergens=[])
    assert check_recipe(recipe, None) == ([], [])


def test_unknown_allergen_in_csv_is_refused(tmp_path):
    path = tmp_path / "allergens.csv"
    path.write_text("allergen,term,language,note\nnuts,almond,en,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="line 2"):
        load_allergen_terms(path)


def test_wrong_csv_header_is_refused(tmp_path):
    path = tmp_path / "allergens.csv"
    path.write_text("id,name,synonyms\n1,gluten,wheat|rye\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing column"):
        load_allergen_terms(path)


def test_missing_csv_returns_none(tmp_path):
    assert load_allergen_terms(tmp_path / "nope.csv") is None


def test_vegan_with_butter_conflicts():
    diet = {"vegetarian": True, "vegan": True, "gluten_free": False, "dairy_free": True, "nut_free": True}
    recipe = with_ingredients("butter", diet=diet, allergens=[])
    assert any("contains 'butter'" in p for p in diet_conflicts(recipe))


def test_vegan_with_peanut_butter_is_fine():
    diet = {"vegetarian": True, "vegan": True, "gluten_free": True, "dairy_free": True, "nut_free": False}
    recipe = with_ingredients("peanut butter", "coconut milk", diet=diet, allergens=["peanuts"])
    assert diet_conflicts(recipe) == []


def test_gluten_free_flour_and_rice_flour_are_fine():
    diet = {"vegetarian": True, "vegan": False, "gluten_free": True, "dairy_free": True, "nut_free": True}
    recipe = with_ingredients("gluten-free flour", "rice flour", diet=diet, allergens=[])
    assert diet_conflicts(recipe) == []


def test_gluten_free_with_soy_sauce_conflicts():
    diet = {"vegetarian": True, "vegan": True, "gluten_free": True, "dairy_free": True, "nut_free": True}
    recipe = with_ingredients("soy sauce", diet=diet, allergens=[])
    assert any("contains 'soy sauce'" in p for p in diet_conflicts(recipe))


def test_dairy_free_with_milk_allergen_conflicts():
    diet = {"vegetarian": False, "vegan": False, "gluten_free": False, "dairy_free": True, "nut_free": True}
    recipe = Recipe.model_validate(make(diet=diet))
    assert any("dairy_free" in p and "milk" in p for p in diet_conflicts(recipe))


def test_null_qty_only_for_to_taste():
    bad = make(ingredients=[{"qty": None, "unit": "g", "item": "salt", "prep": None}])
    with pytest.raises(ValidationError, match="only 'to_taste'"):
        Recipe.model_validate(bad)


def test_unknown_unit_fails():
    bad = make(ingredients=[{"qty": 1, "unit": "handful", "item": "spinach", "prep": None}])
    with pytest.raises(ValidationError):
        Recipe.model_validate(bad)


def test_unknown_field_fails():
    with pytest.raises(ValidationError):
        Recipe.model_validate(make(cook_time=10))


def test_unknown_allergen_key_fails():
    with pytest.raises(ValidationError):
        Recipe.model_validate(make(allergens=["nuts"]))


def test_file_name_must_match_id(tmp_path):
    (tmp_path / "r002.json").write_text(json.dumps(BASE), encoding="utf-8")
    recipes, errors = load_recipes(tmp_path)
    assert recipes == []
    assert "does not match the file name" in errors["r002.json"][0]


def test_schema_errors_name_the_field(tmp_path):
    bad = make(servings=0)
    (tmp_path / "r001.json").write_text(json.dumps(bad), encoding="utf-8")
    _, errors = load_recipes(tmp_path)
    assert errors["r001.json"][0].startswith("servings:")


def test_duplicate_titles():
    a = Recipe.model_validate(BASE)
    b = Recipe.model_validate(make(id="r002", title="flemish beef stew (STOOFVLEES)"))
    assert len(duplicate_titles([a, b])) == 1


def test_quotas_count_what_they_should():
    stew = Recipe.model_validate(BASE)
    cookies = Recipe.model_validate(
        make(
            id="r002",
            title="Cookies",
            cuisine="American",
            time={"prep_min": 5, "cook_min": 10, "total_min": 15},
            ingredients=[{"qty": 1, "unit": "cup", "item": "peanut butter", "prep": None}],
            steps=["Bake at 350 °F for 10 minutes."],
        )
    )
    rows = {r["quota"]: r for r in check_quotas([stew, cookies], QUOTAS, ["eggs", "peanut butter"])}
    assert rows["cuisines"]["actual"] == 2
    assert rows["baking"]["ids"] == ["r002"]
    assert rows["US units"]["ids"] == ["r002"]
    assert rows["quick (<= 20 min)"]["ids"] == ["r002"]
    assert rows["long (>= 90 min)"]["ids"] == ["r001"]
    assert rows["uses pantry items"]["ids"] == ["r002"]
    assert rows["near-duplicate pairs"]["ok"] is None


def test_baking_powder_alone_is_not_baking():
    pancakes = Recipe.model_validate(make(steps=["Stir in the eggs and baking powder.", "Fry for 2 minutes."]))
    rows = {r["quota"]: r for r in check_quotas([pancakes], QUOTAS)}
    assert rows["baking"]["ids"] == []
