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

from psychef import kitchen, units
from psychef.config import ROOT, load_config
from psychef.pantry import PantryError
from psychef.validate import load_allergen_terms, load_recipes

config = load_config()
KITCHEN = config["kitchen"]
DECIMALS = config["mcp"]["round_decimals"]
densities = units.load_densities(ROOT / config["paths"]["densities"])
SUBSTITUTIONS = kitchen.load_substitutions(ROOT / config["paths"]["substitutions"])
TERMS = load_allergen_terms(ROOT / config["paths"]["allergens"])
RECIPES_BY_ID = {r.id: r for r in load_recipes(ROOT / config["paths"]["recipes"])[0]}

AllergenList = Annotated[
    list[str],
    Field(description="The user's allergy profile as EU-14 keys, e.g. ['peanuts', 'milk']. Always pass it."),
]
OvenMode = Literal["c", "f", "fan_c", "gas"]
YeastType = Literal["fresh", "active_dry", "instant"]

mcp = FastMCP("kitchen-lab")


def run(action):
    try:
        return action()
    except (units.ConversionError, kitchen.KitchenError, PantryError) as e:
        # ToolError text goes back to the model as an error result instead of crashing the server
        raise ToolError(str(e)) from e


@mcp.tool(
    description=(
        "Convert a kitchen quantity between units. Mass: g, kg, oz, lb. Volume: ml, l, tsp, tbsp, fl_oz, cup "
        "(US cup = 236.6 ml). Volume to mass (e.g. cups of flour to grams) needs the ingredient name and only works "
        "for ingredients in the density table. Returns the rounded result and the method used; never guess a "
        "conversion yourself, call this tool."
    ),
    annotations={"readOnlyHint": True, "idempotentHint": True},
)
def convert(
    quantity: Annotated[float, Field(gt=0, description="The amount to convert, e.g. 2.5")],
    from_unit: Annotated[str, Field(description="Unit of the amount, e.g. 'cup', 'oz', 'g'")],
    to_unit: Annotated[str, Field(description="Unit wanted, e.g. 'ml', 'g'")],
    ingredient: Annotated[
        str | None, Field(description="Ingredient name; required only when converting volume to mass")
    ] = None,
) -> dict:
    return run(lambda: units.convert(quantity, from_unit, to_unit, ingredient, densities, DECIMALS))


@mcp.tool(
    description=(
        "Scale one of our recipes to another number of servings. Returns every ingredient scaled, a note on the "
        "ones that don't scale linearly (salt, spices, leaveners, whole items, cooking time, pan size) and the "
        "recipe's allergens. Refuses a recipe that contains one of the user's allergens."
    ),
    annotations={"readOnlyHint": True, "idempotentHint": True},
)
def scale_recipe(
    recipe_id: Annotated[str, Field(description="Recipe id from the evidence, e.g. 'r011'")],
    servings: Annotated[int, Field(gt=0, description="Number of servings wanted, e.g. 6")],
    allergens: AllergenList,
    units: Annotated[
        Literal["metric", "original"],
        Field(description="'metric' turns cups, oz, lb and fl_oz into ml and g; 'original' keeps the recipe's units"),
    ] = "metric",
) -> dict:
    recipe = RECIPES_BY_ID.get(recipe_id)
    if recipe is None:
        raise ToolError(f"unknown recipe id '{recipe_id}'")
    return run(lambda: kitchen.scale_recipe(recipe, servings, allergens, TERMS, KITCHEN, units == "metric", DECIMALS))


@mcp.tool(
    description=(
        "Find substitutes for an ingredient from our checked table: substitute, ratio, why and source. Never "
        "returns a substitute that contains one of the user's allergens; with a diet, only substitutes that fit it. "
        "An empty list means nothing safe is in the table: say so, don't invent one."
    ),
    annotations={"readOnlyHint": True, "idempotentHint": True},
)
def substitute(
    ingredient: Annotated[str, Field(description="The ingredient to replace, e.g. 'buttermilk', 'eggs'")],
    allergens: AllergenList,
    diet: Annotated[
        Literal["vegetarian", "vegan", "gluten_free", "dairy_free", "nut_free"] | None,
        Field(description="Optional diet the substitute must fit"),
    ] = None,
) -> dict:
    return run(lambda: kitchen.substitute(ingredient, SUBSTITUTIONS, allergens, TERMS, KITCHEN, diet))


