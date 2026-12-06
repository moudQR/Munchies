from typing import Annotated
from urllib.parse import urlparse

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from psychef import pantry
from psychef.config import ROOT, load_config
from psychef.validate import load_allergen_terms, load_recipes

config = load_config()
SEED = ROOT / config["paths"]["pantry"]
STATE = ROOT / config["paths"]["pantry_state"]
MCP = config["mcp"]
TERMS = load_allergen_terms(ROOT / config["paths"]["allergens"])
RECIPES, _ = load_recipes(ROOT / config["paths"]["recipes"])
RECIPES_BY_ID = {r.id: r for r in RECIPES}

AllergenList = Annotated[
    list[str],
    Field(description="The user's allergy profile as EU-14 keys, e.g. ['peanuts', 'milk']. Always pass it."),
]

mcp = FastMCP("pantry")


@mcp.resource("pantry://items", description="Everything in the pantry: item, qty, unit, place, expires (ISO date).")
def items() -> list[dict]:
    return pantry.load_items(STATE, SEED)


@mcp.resource("pantry://expiring", description="Pantry items that expire within the next few days, soonest first.")
def expiring_items() -> list[dict]:
    return pantry.expiring(pantry.load_items(STATE, SEED), MCP["expiring_days"])


def run(action):
    try:
        return action()
    except pantry.PantryError as e:
        raise ToolError(str(e)) from e


@mcp.tool(
    description=(
        "Add an item to the pantry, or add to its quantity if it is already there. Only call this after the user "
        "confirmed the change in the app."
    )
)
def add_item(
    item: Annotated[str, Field(description="Ingredient name, e.g. 'milk'")],
    qty: Annotated[float, Field(gt=0, description="Amount added")],
    unit: Annotated[str, Field(description="Unit: g, kg, ml, l, piece, bunch, can, ...")],
    place: Annotated[str, Field(description="fridge, freezer or cupboard")] = "cupboard",
    expires_in_days: Annotated[int | None, Field(ge=0, description="Days until it expires; null if it keeps")] = None,
) -> dict:
    def action():
        stock = pantry.load_items(STATE, SEED)
        result = pantry.add_item(stock, item, qty, unit, place, expires_in_days)
        pantry.save_items(STATE, stock)
        return result

    return run(action)


@mcp.tool(
    description=(
        "Take an amount of an item out of the pantry (the user used it). Only call this after the user confirmed "
        "the change in the app. Fails if the item is missing or there is not enough."
    )
)
def use_item(
    item: Annotated[str, Field(description="Ingredient name, e.g. 'eggs'")],
    qty: Annotated[float, Field(gt=0, description="Amount used")],
    unit: Annotated[str, Field(description="Unit of the amount")],
) -> dict:
    def action():
        stock = pantry.load_items(STATE, SEED)
        result = pantry.use_item(stock, item, qty, unit)
        pantry.save_items(STATE, stock)
        return result

    return run(action)


@mcp.tool(
    description=(
        "Recipes the user can make with what is in the pantry, fewest missing ingredients first. Recipes containing "
        "any of the user's allergens are never returned. Salt, pepper, water, oil and to-taste items count as at home."
    ),
    annotations={"readOnlyHint": True},
)
def can_make(allergens: AllergenList) -> list[dict]:
    stock = pantry.load_items(STATE, SEED)
    return run(
        lambda: pantry.can_make(
            RECIPES, stock, allergens, TERMS, MCP["staples"], MCP["can_make_limit"], MCP["pantry_aliases"]
        )
    )


@mcp.tool(
    description=(
        "Shopping list for one or more recipes: ingredients scaled to the servings, merged, minus what the pantry "
        "already has. Recipes with any of the user's allergens are refused and listed under 'refused'."
    ),
    annotations={"readOnlyHint": True},
)
def shopping_list(
    recipe_ids: Annotated[list[str], Field(description="Recipe ids, e.g. ['r018']")],
    allergens: AllergenList,
    servings: Annotated[int | None, Field(gt=0, description="Servings wanted; null keeps each recipe's own")] = None,
) -> dict:
    stock = pantry.load_items(STATE, SEED)
    return run(
        lambda: pantry.shopping_list(
            RECIPES_BY_ID, recipe_ids, servings, stock, allergens, TERMS, MCP["staples"], MCP["pantry_aliases"]
        )
    )


if __name__ == "__main__":
    url = urlparse(MCP["pantry_url"])
    mcp.run(transport="http", host=url.hostname, port=url.port, path=url.path)
