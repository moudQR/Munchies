import argparse
import json
import re
import time
from pathlib import Path

import chromadb

from psychef.config import ROOT, config_hash, load_config
from psychef.ingest import collection_for, strategy_names
from psychef.retrieve import embedder, retrieve

# a chunk "covers" a section when it holds that section's lines; works the same for C2 and the mixed chunks
SECTION_PATTERNS = {
    "overview": r"^Cuisine: ",
    "ingredients": r"^- ",
    "steps": r"^\d+\. ",
    "notes": r"^(Tip: |Instead of )",
}
# TEMPLATE.md names; the old E1 names still score the same
SECTION_ALIASES = {"tips": "notes"}
MULTI_TAGS = {"multi_chunk", "fragmentation"}


def covers(text, section):
    section = SECTION_ALIASES.get(section, section)
    return re.search(SECTION_PATTERNS[section], text, re.MULTILINE) is not None


def first_rank(hits, match):
    return next((rank for rank, hit in enumerate(hits, start=1) if match(hit)), None)


def score_query(query, hits, tokenizer):
    gold_ids, gold_sections = set(query["gold_recipe_ids"]), query["gold_sections"]
    recipe_rank = first_rank(hits, lambda h: h["recipe_id"] in gold_ids)
    section_rank = first_rank(
        hits, lambda h: h["recipe_id"] in gold_ids and any(covers(h["text"], s) for s in gold_sections)
    )
    gold_texts = [h["text"] for h in hits if h["recipe_id"] in gold_ids]
    return {
        "id": query["id"],
        "tags": query["tags"],
        "recipe_rank": recipe_rank,
        "section_rank": section_rank,
        "all_sections_in_top_k": all(any(covers(t, s) for t in gold_texts) for s in gold_sections),
        "context_tokens": sum(len(tokenizer.encode(h["text"], add_special_tokens=False)) for h in hits),
        "hits": [[h["recipe_id"], h["section"], h["score"]] for h in hits],
    }


def summarise(rows, k_values):
    n = len(rows)
    summary = {"queries": n}
    for level in ("recipe", "section"):
        ranks = [r[f"{level}_rank"] for r in rows]
        for k in k_values:
            summary[f"{level}_hit@{k}"] = round(sum(1 for x in ranks if x and x <= k) / n, 3)
        summary[f"{level}_mrr"] = round(sum(1 / x for x in ranks if x) / n, 3)
    multi = [r for r in rows if MULTI_TAGS & set(r["tags"])]
    summary["multi_chunk_all_sections"] = f"{sum(r['all_sections_in_top_k'] for r in multi)}/{len(multi)}"
    summary["mean_context_tokens"] = round(sum(r["context_tokens"] for r in rows) / n, 1)
    return summary


def load_queries(paths):
    queries = []
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                query = json.loads(line)
                # retrieval-only: conversion and pantry queries have no gold recipe
                if query.get("gold_recipe_ids") and query.get("gold_sections"):
                    queries.append(query)
    # queries.jsonl now holds the contrib questions too; passing both would count them twice
    seen = [q["id"] for q in queries]
    duplicates = sorted({i for i in seen if seen.count(i) > 1})
    if duplicates:
        raise ValueError(f"question ids in more than one file: {duplicates}")
    return queries


def markdown_table(summaries, k_values):
    columns = (
        [f"recipe_hit@{k}" for k in k_values]
        + ["recipe_mrr"]
        + [f"section_hit@{k}" for k in k_values]
        + ["section_mrr", "multi_chunk_all_sections", "mean_context_tokens", "nodes", "ms_per_query"]
    )
    lines = ["| strategy | " + " | ".join(columns) + " |", "|---" * (len(columns) + 1) + "|"]
    for name, summary in summaries.items():
        lines.append(f"| {name} | " + " | ".join(str(summary.get(c, "")) for c in columns) + " |")
    return "\n".join(lines)


def main():
    config = load_config()
    parser = argparse.ArgumentParser(description="E1: chunking strategies, retrieval only (no LLM).")
    parser.add_argument("queries", nargs="+", help="jsonl files in the eval query format")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--label", default="e1_chunking")
    parser.add_argument("--strategy", nargs="+", help="only these strategies, e.g. c2 for E2 (default: all)")
    parser.add_argument("--reranker", action="store_true", help="E6: turn the cross-encoder on for this run only")
    parser.add_argument("--reranker-mode", choices=["replace", "rrf", "gated"], help="E6b: how the re-ranker is used")
    args = parser.parse_args()
    if args.reranker:
        config["retrieval"]["reranker"] = True
    if args.reranker_mode:
        config["retrieval"]["reranker_mode"] = args.reranker_mode

    strategies = args.strategy or strategy_names(config["retrieval"])
    unknown = set(strategies) - set(strategy_names(config["retrieval"]))
    if unknown:
        parser.error(f"unknown strategy {sorted(unknown)}; known: {strategy_names(config['retrieval'])}")
    queries = load_queries(args.queries)
    k_values = sorted({k for k in (1, 3, 5, args.top_k) if k <= args.top_k})
    tokenizer = embedder()._model.tokenizer
    run = ROOT / config["paths"]["eval_runs"] / f"{time.strftime('%Y%m%d_%H%M')}_{args.label}"
    # two runs in the same minute would overwrite each other's results
    run.mkdir(parents=True, exist_ok=False)
    summaries, details = {}, {}
    chroma = chromadb.PersistentClient(path=str(ROOT / config["paths"]["chroma"]))
    for strategy in strategies:
        # loading the models is not part of a query's latency
        retrieve(collection_for(config, strategy), "warm-up", 1, settings=config)
        start = time.perf_counter()
        rows = [
            score_query(
                q, retrieve(collection_for(config, strategy), q["question"], args.top_k, settings=config), tokenizer
            )
            for q in queries
        ]
        summaries[strategy] = summarise(rows, k_values)
        summaries[strategy]["nodes"] = chroma.get_collection(collection_for(config, strategy)).count()
        summaries[strategy]["seconds"] = round(time.perf_counter() - start, 1)
        summaries[strategy]["ms_per_query"] = round(1000 * (time.perf_counter() - start) / len(queries))
        details[strategy] = rows
    meta = {
        "label": args.label,
        "config_hash": config_hash(config),
        "embedder": config["retrieval"]["embedder"],
        "reranker": config["retrieval"]["reranker_model"] if config["retrieval"]["reranker"] else None,
        "reranker_mode": config["retrieval"]["reranker_mode"] if config["retrieval"]["reranker"] else None,
        "top_k": args.top_k,
        "k_values": k_values,
        # fails for a file outside the repo: a run must be repeatable from git
        "query_files": [Path(p).resolve().relative_to(ROOT).as_posix() for p in args.queries],
        "query_ids": [q["id"] for q in queries],
    }
    (run / "results.json").write_text(
        json.dumps({"meta": meta, "summary": summaries, "details": details}, indent=2), encoding="utf-8"
    )
    table = markdown_table(summaries, k_values)
    (run / "summary.md").write_text(f"# {args.label}\n\n{json.dumps(meta)}\n\n{table}\n", encoding="utf-8")
    print(table)
    print(f"\nrun folder: {run.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
