import importlib.util

from psychef.config import ROOT, load_config
from psychef.ingest import load_checked_recipes

spec = importlib.util.spec_from_file_location("e1_boundaries", ROOT / "eval" / "e1_boundaries.py")
boundaries = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boundaries)


def test_c1_128_splits_the_prawn_linguine_list_and_c1_512_keeps_it_whole():
    settings = load_config()
    recipes, terms = load_checked_recipes(settings)
    linguine = [recipe for recipe in recipes if recipe.id == "r025"]
    split_128 = boundaries.split_lists(linguine, terms, settings["retrieval"], 128)
    assert [row["recipe_id"] for row in split_128] == ["r025"]
    assert split_128[0]["lines"] == 13 and split_128[0]["chunks"] == [0, 1]
    assert boundaries.split_lists(linguine, terms, settings["retrieval"], 512) == []
