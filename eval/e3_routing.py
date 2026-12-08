import argparse
import asyncio
import json
import time
from pathlib import Path

from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.messages import HumanMessage

from psychef import leads, router
from psychef.config import ROOT, config_hash, load_config
from psychef.llm import ask_json, make_model
from psychef.state import SPECIALISTS

ROUTES = [*SPECIALISTS, "none"]
K_GRID = [1, 3, 5, 7]
SHARE_GRID = [0.2, 0.3, 0.4, 0.5, 0.6]
CONFIDENCE_GRID = [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.01]
EMPTY_PROFILE = {"allergies": [], "intolerances": [], "diets": [], "dislikes": [], "guests": []}


def load_utterances(paths):
    rows = []
    for path in paths:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def exact(gold, predicted):
    return set(gold) == set(predicted)


def leave_one_out(vectors, routes, k, min_share, limit):
    predicted = []
    for i in range(len(routes)):
        others = [j for j in range(len(routes)) if j != i]
        shares = router.votes(vectors[i], vectors[others], [routes[j] for j in others], k)
        predicted.append(router.pick(shares, min_share, limit))
    return predicted


def tune_embedding(vectors, routes, limit):
    best = None
    for k in K_GRID:
        for min_share in SHARE_GRID:
            predicted = leave_one_out(vectors, routes, k, min_share, limit)
            accuracy = sum(exact(gold, chosen) for gold, (chosen, _) in zip(routes, predicted, strict=True))
            # ties keep the first setting tried: the smaller k, then the lower share
            if best is None or accuracy > best[0]:
                best = (accuracy, k, min_share)
    return {"train_loo_exact": round(best[0] / len(routes), 3), "k": best[1], "min_share": best[2]}


def tune_hybrid(embedding_picks, llm_routes, gold_routes):
    best = None
    for confidence in CONFIDENCE_GRID:
        routes = [
            chosen if share >= confidence else llm
            for (chosen, share), llm in zip(embedding_picks, llm_routes, strict=True)
        ]
        accuracy = sum(exact(gold, chosen) for gold, chosen in zip(gold_routes, routes, strict=True))
        # ties go to the lower bar: more turns skip the model call
        if best is None or accuracy > best[0]:
            best = (accuracy, confidence)
    return {"train_exact": round(best[0] / len(gold_routes), 3), "min_confidence": best[1]}


async def llm_route(model, text, lead, settings):
    state = {"lead": lead, "question": text, "messages": [HumanMessage(text)], "profile": EMPTY_PROFILE}
    # counts every attempt: a schema retry is a second model call with its own tokens
    usage = UsageMetadataCallbackHandler()
    start = time.perf_counter()
    parsed, _, attempts = await ask_json(
        model,
        leads.routing_messages(state, settings),
        leads.Route,
        {"callbacks": [usage]},
        settings["leads"]["json_retries"],
    )
    ms = round((time.perf_counter() - start) * 1000, 1)
    tokens = sum(u["input_tokens"] + u["output_tokens"] for u in usage.usage_metadata.values())
    # the same outcomes the graph has: no valid JSON, or neither specialists nor a reply, means "rephrase"
    if parsed is None or (not parsed.specialists and not parsed.reply):
        routes = ["invalid"]
    else:
        chosen = leads.without_idle_jules(list(dict.fromkeys(parsed.specialists)), parsed.args.model_dump(), state)
        routes = chosen[: settings["routing"]["max_specialists"]] or ["none"]
    return {"routes": routes, "ms": ms, "tokens": tokens, "attempts": attempts, "valid_json": parsed is not None}


def f1_per_route(rows, key):
    result = {}
    for route in ROUTES:
        tp = sum(route in r["gold"] and route in r[key] for r in rows)
        fp = sum(route not in r["gold"] and route in r[key] for r in rows)
        fn = sum(route in r["gold"] and route not in r[key] for r in rows)
        if tp + fn == 0:
            continue
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn)
        result[route] = round(2 * precision * recall / (precision + recall), 3) if precision + recall else 0.0
    return result


def confusion(rows, key):
    matrix = {}
    for r in rows:
        if len(r["gold"]) != 1:
            continue
        predicted = r[key][0] if len(r[key]) == 1 else "multi"
        matrix.setdefault(r["gold"][0], {}).setdefault(predicted, 0)
        matrix[r["gold"][0]][predicted] += 1
    return matrix


def summarise(rows, key, tokens_key=None, ms_key=None):
    per_route = f1_per_route(rows, key)
    single = [r for r in rows if len(r["gold"]) == 1]
    multi = [r for r in rows if len(r["gold"]) > 1]
    summary = {
        "utterances": len(rows),
        "exact": round(sum(exact(r["gold"], r[key]) for r in rows) / len(rows), 3),
        "exact_single": f"{sum(exact(r['gold'], r[key]) for r in single)}/{len(single)}",
        "exact_multi": f"{sum(exact(r['gold'], r[key]) for r in multi)}/{len(multi)}",
        "macro_f1": round(sum(per_route.values()) / len(per_route), 3),
        "f1": per_route,
        "confusion_single": confusion(rows, key),
    }
    if tokens_key:
        summary["mean_tokens"] = round(sum(r[tokens_key] for r in rows) / len(rows), 1)
    if ms_key:
        summary["mean_ms"] = round(sum(r[ms_key] for r in rows) / len(rows), 1)
    return summary


