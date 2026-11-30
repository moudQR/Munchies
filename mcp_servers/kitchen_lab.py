from typing import Annotated
from urllib.parse import urlparse

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from psychef import units
from psychef.config import ROOT, load_config

config = load_config()
densities = units.load_densities(ROOT / config["paths"]["densities"])

mcp = FastMCP("kitchen-lab")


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
    try:
        return units.convert(quantity, from_unit, to_unit, ingredient, densities, config["mcp"]["round_decimals"])
    except units.ConversionError as e:
        # ToolError text goes back to the model as an error result instead of crashing the server
        raise ToolError(str(e)) from e


if __name__ == "__main__":
    url = urlparse(config["mcp"]["kitchen_lab_url"])
    mcp.run(transport="http", host=url.hostname, port=url.port, path=url.path)
