import csv
from pathlib import Path

# US customary volumes, because DATA_SPEC keeps the source's US units
ML_PER_UNIT = {"ml": 1.0, "l": 1000.0, "tsp": 4.92892, "tbsp": 14.7868, "fl_oz": 29.5735, "cup": 236.588}
G_PER_UNIT = {"g": 1.0, "kg": 1000.0, "oz": 28.3495, "lb": 453.592}
UNIT_ALIASES = {
    "gram": "g",
    "grams": "g",
    "kilogram": "kg",
    "kilograms": "kg",
    "milliliter": "ml",
    "milliliters": "ml",
    "millilitre": "ml",
    "millilitres": "ml",
    "liter": "l",
    "liters": "l",
    "litre": "l",
    "litres": "l",
    "teaspoon": "tsp",
    "teaspoons": "tsp",
    "tablespoon": "tbsp",
    "tablespoons": "tbsp",
    "cups": "cup",
    "ounce": "oz",
    "ounces": "oz",
    "pound": "lb",
    "pounds": "lb",
    "lbs": "lb",
    "fl oz": "fl_oz",
    "fluid ounce": "fl_oz",
    "fluid ounces": "fl_oz",
}


class ConversionError(ValueError):
    pass


def canonical_unit(unit):
    unit = unit.strip().lower()
    unit = UNIT_ALIASES.get(unit, unit)
    if unit not in ML_PER_UNIT and unit not in G_PER_UNIT:
        known = ", ".join(sorted(ML_PER_UNIT) + sorted(G_PER_UNIT))
        raise ConversionError(f"unknown unit '{unit}'; known units: {known}")
    return unit


def load_densities(path):
    path = Path(path)
    if not path.exists():
        return {}
    with open(path, encoding="utf-8", newline="") as f:
        return {
            row["ingredient"].strip().lower(): (float(row["g_per_cup"]), row["source"]) for row in csv.DictReader(f)
        }


def convert(quantity, from_unit, to_unit, ingredient=None, densities=None, decimals=1):
    if quantity <= 0:
        raise ConversionError("quantity must be greater than 0")
    source, target = canonical_unit(from_unit), canonical_unit(to_unit)
    density_source = None
    if source in ML_PER_UNIT and target in ML_PER_UNIT:
        value, method = quantity * ML_PER_UNIT[source] / ML_PER_UNIT[target], "volume"
    elif source in G_PER_UNIT and target in G_PER_UNIT:
        value, method = quantity * G_PER_UNIT[source] / G_PER_UNIT[target], "mass"
    else:
        if not ingredient:
            raise ConversionError(f"{source} to {target} changes volume into mass: name the ingredient")
        key = ingredient.strip().lower()
        if key not in (densities or {}):
            raise ConversionError(f"no density for '{ingredient}': can't convert {source} to {target} without one")
        g_per_cup, density_source = densities[key]
        g_per_ml = g_per_cup / ML_PER_UNIT["cup"]
        if source in ML_PER_UNIT:
            value = quantity * ML_PER_UNIT[source] * g_per_ml / G_PER_UNIT[target]
        else:
            value = quantity * G_PER_UNIT[source] / g_per_ml / ML_PER_UNIT[target]
        method = "density"
    return {
        "quantity": quantity,
        "from_unit": source,
        "to_unit": target,
        "ingredient": ingredient,
        "result": round(value, decimals),
        "method": method,
        "density_source": density_source,
    }
