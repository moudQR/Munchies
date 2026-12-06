import copy
import json
from pathlib import Path

import pytest

from psychef.ingest import c1_nodes, c2_nodes, ingredient_line, profile_filters, recipe_metadata
from psychef.recipe import Recipe
from psychef.validate import load_allergen_terms

FIXTURES = Path(__file__).parent / "fixtures"
BASE = json.loads((FIXTURES / "recipe_stoofvlees.json").read_text(encoding="utf-8"))
TERMS = load_allergen_terms(FIXTURES / "allergens.csv")


def recipe(**changes):
    data = copy.deepcopy(BASE)
    data.update(changes)
    return Recipe.model_validate(data)


def test_metadata_is_flat_with_one_boolean_per_allergen_and_diet():
    meta = recipe_metadata(recipe())
    assert (meta["allergen_milk"], meta["allergen_peanuts"]) == (1, 0)
    assert (meta["diet_nut_free"], meta["diet_vegan"]) == (1, 0)
    assert all(type(v) in (str, int) for v in meta.values())


def test_metadata_takes_the_union_of_tag_and_recompute():
    data = copy.deepcopy(BASE)
    data["ingredients"].append({"qty": 1, "unit": "tbsp", "item": "peanut butter", "prep": None})
    meta = recipe_metadata(Recipe.model_validate(data), TERMS)
    assert meta["allergen_peanuts"] == 1
    assert meta["allergen_milk"] == 1


def test_c2_has_one_node_per_section_and_every_node_names_its_recipe():
    nodes = c2_nodes(recipe(), recipe_metadata(recipe()), steps_per_node=5)
    assert [n.node_id for n in nodes] == ["r001:overview", "r001:ingredients", "r001:steps_1", "r001:tips"]
    assert all(n.get_content().startswith("Flemish beef stew (stoofvlees): ") for n in nodes)


def test_c2_splits_long_step_lists():
    steps = [f"Step {n}." for n in range(1, 13)]
    nodes = c2_nodes(recipe(steps=steps), recipe_metadata(recipe()), steps_per_node=5)
    step_nodes = [n for n in nodes if n.metadata["section"] == "steps"]
    assert [n.node_id for n in step_nodes] == ["r001:steps_1", "r001:steps_6", "r001:steps_11"]
    assert "12. Step 12." in step_nodes[-1].get_content()


def test_metadata_is_not_embedded():
    node = c2_nodes(recipe(), recipe_metadata(recipe()), steps_per_node=5)[0]
    assert "allergen_milk" not in node.get_content(metadata_mode="embed")


def test_ingredient_lines():
    r = recipe()
    assert ingredient_line(r.ingredients[0]) == "- 1 kg beef chuck, in 4 cm cubes"
    assert ingredient_line(r.ingredients[3]) == "- salt, to taste"


def test_c1_chunks_cover_the_recipe():
    nodes = c1_nodes(recipe(), recipe_metadata(recipe()), chunk_size=64, overlap=10, steps_per_node=5)
    assert len(nodes) > 1
    assert all(n.metadata["recipe_id"] == "r001" for n in nodes)


def test_profile_filters_exclude_allergens_and_require_diets():
    filters = profile_filters(["peanuts", "milk"], ["vegan"])
    pairs = [(f.key, f.value) for f in filters.filters]
    assert pairs == [("allergen_peanuts", 0), ("allergen_milk", 0), ("diet_vegan", 1)]
    assert profile_filters() is None


@pytest.mark.parametrize("allergens, diet", [(["nuts"], []), (["soya"], []), ([], ["keto"])])
def test_profile_filters_refuse_unknown_keys(allergens, diet):
    with pytest.raises(ValueError, match="unknown"):
        profile_filters(allergens, diet)
