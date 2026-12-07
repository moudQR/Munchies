from types import SimpleNamespace

import pytest

from psychef import kitchen
from psychef.config import ROOT, load_config
from psychef.recipe import Ingredient
from psychef.validate import load_allergen_terms

KITCHEN = load_config()["kitchen"]
TERMS = load_allergen_terms(ROOT / "data" / "allergens.csv")
SUBS = kitchen.load_substitutions(ROOT / "data" / "substitutions.csv")


def make_recipe(ingredients, servings=4, allergens=(), steps=("Mix everything.",)):
    rows = [Ingredient(qty=q, unit=u, item=i, prep=None) for q, u, i in ingredients]
    return SimpleNamespace(
        id="t001", title="Test", servings=servings, allergens=list(allergens), ingredients=rows, steps=list(steps)
    )


CAKE = make_recipe(
    [
        (1, "cup", "plain flour"),
        (3, "piece", "eggs"),
        (1, "tsp", "baking powder"),
        (1, "pinch", "salt"),
        (None, "to_taste", "black pepper"),
        (100, "g", "sugar"),
    ],
    allergens=["gluten", "eggs"],
    steps=("Bake for 30 minutes.",),
)


def scaled(recipe, servings, allergens=(), to_metric=True):
    out = kitchen.scale_recipe(recipe, servings, list(allergens), TERMS, KITCHEN, to_metric)
    return out, {row["item"]: row for row in out["ingredients"]}


def test_scaling_is_linear_and_converts_us_units():
    out, rows = scaled(CAKE, 8)
    assert out["factor"] == 2
    assert (rows["sugar"]["qty"], rows["sugar"]["unit"]) == (200, "g")
    assert (rows["plain flour"]["qty"], rows["plain flour"]["unit"]) == (473.2, "ml")


def test_original_units_are_kept_when_asked():
    _, rows = scaled(CAKE, 8, to_metric=False)
    assert (rows["plain flour"]["qty"], rows["plain flour"]["unit"]) == (2, "cup")


def test_whole_items_round_up_to_a_half_with_a_note():
    _, rows = scaled(CAKE, 3)
    assert (rows["eggs"]["qty"], rows["eggs"]["note"]) == (2.5, "whole")
    _, rows = scaled(CAKE, 2)
    assert (rows["eggs"]["qty"], rows["eggs"]["note"]) == (1.5, None)


def test_non_linear_items_get_fixed_notes():
    out, rows = scaled(CAKE, 8)
    assert rows["baking powder"]["note"] == "leavener"
    assert rows["salt"]["note"] == "seasoning"
    assert rows["black pepper"]["qty"] is None
    assert set(out["notes"]) == {"leavener", "seasoning", "time", "baking"}
    assert out["notes"]["time"] == KITCHEN["scale_notes"]["time"]


def test_same_servings_has_no_time_note():
    out, _ = scaled(CAKE, 4)
    assert "time" not in out["notes"]


def test_scaling_refuses_a_recipe_with_the_users_allergen():
    with pytest.raises(kitchen.KitchenError, match="eggs"):
        scaled(CAKE, 8, ["eggs"])


def test_untagged_allergen_is_still_refused():
    # the curator forgot the tag; the recompute from allergens.csv still finds the milk
    recipe = make_recipe([(200, "g", "butter")], allergens=[])
    with pytest.raises(kitchen.KitchenError, match="milk"):
        scaled(recipe, 8, ["milk"])


def test_scaling_reports_the_recipes_allergens():
    out, _ = scaled(CAKE, 8)
    assert {"gluten", "eggs"} <= set(out["allergens"])


def test_absurd_scale_is_refused():
    with pytest.raises(kitchen.KitchenError, match="smaller steps"):
        scaled(CAKE, 400)


def subs(ingredient, allergens=(), diet=None):
    return kitchen.substitute(ingredient, SUBS, list(allergens), TERMS, KITCHEN, diet)


def test_substitutes_come_with_ratio_why_and_source():
    out = subs("buttermilk")
    assert out["substitutes"] and all(s["ratio"] and s["why"] and s["source"] for s in out["substitutes"])


