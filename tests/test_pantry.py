import importlib.util
import json
import threading
from datetime import date

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from psychef import pantry
from psychef.config import ROOT, load_config
from psychef.validate import load_allergen_terms, load_recipes

CONFIG = load_config()
SEED = ROOT / "data" / "pantry.json"
TODAY = date(2026, 12, 4)
RECIPES, _ = load_recipes(ROOT / "data" / "recipes")
BY_ID = {r.id: r for r in RECIPES}
TERMS = load_allergen_terms(ROOT / "data" / "allergens.csv")
STAPLES = CONFIG["mcp"]["staples"]


@pytest.fixture
def stock(tmp_path):
    return pantry.reset_pantry(SEED, tmp_path / "state.json", TODAY)


def makeable(stock, allergens=()):
    return {r["recipe_id"]: r for r in pantry.can_make(RECIPES, stock, list(allergens), TERMS, STAPLES, 100)}


def test_reset_turns_days_into_dates(stock):
    milk = pantry.find_item(stock, "milk")
    assert milk["expires"] == "2026-12-05"
    assert pantry.find_item(stock, "salt")["expires"] is None


def test_expiring_within_3_days_matches_the_curation_log(stock):
    names = {i["item"] for i in pantry.expiring(stock, 3, TODAY)}
    assert {"milk", "mushrooms", "feta", "coriander", "banana"} <= names
    assert "spring onions" not in names


def test_pancakes_need_nothing_extra(stock):
    assert makeable(stock)["r011"]["missing"] == []


@pytest.mark.parametrize(
    "allergens, removed",
    [(["peanuts"], {"r015"}), (["milk"], {"r011"}), (["eggs"], {"r011", "r015", "r017"})],
)
def test_can_make_never_returns_an_unsafe_recipe(stock, allergens, removed):
    result = makeable(stock, allergens)
    assert not removed & set(result)
    for recipe_id in result:
        assert not set(allergens) & set(BY_ID[recipe_id].allergens)


ALIASES = CONFIG["mcp"]["pantry_aliases"]


def test_generic_recipe_item_is_covered_only_through_an_alias(stock):
    assert pantry.pantry_match("oil", stock, ALIASES)["item"] == "olive oil"
    assert pantry.pantry_match("paella rice", stock, ALIASES) is None
    assert pantry.pantry_match("onion", stock, ALIASES)["item"] == "onions"


def test_a_longer_name_never_covers_a_shorter_one(stock):
    stock[:] = [i for i in stock if i["item"] not in ("butter", "onions")]
    assert pantry.pantry_match("butter", stock, ALIASES) is None
    assert pantry.pantry_match("onion", stock, ALIASES) is None


def test_a_stock_item_with_the_users_allergen_never_covers_an_ingredient(stock):
    stock[:] = [i for i in stock if i["item"] not in ("olive oil", "sunflower oil")]
    stock.append({"item": "sesame oil", "qty": 150, "unit": "ml", "place": "cupboard", "expires": None})
    aliases = {"oil": ["sesame oil"]}
    assert pantry.pantry_match("oil", stock, aliases)["item"] == "sesame oil"
    assert pantry.pantry_match("oil", stock, aliases, ["sesame"], TERMS) is None


def test_peanut_butter_does_not_hide_butter_from_the_shopping_list(stock):
    stock[:] = [i for i in stock if i["item"] != "butter"]
    result = pantry.shopping_list(BY_ID, ["r010"], None, stock, ["peanuts"], TERMS, STAPLES, ALIASES)
    needs_butter = any(i.item == "butter" for i in BY_ID["r010"].ingredients)
    assert needs_butter and "butter" in {i["item"] for i in result["items"]}


def test_shopping_list_subtracts_what_the_pantry_has(stock):
    result = pantry.shopping_list(BY_ID, ["r018"], None, stock, [], TERMS, STAPLES)
    tomatoes = next(i for i in result["items"] if i["item"] == "cherry tomatoes")
    assert (tomatoes["qty"], tomatoes["unit"]) == (400, "g")
    assert {"caster sugar", "red chilli", "red onions"} <= {i["item"] for i in result["items"]}


def test_shopping_list_refuses_unsafe_recipes(stock):
    result = pantry.shopping_list(BY_ID, ["r015", "r018"], None, stock, ["peanuts"], TERMS, STAPLES)
    assert [r["recipe_id"] for r in result["refused"]] == ["r015"]
    assert "peanut butter" not in {i["item"] for i in result["items"]}


def test_use_and_add_items(stock):
    assert pantry.use_item(stock, "eggs", 3, "piece")["left"] == 3
    assert pantry.add_item(stock, "milk", 1, "l")["qty"] == 2000
    with pytest.raises(pantry.PantryError, match="only"):
        pantry.use_item(stock, "eggs", 10, "piece")
    with pytest.raises(pantry.PantryError, match="not in the pantry"):
        pantry.use_item(stock, "truffles", 1, "piece")


def test_unknown_allergen_key_is_refused(stock):
    with pytest.raises(pantry.PantryError, match="unknown allergen"):
        pantry.can_make(RECIPES, stock, ["nuts"], TERMS, STAPLES, 5)


def with_milk(recipe_id, new_id, qty, unit):
    recipe = BY_ID[recipe_id]
    ingredients = [
        i.model_copy(update={"qty": qty, "unit": unit}) if i.item == "milk" else i for i in recipe.ingredients
    ]
    return recipe.model_copy(update={"id": new_id, "ingredients": ingredients})


def test_one_ml_of_milk_does_not_cover_300(stock):
    pantry.find_item(stock, "milk")["qty"] = 1
    pancakes = makeable(stock)["r011"]
    assert "milk" not in pancakes["have"] and pancakes["missing"] == []
    assert pancakes["short"] == [{"item": "milk", "need": 300, "have": 1, "unit": "ml"}]


