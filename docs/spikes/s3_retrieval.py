import argparse
import json
import platform
import time
from importlib.metadata import version
from pathlib import Path

from llama_index.embeddings.huggingface import HuggingFaceEmbedding

from psychef.config import ROOT, load_config
from psychef.ingest import build_index, c1_nodes, c2_nodes, open_index, profile_filters, recipe_metadata
from psychef.validate import load_allergen_terms, load_recipes

config = load_config()
OUT = Path(__file__).with_name("s3_results.json")

# spike-only questions on three recipes; not eval data and never used for tuning
QUERIES = [
    {"q": "How much flour goes into the thin pancakes?", "recipe": "r011", "section": "ingredients"},
    {"q": "pancakes without flour that are gluten-free", "recipe": "r012", "section": "overview"},
    {"q": "what do I need for banana pancakes", "recipe": "r012", "section": "ingredients"},
    {"q": "How long do the peanut butter cookies bake?", "recipe": "r015", "section": "steps"},
    {"q": "What can I serve the thin pancakes with?", "recipe": "r011", "section": "steps"},
]
FILTER_CHECKS = [
    {"profile": {"allergens": ["peanuts"]}, "q": "cookies"},
    {"profile": {"allergens": ["milk"]}, "q": "pancakes"},
    {"profile": {"allergens": ["eggs"]}, "q": "pancakes"},
    {"profile": {"diet": ["gluten_free"]}, "q": "pancakes"},
]


def ms_since(start):
    return round((time.perf_counter() - start) * 1000, 1)


def run_queries(index, top_k, strategy):
    retriever = index.as_retriever(similarity_top_k=top_k)
    rows, timings = [], []
    for query in QUERIES:
        start = time.perf_counter()
        hits = retriever.retrieve(query["q"])
        timings.append(ms_since(start))
        recipes = [h.node.metadata["recipe_id"] for h in hits]
        gold = [
            query["recipe"] == h.node.metadata["recipe_id"]
            and (strategy != "c2" or query["section"] == h.node.metadata["section"])
            for h in hits
        ]
        rows.append(
            {
                "q": query["q"],
                "gold": f"{query['recipe']}:{query['section']}",
                "top": [{"id": h.node.node_id, "score": round(h.score, 3)} for h in hits],
                "hit@1": gold[:1] == [True],
                "hit@3": any(gold[:3]),
                "recipe_hit@1": recipes[:1] == [query["recipe"]],
            }
        )
    return rows, sorted(timings)[len(timings) // 2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--recipes", default=ROOT / config["paths"]["recipes"])
    parser.add_argument("--ids", default="r011,r012,r015")
    args = parser.parse_args()
    retrieval = config["retrieval"]
    chroma = ROOT / config["paths"]["chroma"]

    recipes, errors = load_recipes(args.recipes)
    assert not errors, errors
    recipes = [r for r in recipes if r.id in args.ids.split(",")]
    terms = load_allergen_terms(ROOT / config["paths"]["allergens"])

    results = {
        "date": time.strftime("%Y-%m-%d %H:%M"),
        "machine": {"os": platform.platform(), "python": platform.python_version()},
        "packages": {
            p: version(p)
            for p in [
                "llama-index-core",
                "llama-index-vector-stores-chroma",
                "chromadb",
                "sentence-transformers",
                "torch",
            ]
        },
        "recipes": [r.id for r in recipes],
        "allergen_source": "recomputed + tag" if terms else "curator tag only",
        "embedder": retrieval["embedder"],
        "top_k": retrieval["top_k"],
    }
    start = time.perf_counter()
    embed = HuggingFaceEmbedding(model_name=retrieval["embedder"], device="cpu")
    results["embedder_load_ms"] = ms_since(start)
    tokenizer = embed._model.tokenizer

    steps = retrieval["c2_steps_per_node"]
    strategies = {
        "c2": [n for r in recipes for n in c2_nodes(r, recipe_metadata(r, terms), steps)],
        "c1_256": [
            n for r in recipes for n in c1_nodes(r, recipe_metadata(r, terms), 256, retrieval["c1_overlap"], steps)
        ],
    }
    results["strategies"] = {}
    for name, nodes in strategies.items():
        start = time.perf_counter()
        index = build_index(nodes, f"spike_s3_{name}", chroma, embed)
        build_ms = ms_since(start)
        tokens = [len(tokenizer.encode(n.get_content())) for n in nodes]
        rows, median_ms = run_queries(index, retrieval["top_k"], name)
        results["strategies"][name] = {
            "nodes": len(nodes),
            "build_ms": build_ms,
            "embedder_tokens_per_node": {
                "min": min(tokens),
                "mean": round(sum(tokens) / len(tokens)),
                "max": max(tokens),
            },
            "hit@1": sum(r["hit@1"] for r in rows),
            "hit@3": sum(r["hit@3"] for r in rows),
            "queries": len(rows),
            "median_query_ms": median_ms,
            "rows": rows,
        }
        if name == "c2":
            results["c2_example_node"] = {
                "id": nodes[1].node_id,
                "text": nodes[1].get_content(),
                "metadata": nodes[1].metadata,
            }

    index = open_index("spike_s3_c2", chroma, embed)
    results["filters"] = []
    for check in FILTER_CHECKS:
        profile = check["profile"]
        filters = profile_filters(profile.get("allergens", ()), profile.get("diet", ()))
        hits = index.as_retriever(similarity_top_k=10, filters=filters).retrieve(check["q"])
        results["filters"].append({**check, "recipes_returned": sorted({h.node.metadata["recipe_id"] for h in hits})})

    reopened = open_index("spike_s3_c2", chroma, embed).as_retriever(similarity_top_k=3).retrieve(QUERIES[0]["q"])
    first = results["strategies"]["c2"]["rows"][0]["top"]
    results["persisted_same_top3"] = [h.node.node_id for h in reopened] == [t["id"] for t in first[:3]]

    OUT.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in results.items() if k != "strategies"}, indent=2, ensure_ascii=False))
    for name, s in results["strategies"].items():
        print(name, {k: v for k, v in s.items() if k != "rows"})


if __name__ == "__main__":
    main()
