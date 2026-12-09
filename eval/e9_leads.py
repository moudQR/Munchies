import argparse
import asyncio
import json
import statistics
import time
import uuid
from pathlib import Path

from langchain_core.callbacks import UsageMetadataCallbackHandler
from langgraph.checkpoint.memory import InMemorySaver

from eval.judge import METRICS, make_judge, score_sample
from psychef.config import ROOT, config_hash, load_config
from psychef.graph import build_graph, run_graph
from psychef.llm import is_local


def load_queries(paths):
    rows = []
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def contexts_of(state):
    # EVAL_SPEC §3: exactly what the specialists saw, evidence after top-k plus every tool result that worked
    texts = [item["text"] for item in state.get("evidence", [])]
    texts += [f"{e['server']}/{e['name']}: {e['result']}" for e in state.get("tool_events", []) if e["ok"]]
    return texts


async def ask(graph, query, lead):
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
        "contexts": contexts_of(state),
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
        if all(row.get(name) is not None for name in METRICS):
            continue
        # an empty context has nothing to judge; Ragas would score it 0 and hide that no specialist found anything
        if not row["contexts"]:
            row.update({name: None for name in METRICS})
            continue
        print(f"judging {row['lead']} {row['id']}")
        row.update(
            await score_sample(metrics, row["question"], row["answer"], row["contexts"], row["reference"], settings)
        )


def mean(values):
    values = [value for value in values if value is not None]
    return round(statistics.mean(values), 3) if values else None


def summarise(rows):
    summary = {}
    for lead in dict.fromkeys(row["lead"] for row in rows):
        mine = [row for row in rows if row["lead"] == lead]
        summary[lead] = {
            "queries": len(mine),
            "route_exact": mean([row["route_exact"] for row in mine]),
            "gold_found": mean([row["gold_found"] for row in mine]),
            **{name: mean([row.get(name) for row in mine]) for name in METRICS},
            "judged": sum(row.get("faithfulness") is not None for row in mine),
            "mean_answer_words": mean([row["answer_words"] for row in mine]),
            "mean_tokens": mean([row["tokens"] for row in mine]),
            "mean_seconds": mean([row["seconds"] for row in mine]),
        }
    return summary


def markdown(summary, meta):
    keys = ["queries", "route_exact", "gold_found", *METRICS, "judged", "mean_answer_words", "mean_tokens"]
    keys.append("mean_seconds")
    lines = [f"# {meta['label']}", "", json.dumps(meta), "", "| lead | " + " | ".join(keys) + " |"]
    lines.append("|---" * (len(keys) + 1) + "|")
    for lead, values in summary.items():
        lines.append(f"| {lead} | " + " | ".join(str(values[key]) for key in keys) + " |")
    return "\n".join(lines) + "\n"


def save(run, meta, rows):
    summary = summarise(rows)
    (run / "results.json").write_text(
        json.dumps({"meta": meta, "summary": summary, "rows": rows}, indent=2), encoding="utf-8"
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
        await score(saved["rows"], settings)
        save(run, {**saved["meta"], "judge": settings["judge"]["model"]}, saved["rows"])
        return
    if not args.queries:
        parser.error("give the query files, or --score with a run folder")
    if not is_local(settings):
        raise SystemExit("E9 runs the local models: use ollama on 127.0.0.1 in config.local.yaml")
    queries = load_queries(args.queries)
    graph = build_graph(settings, checkpointer=InMemorySaver())
    rows = []
    for lead in args.leads:
        for query in queries:
            print(f"{lead} {query['id']}")
            rows.append(await ask(graph, query, lead))
    meta = {
        "label": args.label,
        "config_hash": config_hash(settings),
        "model_server": settings["runtime"]["model_server"],
        "models": {lead: settings["models"][f"lead_{lead}"] for lead in args.leads},
        "files": args.queries,
        "judge": None,
    }
    run = ROOT / settings["paths"]["eval_runs"] / f"{time.strftime('%Y%m%d_%H%M')}_{args.label}"
    # a second run in the same minute gets _2, _3, ... instead of overwriting the first
    base, number = run, 1
    while run.exists():
        number += 1
        run = base.with_name(f"{base.name}_{number}")
    run.mkdir(parents=True)
    if args.judge:
        await score(rows, settings)
        meta["judge"] = settings["judge"]["model"]
    save(run, meta, rows)


if __name__ == "__main__":
    asyncio.run(main())
