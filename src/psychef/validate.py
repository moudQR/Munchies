import argparse
import csv
import json
import re
import sys
from pathlib import Path

from pydantic import ValidationError

from psychef.config import ROOT, load_config
from psychef.recipe import EU14, US_UNITS, Recipe

MEAT_AND_FISH = [
    "beef",
    "pork",
    "veal",
    "lamb",
    "mutton",
    "chicken",
    "turkey",
    "duck",
    "bacon",
    "ham",
    "sausage",
    "chorizo",
    "pancetta",
    "salami",
    "lard",
    "gelatine",
    "gelatin",
    "fish",
    "salmon",
    "tuna",
    "cod",
    "mackerel",
    "anchovy",
    "prawn",
    "shrimp",
    "crab",
    "lobster",
    "mussel",
    "clam",
    "oyster",
    "squid",
    "fish sauce",
    "oyster sauce",
    "worcestershire sauce",
    "chicken stock",
    "beef stock",
    "fish stock",
]
ANIMAL_PRODUCTS = [
    "butter",
    "egg",
    "honey",
    "milk",
    "cream",
    "cheese",
    "yoghurt",
    "yogurt",
    "ghee",
    "feta",
    "parmesan",
    "mozzarella",
    "ricotta",
    "mascarpone",
    "buttermilk",
    "whey",
    "mayonnaise",
]
NOT_ANIMAL = [
    "peanut butter",
    "almond butter",
    "cocoa butter",
    "butter beans",
    "coconut milk",
    "coconut cream",
    "oat milk",
    "soy milk",
    "soya milk",
    "almond milk",
    "rice milk",
    "cream of tartar",
    "eggplant",
]
GLUTEN = [
    "flour",
    "bread",
    "breadcrumbs",
    "pasta",
    "spaghetti",
    "penne",
    "macaroni",
    "lasagne",
    "noodles",
    "couscous",
    "semolina",
    "bulgur",
    "barley",
    "rye",
    "spelt",
    "wheat",
    "pastry",
    "soy sauce",
    "beer",
    "malt vinegar",
]
NOT_GLUTEN = [
    "rice flour",
    "almond flour",
    "coconut flour",
    "chickpea flour",
    "gram flour",
    "buckwheat flour",
    "corn flour",
    "potato flour",
    "rice noodles",
    "rice pasta",
    "buckwheat",
]

# tag, words that break it, look-alike words that don't, allergens that break it, label that excuses an ingredient
DIET_RULES = [
    ("vegetarian", MEAT_AND_FISH, [], {"fish", "crustaceans", "molluscs"}, "vegetarian"),
    (
        "vegan",
        MEAT_AND_FISH + ANIMAL_PRODUCTS,
        NOT_ANIMAL,
        {"fish", "crustaceans", "molluscs", "eggs", "milk"},
        "vegan",
    ),
    ("gluten_free", GLUTEN, NOT_GLUTEN, {"gluten"}, "gluten free"),
    ("dairy_free", [], [], {"milk"}, "dairy free"),
    ("nut_free", [], [], {"peanuts", "tree_nuts"}, "nut free"),
]


def match_terms(text, terms):
    text = text.lower()
    found = []
    for term in sorted(terms, key=lambda t: (-len(t), t)):
        pattern = r"\b" + re.escape(term) + r"(?:s|es)?\b"
        if re.search(pattern, text):
            found.append(term)
            # blank out the match so "butter" can't fire again inside "peanut butter"
            text = re.sub(pattern, " ", text)
    return found


def load_allergen_terms(path):
    path = Path(path)
    if not path.exists():
        return None
    terms = {}
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        # a wrong header would otherwise load zero terms without a word
        missing = {"allergen", "term"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path.name}: missing column(s) {sorted(missing)}; expected allergen,term,language,note")
        for line_no, row in enumerate(reader, start=2):
            term = (row.get("term") or "").strip().lower()
            allergen = (row.get("allergen") or "").strip()
            if not term:
                continue
            # an empty or "none" allergen marks a look-alike that is safe (cocoa butter, butter beans)
            if allergen in ("", "none"):
                terms.setdefault(term, set())
                continue
            if allergen not in EU14:
                raise ValueError(f"{path.name} line {line_no}: '{allergen}' is not one of the EU 14 keys")
            terms.setdefault(term, set()).add(allergen)
    return terms


def recipe_allergens(recipe, terms):
    found = {}
    for ingredient in recipe.ingredients:
        text = f"{ingredient.item} {ingredient.prep or ''}"
        for term in match_terms(text, terms):
            for allergen in terms[term]:
                found.setdefault(allergen, set()).add(ingredient.item)
    return found


def load_advisories(path):
    path = Path(path)
    if not path.exists():
        return {}
    advisories = {}
    with open(path, encoding="utf-8", newline="") as f:
        for line_no, row in enumerate(csv.DictReader(f), start=2):
            # an empty may_contain marks a safe look-alike ("wine vinegar" has no gluten note)
            may_contain = [key.strip() for key in row["may_contain"].split(";") if key.strip()]
            unknown = set(may_contain) - set(EU14)
            if unknown:
                raise ValueError(f"{path.name} line {line_no}: {sorted(unknown)} not in the EU 14 keys")
            advisories[row["term"].strip().lower()] = {"may_contain": may_contain, "message": row["message"].strip()}
    return advisories


