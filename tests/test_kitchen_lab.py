import importlib.util

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from psychef import units
from psychef.config import ROOT

DENSITIES = {"plain flour": (125.0, "test"), "sugar": (200.0, "test")}


def load_server():
    spec = importlib.util.spec_from_file_location("kitchen_lab", ROOT / "mcp_servers" / "kitchen_lab.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cups_to_ml():
    assert units.convert(2, "cup", "ml")["result"] == 473.2


def test_ounces_to_grams_with_alias():
    out = units.convert(8, "ounces", "g")
    assert (out["result"], out["from_unit"], out["method"]) == (226.8, "oz", "mass")


def test_round_trip_is_stable():
    grams = units.convert(1, "lb", "g", decimals=6)["result"]
    assert units.convert(grams, "g", "lb", decimals=6)["result"] == 1.0


def test_volume_to_mass_uses_density():
    out = units.convert(1, "cup", "g", "Plain Flour", DENSITIES)
    assert (out["result"], out["method"], out["density_source"]) == (125.0, "density", "test")


def test_mass_to_volume_uses_density():
    assert units.convert(200, "g", "cup", "sugar", DENSITIES)["result"] == 1.0


def test_volume_to_mass_without_ingredient_fails():
    with pytest.raises(units.ConversionError, match="name the ingredient"):
        units.convert(1, "cup", "g")


def test_unknown_density_fails():
    with pytest.raises(units.ConversionError, match="no density"):
        units.convert(1, "cup", "g", "unicorn dust", DENSITIES)


def test_unknown_unit_fails():
    with pytest.raises(units.ConversionError, match="unknown unit 'handful'"):
        units.convert(1, "handful", "g")


def test_zero_quantity_fails():
    with pytest.raises(units.ConversionError):
        units.convert(0, "g", "kg")


async def test_server_lists_and_calls_convert_over_mcp():
    server = load_server()
    async with Client(server.mcp) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
        assert set(tools["convert"].inputSchema["required"]) == {"quantity", "from_unit", "to_unit"}
        result = await client.call_tool("convert", {"quantity": 2, "from_unit": "cup", "to_unit": "ml"})
        assert result.data["result"] == 473.2


async def test_server_turns_bad_input_into_a_tool_error():
    server = load_server()
    async with Client(server.mcp) as client:
        with pytest.raises(ToolError, match="unknown unit"):
            await client.call_tool("convert", {"quantity": 1, "from_unit": "handful", "to_unit": "g"})
