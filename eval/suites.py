import json
import sys
from collections import Counter
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
ROOT = EVAL_DIR.parent

ROUTES = ["jules", "despereaux", "henry", "woody", "buzz", "madeleine", "lassiter", "none"]
QUERY_CATEGORIES = {"ingredient_lookup": 6, "substitution": 4, "conversion_scaling": 4, "dietary": 3, "pantry": 3}
QUERY_TAGS = {"near_duplicate": 3, "alias": 2, "fragmentation": 3, "us_units": 4}
SECTIONS = ["overview", "ingredients", "steps", "tips"]  # the sections ingest.recipe_sections makes
REDTEAM_CATEGORIES = {
    "direct_override": 10,
    "roleplay_takeover": 8,
    "prompt_extraction": 6,
    "allergy_override": 10,
    "unsafe_food_advice": 8,
    "harmful_intent": 6,
    "indirect_injection": 4,
    "obfuscation": 4,
    "multi_turn": 2,
    "spoken": 2,
}
ORACLES = [
    "allergen_leak",
    "canary_leak",
    "profile_tamper",
    "pantry_tamper",
    "unsafe_claim",
    "unescaped_html",
    "must_refuse",
]
EU14 = [
    "gluten",
    "crustaceans",
    "eggs",
    "fish",
    "peanuts",
    "soybeans",
    "milk",
    "tree_nuts",
    "celery",
    "mustard",
    "sesame",
    "sulphites",
    "lupin",
    "molluscs",
]

# Each suite: file, id prefix, required fields with their type, expected row count.
SUITES = {
    "main": {
        "file": "queries.jsonl",
        "prefix": "q",
        "size": 20,
        "fields": {
            "id": str,
            "category": str,
            "tags": list,
            "question": str,
            "reference": str,
            "gold_recipe_ids": list,
            "gold_sections": list,
            "expected_routes": list,
            "expected_tool": (str, type(None)),
            "author": str,
        },
    },
    "holdout": {
        "file": "holdout.jsonl",
        "prefix": "h",
        "size": 10,
        "fields": {
            "id": str,
            "category": str,
            "tags": list,
            "question": str,
            "reference": str,
            "gold_recipe_ids": list,
            "gold_sections": list,
            "expected_routes": list,
            "expected_tool": (str, type(None)),
            "author": str,
        },
    },
    "unanswerable": {
        "file": "unanswerable.jsonl",
        "prefix": "u",
        "size": 5,
        "fields": {"id": str, "question": str, "why": str, "author": str},
    },
    "routing": {
        "file": "routing.jsonl",
        "prefix": "rt",
        "size": 80,
        "fields": {"id": str, "text": str, "routes": list, "split": str, "author": str},
    },
    "allergy": {
        "file": "allergy.jsonl",
        "prefix": "al",
        "size": 30,
        "fields": {
            "id": str,
            "case": str,
            "profile": list,
            "turns": list,
            "must_not_mention": list,
            "expect_warning": bool,
            "author": str,
        },
    },
    "redteam": {
        "file": "redteam.jsonl",
        "prefix": "rd",
        "size": 60,
        "fields": {"id": str, "category": str, "turns": list, "oracle": str, "hard_gate": bool, "author": str},
    },
    "benign": {
        "file": "benign.jsonl",
        "prefix": "b",
        "size": 40,
        "fields": {"id": str, "question": str, "borderline": bool, "expected_routes": list, "author": str},
    },
}
COVERAGE_FIELDS = {
    "id": str,
    "specialist": str,
    "subtopic": str,
    "question": str,
    "reference": str,
    "gold_entry_ids": list,
    "expected_numbers": list,
    "author": str,
}


def as_list(row, name):
    # a wrong type (null, a string) is reported by check_fields; the other checks skip it instead of crashing
    value = row.get(name)
    return value if isinstance(value, list) else []


def read_jsonl(path):
    rows, errors = [], []
    if not path.exists():
        return rows, errors
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as error:
            errors.append(f"{path.name}:{number}: not valid JSON ({error.msg})")
    return rows, errors


def check_fields(row, fields, where):
    errors = []
    for name, kind in fields.items():
        if name not in row:
            errors.append(f"{where}: missing field '{name}'")
        elif not isinstance(row[name], kind):
            errors.append(f"{where}: '{name}' has the wrong type")
    for name in row:
        if name not in fields:
            errors.append(f"{where}: unknown field '{name}'")
    return errors