def recipe_advisories(recipe, terms, advisories):
    notes = {}
    # advisory words compete with the allergen terms, so "red wine vinegar" eats the text before "vinegar" can match
    combined = {**{term: None for term in advisories}, **(terms or {})}
    for ingredient in recipe.ingredients:
        for term in match_terms(f"{ingredient.item} {ingredient.prep or ''}", combined):
            if term not in advisories:
                continue
            # a word can be both: "stock" is a hard celery flag and only a note for gluten
            extra = [key for key in advisories[term]["may_contain"] if key not in (terms or {}).get(term, ())]
            if extra:
                note = notes.setdefault(term, {**advisories[term], "may_contain": extra, "term": term, "items": []})
                note["items"].append(ingredient.item)
    return list(notes.values())


def diet_conflicts(recipe, computed=None):
    allergens = set(recipe.allergens) | set(computed or {})
    problems = []
    if recipe.diet.vegan and not recipe.diet.vegetarian:
        problems.append("diet.vegan is true but diet.vegetarian is false")
    for tag, words, look_alikes, bad_allergens, label in DIET_RULES:
        if not getattr(recipe.diet, tag):
            continue
        for ingredient in recipe.ingredients:
            item = ingredient.item.lower().replace("-", " ")
            if label in item:
                continue
            for term in match_terms(item, words + look_alikes):
                if term in words:
                    problems.append(f"diet.{tag} is true but ingredient '{ingredient.item}' contains '{term}'")
        clash = sorted(allergens & bad_allergens)
        if clash:
            problems.append(f"diet.{tag} is true but the recipe has allergen(s): {', '.join(clash)}")
    return problems


def check_recipe(recipe, terms):
    errors, warnings = [], []
    computed = None
    if terms is not None:
        computed = recipe_allergens(recipe, terms)
        tagged = set(recipe.allergens)
        for allergen in sorted(set(computed) - tagged):
            items = ", ".join(sorted(computed[allergen]))
            errors.append(f"allergen '{allergen}' found in ({items}) but missing from 'allergens'")
        for allergen in sorted(tagged - set(computed)):
            errors.append(f"'allergens' lists '{allergen}' but no ingredient maps to it (fix the tag or allergens.csv)")
    errors.extend(diet_conflicts(recipe, computed))
    t = recipe.time
    if t.total_min < t.prep_min + t.cook_min:
        warnings.append(f"time.total_min {t.total_min} is less than prep + cook ({t.prep_min + t.cook_min})")
    if not recipe.checked_by:
        warnings.append("checked_by is empty: a second teammate still has to check it")
    return errors, warnings


def format_error(error):
    where = ".".join(str(part) for part in error["loc"]) or "recipe"
    return f"{where}: {error['msg']}"


def load_recipes(folder):
    recipes, errors = [], {}
    for path in sorted(Path(folder).glob("r*.json")):
        try:
            recipe = Recipe.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except json.JSONDecodeError as e:
            errors[path.name] = [f"not valid JSON: {e}"]
            continue
        except ValidationError as e:
            errors[path.name] = [format_error(error) for error in e.errors()]
            continue
        if recipe.id != path.stem:
            errors[path.name] = [f"id '{recipe.id}' does not match the file name"]
            continue
        recipes.append(recipe)
    return recipes, errors


def duplicate_titles(recipes):
    seen, problems = {}, []
    for recipe in recipes:
        key = recipe.title.strip().lower()
        if key in seen:
            problems.append(f"{recipe.id} has the same title as {seen[key]}: '{recipe.title}'")
        seen.setdefault(key, recipe.id)
    return problems


def singular(word):
    if word.endswith("oes"):
        return word[:-2]
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def normalise(text):
    return " ".join(singular(word) for word in re.findall(r"[a-zà-ÿ]+", text.lower()))


def load_pantry_items(path):
    path = Path(path)
    if not path.exists():
        return None
    return [entry["item"] for entry in json.loads(path.read_text(encoding="utf-8"))]


def is_baking(recipe):
    for step in recipe.steps:
        text = re.sub(r"\bbaking (powder|soda|paper|tray|sheet)s?\b", " ", step.lower())
        if re.search(r"\bbak(e|ed|es|ing)\b", text):
            return True
    return False


def uses_us_units(recipe):
    in_ingredients = any(ingredient.unit in US_UNITS for ingredient in recipe.ingredients)
    in_steps = any(re.search(r"°\s?F\b|\bfahrenheit\b", step, re.IGNORECASE) for step in recipe.steps)
    return in_ingredients or in_steps


def uses_pantry(recipe, pantry_items):
    terms = {normalise(item) for item in pantry_items}
    return any(match_terms(normalise(ingredient.item), terms) for ingredient in recipe.ingredients)