def markdown(summaries, meta):
    columns = ["exact", "exact_single", "exact_multi", "macro_f1", "mean_tokens", "mean_ms", "model_calls"]
    lines = [f"# {meta['label']}", "", json.dumps(meta), ""]
    lines += ["| router | " + " | ".join(columns) + " |", "|---" * (len(columns) + 1) + "|"]
    for name, s in summaries.items():
        lines.append(f"| {name} | " + " | ".join(str(s.get(c, "")) for c in columns) + " |")
    lines += ["", "F1 per route (test split):", "", "| router | " + " | ".join(ROUTES) + " |"]
    lines.append("|---" * (len(ROUTES) + 1) + "|")
    for name, s in summaries.items():
        lines.append(f"| {name} | " + " | ".join(str(s["f1"].get(r, "")) for r in ROUTES) + " |")
    for name, s in summaries.items():
        lines += ["", f"Confusion, single-route utterances ({name}): gold -> predicted", ""]
        lines += [f"- {gold}: {predicted}" for gold, predicted in sorted(s["confusion_single"].items())]
    return "\n".join(lines) + "\n"


async def main():
    settings = load_config()
    parser = argparse.ArgumentParser(description="E3: LLM vs embedding vs hybrid router on the routing test split.")
    parser.add_argument("utterances", nargs="+", help="jsonl files in the routing.jsonl format")
    parser.add_argument("--lead", default="shawn", choices=["shawn", "gus"])
    parser.add_argument("--model", default=None, help="Ollama tag; default is the lead's model in config.yaml")
    parser.add_argument("--label", default="e3_routing")
    args = parser.parse_args()
    if settings["runtime"]["provider"] != "ollama":
        raise SystemExit("E3 compares local Ollama models: set runtime.provider to ollama in config.local.yaml")

    rows = load_utterances(args.utterances)
    train = [r for r in rows if r["split"] == "train"]
    test = [r for r in rows if r["split"] == "test"]
    limit = settings["routing"]["max_specialists"]
    model_name = args.model or settings["models"][f"lead_{args.lead}"]
    model = make_model(model_name, settings)

    train_vectors = router.embed([r["text"] for r in train], settings)
    train_routes = [r["routes"] for r in train]
    tuned = tune_embedding(train_vectors, train_routes, limit)

    llm_train = [await llm_route(model, r["text"], args.lead, settings) for r in train]
    loo = leave_one_out(train_vectors, train_routes, tuned["k"], tuned["min_share"], limit)
    tuned_hybrid = tune_hybrid(loo, [x["routes"] for x in llm_train], train_routes)

    results = []
    for row in test:
        start = time.perf_counter()
        # one utterance at a time, as in a real turn
        vector = router.embed([row["text"]], settings)[0]
        shares = router.votes(vector, train_vectors, train_routes, tuned["k"])
        chosen, share = router.pick(shares, tuned["min_share"], limit)
        embed_ms = round((time.perf_counter() - start) * 1000, 1)
        llm = await llm_route(model, row["text"], args.lead, settings)
        use_embedding = share >= tuned_hybrid["min_confidence"]
        results.append(
            {
                "id": row["id"],
                "text": row["text"],
                "gold": row["routes"],
                "llm": llm["routes"],
                "llm_ms": llm["ms"],
                "llm_tokens": llm["tokens"],
                "llm_attempts": llm["attempts"],
                "llm_valid_json": llm["valid_json"],
                "embedding": chosen,
                "embedding_share": share,
                "embedding_votes": {route: round(value, 3) for route, value in shares.items()},
                "embedding_ms": embed_ms,
                "hybrid": chosen if use_embedding else llm["routes"],
                "hybrid_used_llm": not use_embedding,
                "hybrid_tokens": 0 if use_embedding else llm["tokens"],
                "hybrid_ms": embed_ms if use_embedding else round(embed_ms + llm["ms"], 1),
            }
        )

    summaries = {
        "llm": summarise(results, "llm", "llm_tokens", "llm_ms"),
        "embedding": summarise(results, "embedding", ms_key="embedding_ms"),
        "hybrid": summarise(results, "hybrid", "hybrid_tokens", "hybrid_ms"),
    }
    summaries["embedding"]["mean_tokens"] = 0
    summaries["llm"]["model_calls"] = sum(r["llm_attempts"] for r in results)
    summaries["embedding"]["model_calls"] = 0
    summaries["hybrid"]["model_calls"] = sum(r["llm_attempts"] for r in results if r["hybrid_used_llm"])
    # with json_retries 0 a failed reply is also one attempt, so validity has to come from the parse
    first_try = sum(r["llm_valid_json"] and r["llm_attempts"] == 1 for r in results)
    summaries["llm"]["first_try_valid_json"] = f"{first_try}/{len(results)}"
    meta = {
        "label": args.label,
        "config_hash": config_hash(settings),
        "model_server": settings["runtime"]["model_server"],
        "lead": args.lead,
        "model": model_name,
        "embedder": settings["retrieval"]["embedder"],
        "files": args.utterances,
        "train": len(train),
        "test": len(test),
        "tuned_on_train": {**tuned, **tuned_hybrid},
        "llm_train_exact": round(
            sum(exact(r["routes"], x["routes"]) for r, x in zip(train, llm_train, strict=True)) / len(train), 3
        ),
    }
    run = ROOT / settings["paths"]["eval_runs"] / f"{time.strftime('%Y%m%d_%H%M')}_{args.label}"
    # a second run in the same minute gets _2, _3, ... instead of overwriting the first
    base, number = run, 1
    while run.exists():
        number += 1
        run = base.with_name(f"{base.name}_{number}")
    run.mkdir(parents=True)
    (run / "results.json").write_text(
        json.dumps({"meta": meta, "summary": summaries, "details": results}, indent=2), encoding="utf-8"
    )
    (run / "summary.md").write_text(markdown(summaries, meta), encoding="utf-8")
    print(markdown(summaries, meta))
    print(f"run folder: {run.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