def test_substitutes_never_contain_the_users_allergens():
    for allergen in ("milk", "soybeans", "gluten", "tree_nuts", "sesame", "celery"):
        for row in SUBS:
            for option in subs(row["ingredient"], [allergen])["substitutes"]:
                assert allergen not in option["allergens"], (row["ingredient"], option["substitute"])


def test_term_scan_catches_a_missing_tag():
    rows = [{**SUBS[0], "ingredient": "buttermilk", "substitute": "almond milk + lemon juice", "allergens": []}]
    out = kitchen.substitute("buttermilk", rows, ["tree_nuts"], TERMS, KITCHEN)
    assert out["substitutes"] == [] and out["removed_for_allergens"] == 1


def test_diet_filter_and_plural_names():
    out = subs("egg", diet="vegan")
    assert out["substitutes"] and out["removed_for_diet"] == 0
    milk = subs("milk", ["soybeans"], diet="nut_free")
    assert {s["substitute"] for s in milk["substitutes"]} == {"oat milk", "rice milk"}


def test_every_table_tag_agrees_with_the_term_scan():
    # a row whose substitute text names an allergen its tag lacks is a curation mistake
    for row in SUBS:
        scanned = kitchen.item_allergens(row["substitute"], TERMS)
        assert scanned <= set(row["allergens"]), (row["substitute"], scanned)


def test_unknown_ingredient_and_missing_table_fail():
    with pytest.raises(kitchen.KitchenError, match="no substitutions"):
        subs("unicorn dust")
    with pytest.raises(kitchen.KitchenError, match="allergen table"):
        kitchen.substitute("milk", SUBS, [], None, KITCHEN)


def test_brine():
    assert kitchen.brine_calc(5, 10, water_ml=1000)["salt_g"] == 50
    assert kitchen.brine_calc(1, 10, meat_g=1500)["salt_g"] == 15
    with pytest.raises(kitchen.KitchenError, match="either"):
        kitchen.brine_calc(5, 10, water_ml=1000, meat_g=500)
    with pytest.raises(kitchen.KitchenError, match="at most"):
        kitchen.brine_calc(30, 10, water_ml=1000)


@pytest.mark.parametrize(
    "temp, source, target, expected",
    [(180, "c", "f", 356), (350, "f", "c", 177), (180, "c", "fan_c", 160), (4, "gas", "c", 180), (200, "c", "gas", 6)],
)
def test_oven_convert(temp, source, target, expected):
    assert kitchen.oven_convert(temp, source, target, KITCHEN)["result"] == expected


def test_oven_convert_refuses_unknown_gas_mark():
    with pytest.raises(kitchen.KitchenError, match="gas mark"):
        kitchen.oven_convert(12, "gas", "c", KITCHEN)


def test_yeast_convert():
    assert kitchen.yeast_convert(20, "fresh", "instant", KITCHEN)["result_g"] == 8
    assert kitchen.yeast_convert(7, "instant", "active_dry", KITCHEN)["result_g"] == 8.8


def test_pan_scale():
    assert kitchen.pan_scale("20 cm round", "20 cm round")["factor"] == 1
    assert kitchen.pan_scale("20 cm square", "23x33 cm")["factor"] == 1.9
    assert kitchen.pan_scale('8" square', "8 in square")["factor"] == 1
    with pytest.raises(kitchen.KitchenError, match="round or square"):
        kitchen.pan_scale("20 cm", "23x33 cm")


def test_bakers_percent_round_trip():
    out = kitchen.bakers_percent({"bread flour": 400, "rye flour": 100, "water": 350, "salt": 10}, KITCHEN)
    assert out["flour_g"] == 500 and out["percents"]["water"] == 70 and out["percents"]["salt"] == 2
    back = kitchen.formula_from_percent(1000, out["percents"])
    assert back["grams"]["water"] == 700
    with pytest.raises(kitchen.KitchenError, match="no flour"):
        kitchen.bakers_percent({"water": 100}, KITCHEN)
