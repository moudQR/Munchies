import importlib.util

from psychef.config import ROOT
from psychef.retrieve import build_filters

spec = importlib.util.spec_from_file_location("e1_chunking", ROOT / "eval" / "e1_chunking.py")
e1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e1)


def keys(filters):
    return {f.key for f in filters.filters} if filters else set()


def test_allergen_filter_follows_the_configured_prefix():
    assert "allergen_peanuts" in keys(build_filters("menu_c2", [], ["peanuts"], None, "menu_"))
    assert "allergen_peanuts" not in keys(build_filters("recipes_c2", [], ["peanuts"], None, "menu_"))


def test_e1_counts_both_multi_chunk_tag_names():
    rows = [
        {
            "tags": ["multi_chunk"],
            "recipe_rank": 1,
            "section_rank": 1,
            "all_sections_in_top_k": True,
            "context_tokens": 1,
        },
        {
            "tags": ["fragmentation"],
            "recipe_rank": 1,
            "section_rank": 1,
            "all_sections_in_top_k": False,
            "context_tokens": 1,
        },
    ]
    assert e1.summarise(rows, [1])["multi_chunk_all_sections"] == "1/2"
    assert e1.covers("Tip: rest the dough", "notes") and e1.covers("Tip: rest the dough", "tips")
