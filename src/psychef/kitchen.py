import csv
import math
import re
from pathlib import Path

from psychef import units
from psychef.pantry import check_allergens, item_allergens, unsafe_for
from psychef.recipe import EU14
from psychef.validate import is_baking, match_terms, normalise

INCH_CM = 2.54
PAN = re.compile(r"^(\d+(?:\.\d+)?)\s*(?:x\s*(\d+(?:\.\d+)?)\s*)?(cm|in|inch|inches)\s*(round|square)?$")


class KitchenError(ValueError):
    pass


def split_list(text):
    return [part.strip() for part in (text or "").split(";") if part.strip()]


def ingredient_kind(ingredient, kitchen):
    if match_terms(ingredient.item, kitchen["leaveners"]):
        return "leavener"
    if match_terms(ingredient.item, kitchen["seasonings"]) or ingredient.unit in kitchen["seasoning_units"]:
        return "seasoning"
    return None


def scale_ingredient(ingredient, factor, kitchen, to_metric, decimals):
    kind = ingredient_kind(ingredient, kitchen)
    if ingredient.qty is None:
        return {"item": ingredient.item, "qty": None, "unit": ingredient.unit, "prep": ingredient.prep, "note": kind}
    qty, unit = ingredient.qty * factor, ingredient.unit
    if to_metric and unit in kitchen["metric_units"]:
        target = kitchen["metric_units"][unit]
        qty, unit = units.convert(qty, unit, target, decimals=6)["result"], target
    if unit in kitchen["whole_units"]:
        step = kitchen["whole_step"]
        # the small tolerance keeps 2.0000001 eggs at 2 instead of rounding up to 2.5
        rounded = math.ceil(qty / step - 1e-6) * step
        if abs(rounded - qty) > 1e-6:
            kind = "whole"
        qty = rounded
    return {"item": ingredient.item, "qty": round(qty, decimals), "unit": unit, "prep": ingredient.prep, "note": kind}


def scale_recipe(recipe, servings, allergens, terms, kitchen, to_metric=True, decimals=1):
    check_allergens(allergens)
    bad = unsafe_for(recipe, allergens, terms)
    if bad:
        raise KitchenError(f"{recipe.id} contains {', '.join(bad)}, which is in the allergy profile: not scaled")
    factor = servings / recipe.servings
    limit = kitchen["max_scale_factor"]
    if not 1 / limit <= factor <= limit:
        raise KitchenError(f"{recipe.servings} to {servings} servings is more than {limit}x: scale in smaller steps")
    ingredients = [scale_ingredient(i, factor, kitchen, to_metric, decimals) for i in recipe.ingredients]
    kinds = [row["note"] for row in ingredients if row["note"]]
    if factor != 1:
        kinds.append("time")
        if is_baking(recipe):
            kinds.append("baking")
    return {
        "recipe_id": recipe.id,
        "title": recipe.title,
        "servings_from": recipe.servings,
        "servings_to": servings,
        "factor": round(factor, 3),
        "ingredients": ingredients,
        "notes": {kind: kitchen["scale_notes"][kind] for kind in dict.fromkeys(kinds)},
        "allergens": sorted(set(recipe.allergens) | set(unsafe_for(recipe, EU14, terms))),
    }


def load_substitutions(path):
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    with open(path, encoding="utf-8", newline="") as f:
        for line_no, row in enumerate(csv.DictReader(f), start=2):
            tagged = split_list(row["allergens"])
            unknown = set(tagged) - set(EU14)
            if unknown:
                raise ValueError(f"{path.name} line {line_no}: {sorted(unknown)} not in the EU 14 keys")
            rows.append(
                {
                    "ingredient": normalise(row["ingredient"]),
                    "substitute": row["substitute"].strip(),
                    "ratio": row["ratio"].strip(),
                    "diet_ok": split_list(row["diet_ok"]),
                    "allergens": tagged,
                    "why": row["why"].strip(),
                    "source": row["source"].strip(),
                }
            )
    return rows


def substitute(ingredient, rows, allergens, terms, kitchen, diet=None):
    check_allergens(allergens)
    if not terms:
        # the term scan is half of the allergen check: without the table, answer nothing rather than half-checked
        raise KitchenError("the allergen table is missing: no substitutions until it is back")
    if diet and diet not in kitchen["substitution_diets"]:
        raise KitchenError(f"unknown diet '{diet}'; use one of {', '.join(kitchen['substitution_diets'])}")
    options = [row for row in rows if row["ingredient"] == normalise(ingredient)]
    if not options:
        raise KitchenError(f"no substitutions for '{ingredient}' in our table")
    safe, removed_for_allergens, removed_for_diet = [], 0, 0
    for row in options:
        # the curator's tag and the term scan both count: one missed tag must not reach the user
        found = set(row["allergens"]) | item_allergens(row["substitute"], terms)
        if found & set(allergens):
            removed_for_allergens += 1
        elif diet and diet not in row["diet_ok"]:
            removed_for_diet += 1
        else:
            keep = {key: row[key] for key in ("substitute", "ratio", "why", "source")}
            safe.append({**keep, "allergens": sorted(found)})
    return {
        "ingredient": ingredient,
        "diet": diet,
        "substitutes": safe,
        "removed_for_allergens": removed_for_allergens,
        "removed_for_diet": removed_for_diet,
    }