def check_quotas(recipes, quotas, pantry_items=None):
    def row(name, minimum, ids, note=""):
        return {
            "quota": name,
            "minimum": minimum,
            "actual": len(ids),
            "ok": len(ids) >= minimum,
            "ids": ids,
            "note": note,
        }

    cuisines = sorted({recipe.cuisine.strip().lower() for recipe in recipes})
    rows = [
        row("cuisines", quotas["min_cuisines"], cuisines),
        row("vegetarian", quotas["min_vegetarian"], [r.id for r in recipes if r.diet.vegetarian]),
        row("vegan", quotas["min_vegan"], [r.id for r in recipes if r.diet.vegan]),
        row("gluten-free", quotas["min_gluten_free"], [r.id for r in recipes if r.diet.gluten_free]),
        row("baking", quotas["min_baking"], [r.id for r in recipes if is_baking(r)], "steps say bake: check the ids"),
        row(
            f"quick (<= {quotas['quick_max_min']} min)",
            quotas["min_quick"],
            [r.id for r in recipes if r.time.total_min <= quotas["quick_max_min"]],
        ),
        row(
            f"long (>= {quotas['long_min_min']} min)",
            quotas["min_long"],
            [r.id for r in recipes if r.time.total_min >= quotas["long_min_min"]],
        ),
        row("US units", quotas["min_us_units"], [r.id for r in recipes if uses_us_units(r)]),
    ]
    if pantry_items is None:
        rows.append(
            {
                "quota": "uses pantry items",
                "minimum": quotas["min_using_pantry"],
                "actual": None,
                "ok": None,
                "ids": [],
                "note": "pantry.json not found",
            }
        )
    else:
        rows.append(
            row(
                "uses pantry items", quotas["min_using_pantry"], [r.id for r in recipes if uses_pantry(r, pantry_items)]
            )
        )
    rows.append(
        {
            "quota": "near-duplicate pairs",
            "minimum": quotas["min_near_duplicate_pairs"],
            "actual": None,
            "ok": None,
            "ids": [],
            "note": "check by hand in data/CURATION_LOG.md",
        }
    )
    return rows


def print_quotas(rows, count, target):
    print(f"\nQuotas ({count} of {target} recipes; quotas are warnings until the corpus is complete)")
    for r in rows:
        status = "--" if r["ok"] is None else ("ok" if r["ok"] else "LOW")
        actual = "?" if r["actual"] is None else r["actual"]
        note = f"  [{r['note']}]" if r["note"] else ""
        print(f"  {status:4} {r['quota']:22} {actual!s:>3} / {r['minimum']}{note}")
        if r["quota"] == "baking" and r["ids"]:
            print(f"       counted: {', '.join(r['ids'])}")


def main(argv=None):
    sys.stdout.reconfigure(errors="replace")
    config = load_config()
    parser = argparse.ArgumentParser(description="Check the recipe corpus against docs/DATA_SPEC.md.")
    parser.add_argument("folder", nargs="?", default=ROOT / config["paths"]["recipes"])
    parser.add_argument("--allergens", default=ROOT / config["paths"]["allergens"])
    parser.add_argument("--pantry", default=ROOT / config["paths"]["pantry"])
    parser.add_argument("--advisories", default=ROOT / config["paths"]["allergen_advisories"])
    parser.add_argument("--quotas", action="store_true", help="also print the diversity quotas")
    args = parser.parse_args(argv)

    recipes, errors = load_recipes(args.folder)
    if not recipes and not errors:
        print(f"No r*.json files in {args.folder}")
        return 1
    terms = load_allergen_terms(args.allergens)
    if terms is None:
        print(f"! {args.allergens} not found: allergens are NOT recomputed, only the tags are checked")

    warnings = {}
    for recipe in recipes:
        recipe_errors, recipe_warnings = check_recipe(recipe, terms)
        if recipe_errors:
            errors[f"{recipe.id}.json"] = recipe_errors
        if recipe_warnings:
            warnings[f"{recipe.id}.json"] = recipe_warnings
    corpus_errors = duplicate_titles(recipes)
    advisories = load_advisories(args.advisories)
    notes = {f"{r.id}.json": recipe_advisories(r, terms, advisories) for r in recipes}

    for name in sorted(set(errors) | set(warnings) | {n for n, v in notes.items() if v}):
        print(f"\n{name}")
        for message in errors.get(name, []):
            print(f"  ERROR   {message}")
        for message in warnings.get(name, []):
            print(f"  warning {message}")
        for note in notes.get(name, []):
            print(f"  note    may contain {', '.join(note['may_contain'])} ({', '.join(note['items'])})")
    for message in corpus_errors:
        print(f"\nERROR   {message}")

    if args.quotas:
        rows = check_quotas(recipes, config["corpus"], load_pantry_items(args.pantry))
        print_quotas(rows, len(recipes), config["corpus"]["target_recipes"])

    files = len(list(Path(args.folder).glob("r*.json")))
    print(f"\n{files} files, {len(errors)} with errors, {len(warnings)} with warnings")
    return 1 if errors or corpus_errors else 0


if __name__ == "__main__":
    sys.exit(main())
