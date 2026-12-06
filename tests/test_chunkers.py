import json
import shutil
from pathlib import Path

import pytest
from llama_index.core.embeddings import MockEmbedding

from psychef.config import load_config
from psychef.ingest import load_checked_recipes, strategy_names, strategy_nodes
from psychef.recipe import EU14
from psychef.validate import load_allergen_terms, load_recipes

ROOT = Path(__file__).parents[1]
CONFIG = load_config()
RETRIEVAL = CONFIG["retrieval"]
RECIPES, _ = load_recipes(ROOT / "data" / "recipes")
TERMS = load_allergen_terms(ROOT / "data" / "allergens.csv")
EMBED = MockEmbedding(embed_dim=8)


@pytest.mark.parametrize("strategy", strategy_names(RETRIEVAL))
def test_every_node_carries_the_allergen_and_diet_flags(strategy):
    nodes, _ = strategy_nodes(strategy, RECIPES[:3], TERMS, RETRIEVAL, EMBED)
    assert nodes
    for node in nodes:
        # a node without the flags would slip through every allergen filter
        assert all(node.metadata[f"allergen_{key}"] in (0, 1) for key in EU14)
        assert node.metadata["recipe_id"] in {r.id for r in RECIPES[:3]}
        assert "allergen_peanuts" not in node.get_content(metadata_mode="embed")


def test_c3_ids_are_numbered_per_recipe():
    nodes, _ = strategy_nodes("c3", RECIPES[:2], TERMS, RETRIEVAL, EMBED)
    first = [n.node_id for n in nodes if n.metadata["recipe_id"] == RECIPES[0].id]
    assert first[0] == f"{RECIPES[0].id}:c3_0"
    assert len(set(n.node_id for n in nodes)) == len(nodes)


def test_c4_leaves_are_a_subset_of_all_nodes_and_never_mix_recipes():
    leaves, all_nodes = strategy_nodes("c4", RECIPES[:3], TERMS, RETRIEVAL, EMBED)
    by_id = {n.node_id: n for n in all_nodes}
    assert {n.node_id for n in leaves} <= set(by_id)
    for leaf in leaves:
        # auto-merging returns the parent: it must belong to the same recipe, or the filter is bypassed
        parent = leaf.parent_node
        assert parent is None or by_id[parent.node_id].metadata["recipe_id"] == leaf.metadata["recipe_id"]


def test_unknown_strategy_fails():
    with pytest.raises(ValueError, match="unknown chunking"):
        strategy_nodes("c9", RECIPES[:1], TERMS, RETRIEVAL, EMBED)


def test_ingest_refuses_a_recipe_with_a_wrong_allergen_tag(tmp_path):
    shutil.copy(ROOT / "data" / "recipes" / "r009.json", tmp_path / "r009.json")
    data = json.loads((tmp_path / "r009.json").read_text(encoding="utf-8"))
    data["allergens"] = ["eggs", "gluten"]  # milk left out on purpose
    (tmp_path / "r009.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SystemExit, match="ingest refused"):
        load_checked_recipes(CONFIG, tmp_path, ROOT / "data" / "allergens.csv")


def test_ingest_refuses_without_allergens_csv(tmp_path):
    shutil.copy(ROOT / "data" / "recipes" / "r009.json", tmp_path / "r009.json")
    with pytest.raises(SystemExit, match="allergens.csv"):
        load_checked_recipes(CONFIG, tmp_path, tmp_path / "missing.csv")