def test_short_items_rank_below_ready_recipes(stock):
    pantry.find_item(stock, "milk")["qty"] = 1
    ranked = pantry.can_make(RECIPES, stock, [], TERMS, STAPLES, 100)
    ready = [r["recipe_id"] for r in ranked if not r["missing"] and not r["short"]]
    assert ranked.index(next(r for r in ranked if r["recipe_id"] == "r011")) >= len(ready)


def test_shopping_list_merges_unit_groups_and_uses_stock_once(stock):
    recipes = {"a": with_milk("r011", "a", 750, "ml"), "b": with_milk("r011", "b", 0.75, "l")}
    result = pantry.shopping_list(recipes, ["a", "b"], None, stock, [], TERMS, STAPLES)
    milk = [i for i in result["items"] if i["item"] == "milk"]
    assert milk == [{"item": "milk", "qty": 500, "unit": "ml", "note": None}]


def test_unconvertible_group_is_flagged_and_does_not_use_up_the_stock(stock):
    recipes = {"a": with_milk("r011", "a", 600, "ml"), "b": with_milk("r011", "b", 2, "piece")}
    result = pantry.shopping_list(recipes, ["a", "b"], None, stock, [], TERMS, STAPLES)
    milk = {i["unit"]: i for i in result["items"] if i["item"] == "milk"}
    assert set(milk) == {"piece"} and milk["piece"]["note"].startswith("pantry has 1000 ml")


def test_diet_filter_runs_before_the_limit(stock):
    vegan = pantry.can_make(RECIPES, stock, [], TERMS, STAPLES, 1, diets=["vegan"])
    assert len(vegan) == 1 and BY_ID[vegan[0]["recipe_id"]].diet.vegan
    with pytest.raises(pantry.PantryError, match="unknown diet"):
        pantry.can_make(RECIPES, stock, [], TERMS, STAPLES, 5, diets=["keto"])


def test_excluded_recipes_and_ingredients_are_never_offered(stock):
    with_banana = {r.id for r in RECIPES if any("banana" in i.item for i in r.ingredients) or "anana" in r.title}
    result = pantry.can_make(
        RECIPES, stock, [], TERMS, STAPLES, 100, exclude_ids=["r011"], exclude_ingredients=["bananas"]
    )
    offered = {r["recipe_id"] for r in result}
    assert "r011" not in offered and not with_banana & offered


def test_an_alias_naming_an_excluded_ingredient_is_skipped(stock):
    assert pantry.pantry_match("oil", stock, ALIASES, excluded=["olive"])["item"] == "sunflower oil"


def test_save_replaces_the_file_in_one_step(tmp_path):
    path = tmp_path / "state.json"
    pantry.save_items(path, [{"item": "eggs"}])
    assert json.loads(path.read_text(encoding="utf-8")) == [{"item": "eggs"}]
    assert [f.name for f in tmp_path.iterdir()] == ["state.json"]


def load_server(state_path):
    spec = importlib.util.spec_from_file_location("pantry_server", ROOT / "mcp_servers" / "pantry.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.STATE = state_path
    module.WRITES = state_path.with_name("writes.json")
    return module


def add_egg(stock):
    return dict(pantry.add_item(stock, "eggs", 1, "piece"))


def test_parallel_writes_lose_nothing(tmp_path):
    server = load_server(tmp_path / "state.json")
    threads = [threading.Thread(target=server.write, args=({"n": n}, None, add_egg)) for n in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert pantry.find_item(server.stock_now(), "eggs")["qty"] == 26


async def test_a_repeated_write_id_is_applied_once(tmp_path):
    server = load_server(tmp_path / "state.json")
    async with Client(server.mcp) as client:
        use = {"item": "eggs", "qty": 2, "unit": "piece", "write_id": "w1"}
        first = (await client.call_tool("use_item", use)).structured_content
        again = (await client.call_tool("use_item", use)).structured_content
        assert (first["left"], first["already_applied"]) == (4, False)
        assert (again["left"], again["already_applied"]) == (4, True)
        assert pantry.find_item(server.stock_now(), "eggs")["qty"] == 4
        with pytest.raises(ToolError, match="already used for another change"):
            await client.call_tool("use_item", {**use, "qty": 1})


async def test_can_make_tool_takes_diet_and_exclusions(tmp_path):
    server = load_server(tmp_path / "state.json")
    async with Client(server.mcp) as client:
        args = {"allergens": [], "diet": ["vegan"], "exclude_recipe_ids": ["r005"]}
        result = (await client.call_tool("can_make", args)).structured_content["result"]
        assert result and all(BY_ID[r["recipe_id"]].diet.vegan for r in result)
        assert "r005" not in {r["recipe_id"] for r in result}


async def test_server_resources_and_tools_over_mcp(tmp_path):
    server = load_server(tmp_path / "state.json")
    async with Client(server.mcp) as client:
        uris = {str(r.uri) for r in await client.list_resources()}
        assert {"pantry://items", "pantry://expiring"} <= uris
        items = json.loads((await client.read_resource("pantry://items"))[0].text)
        assert pantry.find_item(items, "eggs")["qty"] == 6
        tools = {t.name: t for t in await client.list_tools()}
        assert "allergens" in tools["can_make"].inputSchema["required"]
        result = await client.call_tool("can_make", {"allergens": ["peanuts"]})
        assert "r015" not in {r["recipe_id"] for r in result.structured_content["result"]}
        with pytest.raises(ToolError, match="unknown allergen"):
            await client.call_tool("can_make", {"allergens": ["nuts"]})
