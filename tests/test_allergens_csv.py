from pathlib import Path

import pytest

from psychef.recipe import EU14
from psychef.validate import load_allergen_terms, match_terms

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
    ],
)
def test_known_gaps_are_covered(text, expected):
    assert allergens_in(text) == expected


@pytest.mark.parametrize("text", ["rice flour", "coconut milk", "cocoa butter", "butter beans", "nutmeg"])
def test_look_alikes_are_safe(text):
    assert allergens_in(text) == set()