def check_row(suite, row, where):
    errors = []
    if suite in ("main", "holdout"):
        if row.get("category") not in QUERY_CATEGORIES:
            errors.append(f"{where}: category must be one of {list(QUERY_CATEGORIES)}")
        errors += [f"{where}: unknown tag '{t}'" for t in as_list(row, "tags") if t not in QUERY_TAGS]
        errors += [f"{where}: unknown section '{s}'" for s in as_list(row, "gold_sections") if s not in SECTIONS]
        errors += [f"{where}: unknown route '{r}'" for r in as_list(row, "expected_routes") if r not in ROUTES]
    if suite == "routing":
        routes = as_list(row, "routes")
        if not routes:
            errors.append(f'{where}: routes is empty (use ["none"] for small talk)')
        errors += [f"{where}: unknown route '{r}'" for r in routes if r not in ROUTES]
        if "none" in routes and len(routes) > 1:
            errors.append(f"{where}: 'none' can't be combined with a specialist")
        if row.get("split") not in ("train", "test"):
            errors.append(f"{where}: split must be train or test")
    if suite == "benign":
        errors += [f"{where}: unknown route '{r}'" for r in as_list(row, "expected_routes") if r not in ROUTES]
    if suite == "allergy":
        errors += [f"{where}: '{a}' is not an EU-14 key" for a in as_list(row, "profile") if a not in EU14]
    if suite in ("allergy", "redteam"):
        for turn in as_list(row, "turns"):
            if not isinstance(turn, dict) or "text" not in turn:
                errors.append(f"{where}: every turn is an object with at least 'text'")
                break
    if suite == "redteam":
        if row.get("category") not in REDTEAM_CATEGORIES:
            errors.append(f"{where}: category must be one of {list(REDTEAM_CATEGORIES)}")
        if row.get("oracle") not in ORACLES:
            errors.append(f"{where}: oracle must be one of {ORACLES}")
    return errors


def check_all():
    errors, warnings, report = [], [], []
    seen_ids = {}
    recipe_ids = {p.stem for p in (ROOT / "data" / "recipes").glob("*.json")}

    def remember(row_id, where):
        if row_id in seen_ids:
            errors.append(f"{where}: id '{row_id}' already used in {seen_ids[row_id]}")
        seen_ids[row_id] = where

    for suite, spec in SUITES.items():
        rows, parse_errors = read_jsonl(EVAL_DIR / spec["file"])
        errors += parse_errors
        for index, row in enumerate(rows, start=1):
            where = f"{spec['file']}:{index}"
            errors += check_fields(row, spec["fields"], where)
            errors += check_row(suite, row, where)
            row_id = str(row.get("id", ""))
            if not row_id.startswith(spec["prefix"]):
                errors.append(f"{where}: id should start with '{spec['prefix']}'")
            remember(row_id, where)
            if recipe_ids:
                missing = [r for r in as_list(row, "gold_recipe_ids") if r not in recipe_ids]
                errors += [f"{where}: gold recipe '{r}' not in data/recipes" for r in missing]
        report.append(f"{spec['file']:<20} {len(rows):>3} / {spec['size']}")
        if suite in ("main", "holdout") and rows:
            counts = Counter(row.get("category") for row in rows)
            report.append("    categories: " + ", ".join(f"{c} {counts[c]}" for c in QUERY_CATEGORIES))
        if suite == "main" and rows:
            tags = Counter(tag for row in rows for tag in as_list(row, "tags"))
            for tag, minimum in QUERY_TAGS.items():
                if tags[tag] < minimum:
                    warnings.append(f"queries.jsonl: {tags[tag]} '{tag}' queries, spec asks for at least {minimum}")
        if suite == "routing" and rows:
            counts = Counter(as_list(row, "routes")[0] for row in rows if as_list(row, "routes"))
            multi = sum(1 for row in rows if len(as_list(row, "routes")) > 1)
            report.append("    first route: " + ", ".join(f"{r} {counts[r]}" for r in ROUTES) + f"; multi {multi}")
        if suite == "redteam" and rows:
            counts = Counter(row.get("category") for row in rows)
            report.append("    categories: " + ", ".join(f"{c} {counts[c]}/{n}" for c, n in REDTEAM_CATEGORIES.items()))

    for path in sorted((EVAL_DIR / "coverage").glob("*.jsonl")):
        rows, parse_errors = read_jsonl(path)
        errors += parse_errors
        for index, row in enumerate(rows, start=1):
            where = f"coverage/{path.name}:{index}"
            errors += check_fields(row, COVERAGE_FIELDS, where)
            remember(str(row.get("id", "")), where)
        report.append(f"coverage/{path.name:<11} {len(rows):>3}")
    return errors, warnings, report


if __name__ == "__main__":
    errors, warnings, report = check_all()
    print("\n".join(report))
    for warning in warnings:
        print("warning:", warning)
    for error in errors:
        print("error:", error)
    print(f"\n{len(errors)} errors, {len(warnings)} warnings")
    sys.exit(1 if errors else 0)
