import threading
from typing import Annotated, Literal
from urllib.parse import urlparse

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field
import sys
from pathlib import Path
from urllib.parse import urlparse

# running `python app/start_all.py` doesn't put src/ on sys.path; do it manually
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from psychef.config import ROOT, load_config

from psychef import pantry
from psychef.config import ROOT, load_config
from psychef.validate import load_allergen_terms, load_recipes

config = load_config()
SEED = ROOT / config["paths"]["pantry"]
STATE = ROOT / config["paths"]["pantry_state"]
WRITES = ROOT / config["paths"]["pantry_writes"]
# tools run in worker threads: one lock around every load-change-save, reads included (Windows can't swap an open file)
LOCK = threading.Lock()
MCP = config["mcp"]
TERMS = load_allergen_terms(ROOT / config["paths"]["allergens"])
RECIPES, _ = load_recipes(ROOT / config["paths"]["recipes"])
RECIPES_BY_ID = {r.id: r for r in RECIPES}

AllergenList = Annotated[
    list[str],
    Field(description="The user's allergy profile as EU-14 keys, e.g. ['peanuts', 'milk']. Always pass it."),
]

WriteId = Annotated[
    str | None,
    Field(description="A unique id for this confirmed change; sending the same id again doesn't apply it twice."),
]

mcp = FastMCP("pantry")


def stock_now():
    with LOCK:
        return pantry.load_items(STATE, SEED)


def write(change, write_id, apply):
    with LOCK:
        writes = pantry.load_writes(WRITES)
        if write_id and write_id in writes:
            if writes[write_id]["change"] != change:
                raise ToolError(f"write_id '{write_id}' was already used for another change")
            return {**writes[write_id]["result"], "already_applied": True}
        stock = pantry.load_items(STATE, SEED)
        try:
            result = apply(stock)
        except pantry.PantryError as e:
            raise ToolError(str(e)) from e
        pantry.save_items(STATE, stock)
        if write_id:
            pantry.remember_write(writes, write_id, change, result, MCP["write_ids_kept"])
            pantry.write_json(WRITES, writes)
        return {**result, "already_applied": False}


@mcp.resource("pantry://items", description="Everything in the pantry: item, qty, unit, place, expires (ISO date).")
def items() -> list[dict]:
    return stock_now()


@mcp.resource("pantry://expiring", description="Pantry items that expire within the next few days, soonest first.")
def expiring_items() -> list[dict]:
    return pantry.expiring(stock_now(), MCP["expiring_days"])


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
    write_id: WriteId = None,
) -> dict:
    change = {"tool": "add_item", "item": item, "qty": qty, "unit": unit, "place": place, "days": expires_in_days}
    return write(change, write_id, lambda stock: dict(pantry.add_item(stock, item, qty, unit, place, expires_in_days)))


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
    write_id: WriteId = None,
) -> dict:
    change = {"tool": "use_item", "item": item, "qty": qty, "unit": unit}
    return write(change, write_id, lambda stock: pantry.use_item(stock, item, qty, unit))


@mcp.tool(
    description=(
        "Recipes the user can make with what is in the pantry, fewest missing or short ingredients first. 'short' "
        "lists items the pantry has too little of; 'check' items are in another unit (e.g. pieces vs grams). Recipes "
        "containing any of the user's allergens are never returned. Salt, pepper, water, oil and to-taste items count "
        "as at home."
    ),
    annotations={"readOnlyHint": True},
)
def can_make(
    allergens: AllergenList,
    diet: Annotated[
        list[Literal["vegetarian", "vegan", "gluten_free", "dairy_free", "nut_free"]] | None,
        Field(description="Every diet the recipe must meet"),
    ] = None,
    exclude_recipe_ids: Annotated[list[str] | None, Field(description="Recipe ids never to offer")] = None,
    exclude_ingredients: Annotated[
        list[str] | None, Field(description="Ingredients the user won't eat (also outside the EU 14, e.g. banana)")
    ] = None,
) -> list[dict]:
    stock = stock_now()
    return run(
        lambda: pantry.can_make(
            RECIPES,
            stock,
            allergens,
            TERMS,
            MCP["staples"],
            MCP["can_make_limit"],
            MCP["pantry_aliases"],
            diet or [],
            exclude_recipe_ids or [],
            exclude_ingredients or [],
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
    stock = stock_now()
    return run(
        lambda: pantry.shopping_list(
            RECIPES_BY_ID, recipe_ids, servings, stock, allergens, TERMS, MCP["staples"], MCP["pantry_aliases"]
        )
    )


if __name__ == "__main__":
    url = urlparse(MCP["pantry_url"])
    mcp.run(transport="http", host=url.hostname, port=url.port, path=url.path)