def brine_calc(percent, max_percent, water_ml=None, meat_g=None, decimals=1):
    if (water_ml is None) == (meat_g is None):
        raise KitchenError("give either water_ml (wet brine) or meat_g (dry brine), not both")
    if not 0 < percent <= max_percent:
        raise KitchenError(f"percent must be above 0 and at most {max_percent}")
    if water_ml is not None:
        # 1 ml of water weighs 1 g, so a 5 % brine is 50 g of salt per litre
        return {
            "method": "wet brine",
            "basis": "% of the water's weight",
            "water_ml": water_ml,
            "percent": percent,
            "salt_g": round(water_ml * percent / 100, decimals),
        }
    return {
        "method": "dry brine",
        "basis": "% of the meat's weight",
        "meat_g": meat_g,
        "percent": percent,
        "salt_g": round(meat_g * percent / 100, decimals),
    }


def to_celsius(temp, mode, kitchen):
    if mode == "c":
        return temp
    if mode == "f":
        return (temp - 32) * 5 / 9
    if mode == "fan_c":
        return temp + kitchen["fan_offset_c"]
    if mode == "gas":
        if temp not in kitchen["gas_marks"]:
            raise KitchenError(f"gas mark {temp:g} isn't on the chart; use 1 to 9")
        return kitchen["gas_marks"][int(temp)]
    raise KitchenError(f"unknown oven mode '{mode}'; use c, f, fan_c or gas")


def oven_convert(temp, from_mode, to_mode, kitchen):
    celsius = to_celsius(temp, from_mode, kitchen)
    if to_mode == "c":
        result = round(celsius)
    elif to_mode == "f":
        result = round(celsius * 9 / 5 + 32)
    elif to_mode == "fan_c":
        result = round(celsius - kitchen["fan_offset_c"])
    elif to_mode == "gas":
        result = min(kitchen["gas_marks"], key=lambda mark: abs(kitchen["gas_marks"][mark] - celsius))
    else:
        raise KitchenError(f"unknown oven mode '{to_mode}'; use c, f, fan_c or gas")
    return {
        "temp": temp,
        "from_mode": from_mode,
        "to_mode": to_mode,
        "result": result,
        "conventional_c": round(celsius),
    }


def yeast_convert(qty_g, from_type, to_type, kitchen, decimals=1):
    ratios = kitchen["yeast_per_fresh_g"]
    for kind in (from_type, to_type):
        if kind not in ratios:
            raise KitchenError(f"unknown yeast '{kind}'; use {', '.join(ratios)}")
    if qty_g <= 0:
        raise KitchenError("qty_g must be greater than 0")
    result = qty_g / ratios[from_type] * ratios[to_type]
    return {"qty_g": qty_g, "from_type": from_type, "to_type": to_type, "result_g": round(result, decimals)}


def pan_area(text):
    match = PAN.match(text.strip().lower().replace('"', " in").replace("×", "x"))
    if not match:
        raise KitchenError(f"can't read pan '{text}'; write e.g. '20 cm round', '8 in square' or '23x33 cm'")
    first, second, unit, shape = match.groups()
    scale = INCH_CM if unit != "cm" else 1.0
    a = float(first) * scale
    if second:
        return a * float(second) * scale
    if shape == "round":
        return math.pi * (a / 2) ** 2
    if shape == "square":
        return a * a
    raise KitchenError(f"say whether pan '{text}' is round or square")


def pan_scale(from_pan, to_pan):
    from_area, to_area = pan_area(from_pan), pan_area(to_pan)
    return {
        "from_pan": from_pan,
        "to_pan": to_pan,
        "from_area_cm2": round(from_area, 1),
        "to_area_cm2": round(to_area, 1),
        "factor": round(to_area / from_area, 2),
    }


def bakers_percent(ingredients, kitchen, decimals=1):
    flour_g = sum(grams for name, grams in ingredients.items() if match_terms(name, kitchen["flour_words"]))
    if flour_g <= 0:
        raise KitchenError("no flour in the list: baker's percentages are relative to the flour's weight")
    percents = {name: round(grams / flour_g * 100, decimals) for name, grams in ingredients.items()}
    return {"flour_g": flour_g, "percents": percents}


def formula_from_percent(flour_g, percents, decimals=1):
    if flour_g <= 0:
        raise KitchenError("flour_g must be greater than 0")
    return {"flour_g": flour_g, "grams": {name: round(flour_g * p / 100, decimals) for name, p in percents.items()}}