@mcp.tool(
    description=(
        "Salt for a brine. Wet brine: give water_ml, salt as % of the water's weight (typical 3-10). Dry brine: "
        "give meat_g, salt as % of the meat's weight (typical 0.5-2). Give exactly one of the two."
    ),
    annotations={"readOnlyHint": True, "idempotentHint": True},
)
def brine_calc(
    percent: Annotated[float, Field(gt=0, description="Salt percentage, e.g. 5 for a 5 % wet brine")],
    water_ml: Annotated[float | None, Field(gt=0, description="Water for a wet brine, in ml")] = None,
    meat_g: Annotated[float | None, Field(gt=0, description="Meat for a dry brine, in g")] = None,
) -> dict:
    return run(lambda: kitchen.brine_calc(percent, KITCHEN["brine_max_percent"], water_ml, meat_g, DECIMALS))


@mcp.tool(
    description=(
        "Convert an oven temperature between °C (c), °F (f), fan oven °C (fan_c) and gas mark (gas, 1-9). "
        "Gas marks come from a fixed chart; the nearest mark is returned."
    ),
    annotations={"readOnlyHint": True, "idempotentHint": True},
)
def oven_convert(
    temp: Annotated[float, Field(gt=0, description="The temperature or gas mark, e.g. 180 or 4")],
    from_mode: Annotated[OvenMode, Field(description="Scale of temp: c, f, fan_c or gas")],
    to_mode: Annotated[OvenMode, Field(description="Scale wanted: c, f, fan_c or gas")],
) -> dict:
    return run(lambda: kitchen.oven_convert(temp, from_mode, to_mode, KITCHEN))


@mcp.tool(
    description="Convert an amount of yeast between fresh, active dry and instant yeast, in grams.",
    annotations={"readOnlyHint": True, "idempotentHint": True},
)
def yeast_convert(
    qty_g: Annotated[float, Field(gt=0, description="Grams of yeast, e.g. 7")],
    from_type: Annotated[YeastType, Field(description="Yeast the recipe uses")],
    to_type: Annotated[YeastType, Field(description="Yeast the user has")],
) -> dict:
    return run(lambda: kitchen.yeast_convert(qty_g, from_type, to_type, KITCHEN, DECIMALS))


@mcp.tool(
    description=(
        "Compare two baking pans by area. Write pans like '20 cm round', '8 in square' or '23x33 cm'. The factor "
        "is what to multiply the batter by to fill the new pan to the same depth."
    ),
    annotations={"readOnlyHint": True, "idempotentHint": True},
)
def pan_scale(
    from_pan: Annotated[str, Field(description="The recipe's pan, e.g. '20 cm round'")],
    to_pan: Annotated[str, Field(description="The user's pan, e.g. '23x33 cm'")],
) -> dict:
    return run(lambda: kitchen.pan_scale(from_pan, to_pan))


@mcp.tool(
    description=(
        "Baker's percentages: every ingredient as a % of the total flour weight (flour = 100 %). "
        "Give all ingredients in grams."
    ),
    annotations={"readOnlyHint": True, "idempotentHint": True},
)
def bakers_percent(
    ingredients: Annotated[
        dict[str, float], Field(description="Ingredient name to grams, e.g. {'bread flour': 500, 'water': 350}")
    ],
) -> dict:
    return run(lambda: kitchen.bakers_percent(ingredients, KITCHEN, DECIMALS))


@mcp.tool(
    description="Turn a baker's-percentage formula into grams for a given flour weight.",
    annotations={"readOnlyHint": True, "idempotentHint": True},
)
def formula_from_percent(
    flour_g: Annotated[float, Field(gt=0, description="Total flour in grams, e.g. 1000")],
    percents: Annotated[
        dict[str, float], Field(description="Ingredient name to baker's %, e.g. {'water': 70, 'salt': 2}")
    ],
) -> dict:
    return run(lambda: kitchen.formula_from_percent(flour_g, percents, DECIMALS))


if __name__ == "__main__":
    url = urlparse(config["mcp"]["kitchen_lab_url"])
    mcp.run(transport="http", host=url.hostname, port=url.port, path=url.path)
