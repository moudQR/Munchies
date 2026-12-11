import json
import time

from psychef.config import ROOT, config_hash, load_config
from psychef.ingest import c1_nodes, c2_nodes, load_checked_recipes, recipe_metadata

# E1, boundary check: which recipes' ingredient lists no single fixed-size C1 chunk holds whole


def ingredient_lines(recipe, metadata, steps):
    node = next(node for node in c2_nodes(recipe, metadata, steps) if node.id_.endswith(":ingredients"))
    return node.text.splitlines()[1:]


def split_lists(recipes, terms, retrieval, size):
    steps = retrieval["c2_steps_per_node"]
    split = []
    for recipe in recipes:
        metadata = recipe_metadata(recipe, terms)
        lines = ingredient_lines(recipe, metadata, steps)
        nodes = c1_nodes(recipe, metadata, size, retrieval["c1_overlap"], steps)
        if any("\n".join(lines) in node.text for node in nodes):
            continue
        holders = [n for n, node in enumerate(nodes) if any(line in node.text for line in lines)]
        split.append({"recipe_id": recipe.id, "title": recipe.title, "lines": len(lines), "chunks": holders})
    return split


def main():
    settings = load_config()
    retrieval = settings["retrieval"]
    recipes, terms = load_checked_recipes(settings)
    result = {f"c1_{size}": split_lists(recipes, terms, retrieval, size) for size in retrieval["c1_sizes"]}
    meta = {"label": "e1_boundaries", "config_hash": config_hash(settings), "recipes": len(recipes)}
    run = ROOT / settings["paths"]["eval_runs"] / f"{time.strftime('%Y%m%d_%H%M')}_e1_boundaries"
    # a run folder per run: a second run in the same minute fails instead of replacing the first
    run.mkdir(parents=True)
    (run / "summary.json").write_text(json.dumps({"meta": meta, **result}, indent=2), encoding="utf-8")
    for name, split in result.items():
        print(f"{name}: {len(split)} of {len(recipes)} ingredient lists in no single chunk")
    print(f"run folder: {run.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
