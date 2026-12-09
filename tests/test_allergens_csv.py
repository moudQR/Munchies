from pathlib import Path
from types import SimpleNamespace

import pytest

from psychef.recipe import EU14
from psychef.validate import load_advisories, load_allergen_terms, match_terms, recipe_advisories

CSV = Path(__file__).parents[1] / "data" / "allergens.csv"
TERMS = load_allergen_terms(CSV)


def allergens_in(text):
    return set().union(*(TERMS[t] for t in match_terms(text, TERMS)))


def test_every_eu14_allergen_has_terms():
    covered = set().union(*TERMS.values())
    assert covered == set(EU14)


# each case was missed or wrong in the first version of the file (docs/reports/2026-12-04_allergen_data.md)
@pytest.mark.parametrize(
    "text, expected",
    [
        ("plain flour", {"gluten"}),
        ("feta", {"milk"}),
        ("parmesan", {"milk"}),
        ("red wine vinegar", {"sulphites"}),
        ("white wine", {"sulphites"}),
        ("peanut butter", {"peanuts"}),
        ("marzipan", {"tree_nuts"}),
        ("soy sauce", {"soybeans", "gluten"}),
        ("greek yogurt", {"milk"}),
        ("mixed nuts", {"tree_nuts"}),
        ("soy cream", {"soybeans"}),
        ("gnocchi", {"gluten"}),
        ("pastries", {"gluten"}),
        ("raisins", {"sulphites"}),
        ("soy yogurt", {"soybeans"}),
    ],
)
def test_known_gaps_are_covered(text, expected):
    assert allergens_in(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "rice flour",
        "coconut milk",
        "cocoa butter",
        "butter beans",
        "nutmeg",
        "corn tortilla",
        "coconut yogurt",
        "sunflower seed butter",
    ],
)
def test_look_alikes_are_safe(text):
    assert allergens_in(text) == set()


ADVISORIES = load_advisories(Path(__file__).parents[1] / "data" / "allergen_advisories.csv")


def notes_for(*items):
    recipe = SimpleNamespace(ingredients=[SimpleNamespace(item=item, prep=None) for item in items])
    return {note["term"]: note["may_contain"] for note in recipe_advisories(recipe, TERMS, ADVISORIES)}


def test_advisories_add_notes_without_touching_the_flags():
    assert notes_for("vinegar", "baking powder") == {"vinegar": ["gluten"], "baking powder": ["gluten"]}
    # malt vinegar is a hard gluten flag and wine vinegar a sulphite flag: no extra note
    assert notes_for("malt vinegar", "red wine vinegar", "apple cider vinegar") == {}
    assert allergens_in("vinegar") == set()


def test_every_advisory_key_is_an_eu14_key():
    for advisory in ADVISORIES.values():
        assert set(advisory["may_contain"]) <= set(EU14)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("vegetable stock", {"celery"}),
        ("beef stock cubes", {"celery"}),
        ("bouillon", {"celery"}),
        ("dark chocolate", {"milk"}),
        ("chocolate chips", {"milk"}),
        ("white chocolate", {"milk"}),
    ],
)
def test_likely_hidden_allergens_are_hard_flags(text, expected):
    assert allergens_in(text) == expected


def test_a_hard_flag_word_keeps_a_note_only_for_its_less_likely_allergens():
    assert notes_for("chicken stock", "dark chocolate") == {"stock": ["gluten"], "dark chocolate": ["soybeans"]}
    assert allergens_in("cocoa butter") == set() and allergens_in("cocoa powder") == set()


@pytest.mark.parametrize("text", ["fettuccine", "penne rigate", "tagliatelle", "macaroni", "orzo"])
def test_pasta_shapes_are_gluten(text):
    assert allergens_in(text) == {"gluten"}
