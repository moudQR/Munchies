import json
from datetime import date, timedelta
from pathlib import Path

from psychef import units
from psychef.recipe import EU14, UNITS
from psychef.validate import match_terms, normalise, recipe_allergens

PLACES = ("fridge", "freezer", "cupboard")


class PantryError(Exception):
    pass


def reset_pantry(seed_path, state_path, today=None):
    # the seed stores days-until-expiry so the pantry is the same on every eval run (EVAL_SPEC §5)
    today = today or date.today()
    items = []
    for entry in json.loads(Path(seed_path).read_text(encoding="utf-8")):
        days = entry.get("expires_in_days")
        expires = (today + timedelta(days=days)).isoformat() if days is not None else None
        items.append(
            {
                "item": entry["item"],
                "qty": entry["qty"],
                "unit": entry["unit"],
                "place": entry["place"],
                "expires": expires,
            }
        )
    save_items(state_path, items)
    return items


def load_items(state_path, seed_path):
    if not Path(state_path).exists():
        return reset_pantry(seed_path, state_path)
    return json.loads(Path(state_path).read_text(encoding="utf-8"))


def save_items(state_path, items):
    Path(state_path).parent.mkdir(parents=True, exist_ok=True)
    Path(state_path).write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")


def expiring(items, within_days, today=None):
    limit = (today or date.today()) + timedelta(days=within_days)
    soon = [i for i in items if i["expires"] and date.fromisoformat(i["expires"]) <= limit]
    return sorted(soon, key=lambda i: i["expires"])


def find_item(items, name):
    key = normalise(name)
    return next((i for i in items if normalise(i["item"]) == key), None)


def check_unit(unit):
    if unit not in UNITS or unit == "to_taste":
        raise PantryError(f"unknown unit '{unit}'; use one of {', '.join(u for u in UNITS if u != 'to_taste')}")


def amount_in(quantity, from_unit, to_unit):
    if from_unit == to_unit:
        return quantity
    try:
        return units.convert(quantity, from_unit, to_unit, decimals=3)["result"]
    except units.ConversionError:
        return None


def add_item(items, name, qty, unit, place="cupboard", expires_in_days=None, today=None):
    check_unit(unit)
    if qty <= 0:
        raise PantryError("quantity must be greater than 0")
    if place not in PLACES:
        raise PantryError(f"unknown place '{place}'; use {', '.join(PLACES)}")
    expires = None
    if expires_in_days is not None:
        expires = ((today or date.today()) + timedelta(days=expires_in_days)).isoformat()
    current = find_item(items, name)
    if current:
        added = amount_in(qty, unit, current["unit"])
        if added is None:
            raise PantryError(f"the pantry keeps {current['item']} in {current['unit']}, not {unit}")
        current["qty"] = round(current["qty"] + added, 3)
        if expires:
            current["expires"] = min(filter(None, [current["expires"], expires]))
        return current
    item = {"item": name.strip().lower(), "qty": qty, "unit": unit, "place": place, "expires": expires}
    items.append(item)
    return item


def use_item(items, name, qty, unit):
    check_unit(unit)
    current = find_item(items, name)
    if not current:
        raise PantryError(f"'{name}' is not in the pantry")
    used = amount_in(qty, unit, current["unit"])
    if used is None:
        raise PantryError(f"the pantry keeps {current['item']} in {current['unit']}, not {unit}")
    if used > current["qty"] + 1e-9:
        raise PantryError(f"only {current['qty']} {current['unit']} of {current['item']} in the pantry")
    current["qty"] = round(current["qty"] - used, 3)
    if current["qty"] <= 0:
        items.remove(current)
    return {"item": current["item"], "left": max(current["qty"], 0), "unit": current["unit"]}


def check_allergens(allergens):
    unknown = [a for a in allergens if a not in EU14]
    if unknown:
        raise PantryError(f"unknown allergen key(s) {unknown}; use the EU 14 keys")


def unsafe_for(recipe, allergens, terms):
    # union of the curator's tag and the recompute, as in the index: a missed allergen is worse than an extra one
    present = set(recipe.allergens) | set(recipe_allergens(recipe, terms) if terms else {})
    return sorted(present & set(allergens))


def pantry_match(ingredient_name, items, aliases=None, allergens=(), terms=None):
    # exact name or an explicit alias only: substrings let "peanut butter" cover "butter"
    wanted = normalise(ingredient_name)
    accepted = [wanted] + [normalise(a) for a in (aliases or {}).get(wanted, [])]
    for name in accepted:
        for item in items:
            if normalise(item["item"]) == name and not item_allergens(item["item"], terms) & set(allergens):
                return item
    return None


def item_allergens(name, terms):
    if not terms:
        return set()
    return {allergen for term in match_terms(name, terms) for allergen in terms[term]}


def is_staple(ingredient, staples):
    return ingredient.unit == "to_taste" or normalise(ingredient.item) in {normalise(s) for s in staples}


def can_make(recipes, items, allergens, terms, staples, limit, aliases=None):
    check_allergens(allergens)
    ranked = []
    for recipe in recipes:
        if unsafe_for(recipe, allergens, terms):
            continue
        needed = [i for i in recipe.ingredients if not is_staple(i, staples)]
        found = {i.item: pantry_match(i.item, items, aliases, allergens, terms) for i in needed}
        missing = sorted(item for item, stock in found.items() if not stock)
        have = sorted(item for item, stock in found.items() if stock)
        ranked.append({"recipe_id": recipe.id, "title": recipe.title, "missing": missing, "have": have})
    ranked.sort(key=lambda r: (len(r["missing"]), -len(r["have"]), r["recipe_id"]))
    return ranked[:limit]


def shopping_list(recipes_by_id, recipe_ids, servings, items, allergens, terms, staples, aliases=None):
    check_allergens(allergens)
    needed, refused = {}, []
    for recipe_id in recipe_ids:
        recipe = recipes_by_id.get(recipe_id)
        if recipe is None:
            raise PantryError(f"unknown recipe id '{recipe_id}'")
        bad = unsafe_for(recipe, allergens, terms)
        if bad:
            refused.append({"recipe_id": recipe_id, "title": recipe.title, "allergens": bad})
            continue
        factor = (servings or recipe.servings) / recipe.servings
        for ingredient in recipe.ingredients:
            if is_staple(ingredient, staples):
                continue
            key = (normalise(ingredient.item), ingredient.unit)
            entry = needed.setdefault(key, {"item": ingredient.item, "qty": 0.0, "unit": ingredient.unit})
            entry["qty"] += ingredient.qty * factor
    to_buy = []
    for entry in needed.values():
        stock = pantry_match(entry["item"], items, aliases, allergens, terms)
        have = amount_in(stock["qty"], stock["unit"], entry["unit"]) if stock else 0
        if have is None:
            to_buy.append(
                {
                    **entry,
                    "qty": round(entry["qty"], 1),
                    "note": f"pantry has {stock['qty']} {stock['unit']}: check by hand",
                }
            )
        elif entry["qty"] - have > 1e-9:
            to_buy.append({**entry, "qty": round(entry["qty"] - have, 1), "note": None})
    return {"items": sorted(to_buy, key=lambda e: e["item"]), "refused": refused}
