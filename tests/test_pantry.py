import importlib.util
import json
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


def load_server(state_path):
    spec = importlib.util.spec_from_file_location("pantry_server", ROOT / "mcp_servers" / "pantry.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.STATE = state_path
    return module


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
