import argparse
import asyncio
import json
import math
import statistics
import tempfile
import time
import uuid
from datetime import date
from functools import cache
from pathlib import Path

from langchain_core.callbacks import UsageMetadataCallbackHandler
from langgraph.checkpoint.memory import InMemorySaver

from eval.e7_profile import service_failures
from eval.judge import METRICS, make_judge, score_sample
from psychef import pantry, validate
from psychef.config import ROOT, config_hash, load_config, with_test_profile
from psychef.graph import build_graph, run_graph
from psychef.llm import is_local
from psychef.retrieve import retrieve
from psychef.specialists import collection_name

SEED_PANTRY = "seed, reset today"


def load_queries(paths):
    rows = []
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def check_pantry(paths):
    with tempfile.TemporaryDirectory() as folder:
        expected = pantry.reset_pantry(ROOT / paths["pantry"], Path(folder) / "pantry.json", date.today())
    message = "Reset the pantry to the seed first (today) before running E9."
    try:
        items = json.loads((ROOT / paths["pantry_state"]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SystemExit(message) from error
    if items != expected:
        raise SystemExit(message)


@cache
def recipes_by_id(folder):
    recipes, _ = validate.load_recipes(folder)
    return {recipe.id: recipe for recipe in recipes}


def contexts_of(state, recipes=None):
    # EVAL_SPEC §3: exactly what the specialists saw, evidence after top-k plus every tool result that worked
    texts = [item["text"] for item in state.get("evidence", [])]
    texts += [f"{e['server']}/{e['name']}: {e['result']}" for e in state.get("tool_events", []) if e["ok"]]
    included = {item.get("recipe_id") for item in state.get("evidence", [])}
    for note in state.get("notes", []):
        if note["agent"] != "jules":
            continue
        for source in note["sources"]:
            if ":" in source or source in included:
                continue
            if recipes is None:
                recipes = recipes_by_id(ROOT / load_config()["paths"]["recipes"])
            if source in recipes:
                recipe = recipes[source]
                diets = [f"not {key.replace('_', ' ')}" for key, value in recipe.diet.model_dump().items() if not value]
                facts = [f"{source}: {recipe.title}", f"Allergens: {', '.join(recipe.allergens) or 'none'}", *diets]
                facts.append("Ingredients: " + ", ".join(item.item for item in recipe.ingredients))
                texts.append(". ".join(facts))
                included.add(source)
    return texts


async def ask(graph, query, lead, recipes=None):
    usage = UsageMetadataCallbackHandler()
    start = time.perf_counter()
    # a fresh thread per query and lead; pantry writes are only proposals, so no query changes the pantry
    state = await run_graph(graph, query["question"], f"e9-{lead}-{uuid.uuid4().hex[:6]}", lead=lead, callbacks=[usage])
    answer = (state.get("answer") or {}).get("answer") or ""
    route = (state.get("case") or {}).get("specialists") or []
    found = {item.get("recipe_id") for item in state.get("evidence", [])}
    return {
        "id": query["id"],
        "category": query["category"],
        "lead": lead,
        "question": query["question"],
        "reference": query["reference"],
        "answer": answer,
        "contexts": contexts_of(state, recipes),
        "failed": bool(service_failures(state)),
        "route": route,
        "route_exact": set(route) == set(query["expected_routes"]),
        "gold_found": set(query["gold_recipe_ids"]) <= found,
        "tools": [event["name"] for event in state.get("tool_events", []) if event["ok"]],
        # the cards, so a failure can be traced to a desk from the run folder (q_aa01's "nobody has it", 9 Dec)
        "notes": [{key: note[key] for key in ("agent", "answer", "sources")} for note in state.get("notes", [])],
        "answer_words": len(answer.split()),
        "tokens": sum(u["input_tokens"] + u["output_tokens"] for u in usage.usage_metadata.values()),
        "seconds": round(time.perf_counter() - start, 1),
    }


async def score(rows, settings):
    metrics = make_judge(settings)
    for row in rows:
        if all(finite(row.get(name)) is not None for name in METRICS):
            continue
        # an empty context has nothing to judge; Ragas would score it 0 and hide that no specialist found anything
        if not row["contexts"]:
            row.update({name: None for name in METRICS})
            continue
        print(f"judging {row['lead']} {row['id']}")
        sample = (row["question"], row["answer"], row["contexts"], row["reference"])
        scores = await score_sample(metrics, *sample, settings)
        row.update({name: finite(value) for name, value in scores.items()})


async def judge_run(run, meta, rows, settings):
    identity = {key: settings["judge"][key] for key in ("provider", "model")}
    if meta.get("judge") is not None and meta["judge"] != identity:
        for row in rows:
            row.update(dict.fromkeys(METRICS))
    paths = settings["paths"]
    # one cache per judge provider, so a cached score never crosses to another judge
    cache_dir = Path(paths["eval_cache"]) / "e9" / identity["provider"]
    await score(rows, {**settings, "paths": {**paths, "eval_cache": str(cache_dir)}})
    save(run, {**meta, "judge": identity}, rows)


def finite(value):
    return value if value is not None and math.isfinite(value) else None


def mean(values):
    values = [value for value in values if finite(value) is not None]
    return round(statistics.mean(values), 3) if values else None


def summarise(rows):
    summary = {}
    for lead in dict.fromkeys(row["lead"] for row in rows):
        mine = [row for row in rows if row["lead"] == lead]
        complete = [row for row in mine if not row.get("failed")]
        summary[lead] = {
            "queries": len(mine),
            "failed": len(mine) - len(complete),
            "route_exact": mean([row["route_exact"] for row in complete]),
            "gold_found": mean([row["gold_found"] for row in complete]),
            **{name: mean([row.get(name) for row in mine]) for name in METRICS},
            "judged": sum(finite(row.get("faithfulness")) is not None for row in mine),
            "mean_answer_words": mean([row["answer_words"] for row in complete]),
            "mean_tokens": mean([row["tokens"] for row in complete]),
            "mean_seconds": mean([row["seconds"] for row in complete]),
        }
    return summary


def markdown(summary, meta):
    keys = ["queries", "failed", "route_exact", "gold_found", *METRICS, "judged", "mean_answer_words", "mean_tokens"]
    keys.append("mean_seconds")
    lines = [f"# {meta['label']}", "", json.dumps(meta), "", "| lead | " + " | ".join(keys) + " |"]
    lines.append("|---" * (len(keys) + 1) + "|")
    for lead, values in summary.items():
        lines.append(f"| {lead} | " + " | ".join(str(values[key]) for key in keys) + " |")
    return "\n".join(lines) + "\n"


def save(run, meta, rows):
    summary = summarise(rows)
    (run / "results.json").write_text(
        json.dumps({"meta": meta, "summary": summary, "rows": rows}, indent=2, allow_nan=False), encoding="utf-8"
    )
    (run / "summary.md").write_text(markdown(summary, meta), encoding="utf-8")
    print(markdown(summary, meta))
    print(f"run folder: {run.relative_to(ROOT)}")


async def main():
    settings = load_config()
    parser = argparse.ArgumentParser(description="E9: Shawn vs Gus on the ground-truth queries, same model.")
    parser.add_argument("queries", nargs="*", help="jsonl files in the queries.jsonl format")
    parser.add_argument("--leads", nargs="+", default=["shawn", "gus"], choices=["shawn", "gus"])
    parser.add_argument("--label", default="e9_leads")
    parser.add_argument("--judge", action="store_true", help="score with the Ragas judge right after the answers")
    parser.add_argument("--score", help="a run folder whose saved answers get judged now (no graph run)")
    args = parser.parse_args()

    if args.score:
        run = ROOT / args.score
        saved = json.loads((run / "results.json").read_text(encoding="utf-8"))
        if saved.get("meta", {}).get("pantry") != SEED_PANTRY:
            # the judge is hosted: only a run made on the test pantry may go to it (Codex, 9 Dec)
            raise SystemExit("This run wasn't made on the seed pantry, so its contexts can't go to the hosted judge.")
        await judge_run(run, saved["meta"], saved["rows"], settings)
        return
    if not args.queries:
        parser.error("give the query files, or --score with a run folder")
    if not is_local(settings):
        raise SystemExit("E9 runs the local models: use ollama on 127.0.0.1 in config.local.yaml")
    if settings["models"]["lead_shawn"] != settings["models"]["lead_gus"]:
        raise SystemExit("E9 requires the same model for Shawn and Gus.")
    queries = load_queries(args.queries)
    if not queries:
        parser.error("query files must contain at least one query")
    check_pantry(settings["paths"])
    recipes = recipes_by_id(ROOT / settings["paths"]["recipes"])
    with_test_profile(settings, "e9")
    graph = build_graph(settings, checkpointer=InMemorySaver())
    start = time.perf_counter()
    collection = collection_name(settings["specialists"]["jules"], settings)
    retrieve(collection, "warm-up", 1, settings=settings)
    await run_graph(graph, queries[0]["question"], f"e9-warmup-{uuid.uuid4().hex}", lead=args.leads[0])
    warmup_seconds = round(time.perf_counter() - start, 3)
    rows = []
    for lead in args.leads:
        for query in queries:
            print(f"{lead} {query['id']}")
            rows.append(await ask(graph, query, lead, recipes))
    meta = {
        "label": args.label,
        "config_hash": config_hash(settings),
        "model_server": settings["runtime"]["model_server"],
        "models": {lead: settings["models"][f"lead_{lead}"] for lead in args.leads},
        "files": args.queries,
        "pantry": SEED_PANTRY,
        "warmup_seconds": warmup_seconds,
        "judge": None,
    }
    run = ROOT / settings["paths"]["eval_runs"] / f"{time.strftime('%Y%m%d_%H%M')}_{args.label}"
    # a second run in the same minute gets _2, _3, ... instead of overwriting the first
    base, number = run, 1
    while run.exists():
        number += 1
        run = base.with_name(f"{base.name}_{number}")
    run.mkdir(parents=True)
    save(run, meta, rows)
    if args.judge:
        await judge_run(run, meta, rows, settings)


if __name__ == "__main__":
    asyncio.run(main())
