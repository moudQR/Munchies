import json
import os
from datetime import date, timedelta
from pathlib import Path

from psychef import units
from psychef.recipe import EU14, UNITS, Diet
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
    write_json(state_path, items)


def write_json(path, data):
    # write a temp file next to it, then swap: a crash mid-write leaves the old file, never half a file
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, path)


def load_writes(path):
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else {}


def remember_write(writes, write_id, change, result, keep):
    writes[write_id] = {"change": change, "result": result}
    for old in list(writes)[:-keep]:
        del writes[old]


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


def pantry_match(ingredient_name, items, aliases=None, allergens=(), terms=None, excluded=()):
    # exact name or an explicit alias only: substrings let "peanut butter" cover "butter"
    wanted = normalise(ingredient_name)
    accepted = [wanted] + [normalise(a) for a in (aliases or {}).get(wanted, [])]
    for name in accepted:
        for item in items:
            if normalise(item["item"]) != name or item_allergens(item["item"], terms) & set(allergens):
                continue
            if not mentions(item["item"], excluded):
                return item
    return None


def mentions(name, words):
    # broad on purpose: an excluded "banana" also skips "banana chips" and "bananas"
    name = normalise(name)
    return any(normalise(w).rstrip("s") in name for w in words if normalise(w))


def item_allergens(name, terms):
    if not terms:
        return set()
    return {allergen for term in match_terms(name, terms) for allergen in terms[term]}


def is_staple(ingredient, staples):
    return ingredient.unit == "to_taste" or normalise(ingredient.item) in {normalise(s) for s in staples}


def needed_amounts(recipe, staples, factor, groups=None):
    # one entry per ingredient and unit family: 750 ml and 0.75 l of milk become one 1500 ml need
    groups = {} if groups is None else groups
    for ingredient in recipe.ingredients:
        if is_staple(ingredient, staples):
            continue
        entries = groups.setdefault(normalise(ingredient.item), [])
        qty = ingredient.qty * factor
        for entry in entries:
            same = amount_in(qty, ingredient.unit, entry["unit"])
            if same is not None:
                entry["qty"] += same
                break
        else:
            entries.append({"item": ingredient.item, "qty": qty, "unit": ingredient.unit})
    return groups


def compare_with_stock(groups, items, aliases, allergens, terms, excluded=()):
    # each stock item is used up once across all its unit groups, so two groups can't both count the same litre
    rows = []
    for entries in groups.values():
        stock = pantry_match(entries[0]["item"], items, aliases, allergens, terms, excluded)
        left = stock["qty"] if stock else 0
        for entry in entries:
            row = {**entry, "have": 0.0, "status": "missing"}
            if stock and left > 1e-9:
                have = amount_in(left, stock["unit"], entry["unit"])
                if have is None:
                    row.update(status="check", note=f"pantry has {stock['qty']} {stock['unit']}: check by hand")
                else:
                    used = min(have, entry["qty"])
                    left -= amount_in(used, entry["unit"], stock["unit"]) if used > 0 else 0
                    row.update(have=used, status="ok" if entry["qty"] - used <= 1e-9 else "short")
            rows.append(row)
    return rows


def check_diets(diets):
    unknown = [d for d in diets if d not in Diet.model_fields]
    if unknown:
        raise PantryError(f"unknown diet(s) {unknown}; use {', '.join(Diet.model_fields)}")


def can_make(
    recipes, items, allergens, terms, staples, limit, aliases=None, diets=(), exclude_ids=(), exclude_ingredients=()
):
    # every filter runs before ranking and the limit, so a vegan dish in 6th place still gets offered
    check_allergens(allergens)
    check_diets(diets)
    ranked = []
    for recipe in recipes:
        if unsafe_for(recipe, allergens, terms) or recipe.id in exclude_ids:
            continue
        if not all(getattr(recipe.diet, d) for d in diets):
            continue
        if mentions(recipe.title, exclude_ingredients) or any(
            mentions(i.item, exclude_ingredients) for i in recipe.ingredients
        ):
            continue
        rows = compare_with_stock(
            needed_amounts(recipe, staples, 1), items, aliases, allergens, terms, exclude_ingredients
        )
        ranked.append(
            {
                "recipe_id": recipe.id,
                "title": recipe.title,
                "missing": sorted(r["item"] for r in rows if r["status"] == "missing"),
                "short": [
                    {"item": r["item"], "need": round(r["qty"], 1), "have": round(r["have"], 1), "unit": r["unit"]}
                    for r in rows
                    if r["status"] == "short"
                ],
                "check": sorted(r["item"] for r in rows if r["status"] == "check"),
                "have": sorted(r["item"] for r in rows if r["status"] == "ok"),
            }
        )
    ranked.sort(key=lambda r: (len(r["missing"]) + len(r["short"]), len(r["check"]), -len(r["have"]), r["recipe_id"]))
    return ranked[:limit]


def shopping_list(recipes_by_id, recipe_ids, servings, items, allergens, terms, staples, aliases=None):
    check_allergens(allergens)
    groups, refused = {}, []
    for recipe_id in recipe_ids:
        recipe = recipes_by_id.get(recipe_id)
        if recipe is None:
            raise PantryError(f"unknown recipe id '{recipe_id}'")
        bad = unsafe_for(recipe, allergens, terms)
        if bad:
            refused.append({"recipe_id": recipe_id, "title": recipe.title, "allergens": bad})
            continue
        needed_amounts(recipe, staples, (servings or recipe.servings) / recipe.servings, groups)
    to_buy = []
    for row in compare_with_stock(groups, items, aliases, allergens, terms):
        if row["status"] == "ok":
            continue
        qty = row["qty"] if row["status"] == "check" else row["qty"] - row["have"]
        to_buy.append({"item": row["item"], "qty": round(qty, 1), "unit": row["unit"], "note": row.get("note")})
    return {"items": sorted(to_buy, key=lambda e: e["item"]), "refused": refused, "servings": servings}
