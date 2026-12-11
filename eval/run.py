import argparse
import asyncio
import csv
import hashlib
import json
import re
import socket
import time
import uuid
from pathlib import Path
from statistics import mean

import yaml
from langchain_core.callbacks import UsageMetadataCallbackHandler
from langgraph.checkpoint.memory import InMemorySaver

from eval.judge import METRICS, make_judge, score_sample
from eval.suites import read_jsonl
from psychef import personas, retrieve, specialists, telemetry
from psychef.config import ROOT, config_hash, load_config, with_test_profile
from psychef.graph import build_graph, run_graph
from psychef.llm import is_local
from psychef.pantry import reset_pantry

EVAL_DIR = Path(__file__).resolve().parent


def load_queries(settings, suite, extra_files):
    rows, errors = read_jsonl(EVAL_DIR / settings["eval"]["suites"][suite])
    for path in extra_files:
        more, more_errors = read_jsonl(Path(path))
        rows += more
        errors += more_errors
    if errors:
        raise SystemExit("Fix the suite files first:\n" + "\n".join(errors))
    return rows


def data_hash(settings):
    digest = hashlib.sha256()
    data = ROOT / settings["paths"]["data"]
    for path in sorted(data.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(data).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def answers_hash(settings):
    # judge and eval settings don't change the answers, so they stay out of the cache key; the data files do count
    kept = {key: value for key, value in settings.items() if key not in ("judge", "eval")}
    return config_hash({**kept, "data": data_hash(settings)})


def failed(result, settings):
    text = " ".join([result["answer"]] + [note.get("answer") or "" for note in result["notes"]])
    # a knowledge pack that isn't ingested yet is a known gap, not a broken turn
    text = re.sub(r"My files \(kb_\w+\) aren't indexed yet", "", text)
    return any(marker in text for marker in settings["eval"]["failed_answer_markers"])


def preflight(settings):
    problems = []
    try:
        retrieve.index_for(specialists.collection_name(settings["specialists"]["jules"], settings), settings)
    except retrieve.CollectionMissing as error:
        problems.append(f"recipe index missing ({error}): run python -m psychef.ingest --strategy all")
    for name in ("kitchen_lab_url", "pantry_url"):
        host, port = settings["mcp"][name].split("//")[1].split("/")[0].split(":")
        try:
            socket.create_connection((host, int(port)), timeout=3).close()
        except OSError:
            problems.append(f"{name} {settings['mcp'][name]} is not answering: start the MCP server")
    if problems:
        raise SystemExit("Preflight failed:\n" + "\n".join(problems))


def answer_cache_path(settings, run_hash, question):
    key = hashlib.sha256(f"{run_hash}|{question}".encode()).hexdigest()
    return ROOT / settings["paths"]["eval_cache"] / "answers" / f"{key}.json"


async def ask(graph, settings, run_hash, run_name, query):
    cache = answer_cache_path(settings, answers_hash(settings), query["question"])
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    # every query starts from the same pantry, so pantry answers are reproducible (EVAL_SPEC §5)
    reset_pantry(ROOT / settings["paths"]["pantry"], ROOT / settings["paths"]["pantry_state"])
    usage = UsageMetadataCallbackHandler()
    callbacks = [usage, telemetry.TelemetryCallback(settings)]
    thread_id = f"eval-{query['id']}-{uuid.uuid4().hex[:6]}"
    started = time.perf_counter()
    state = await run_graph(graph, query["question"], thread_id, callbacks=callbacks, run_id=run_name)
    seconds = time.perf_counter() - started
    answer = state.get("answer") or {}
    case = state.get("case") or {}
    result = {
        "route": case.get("specialists") or [],
        "args": case.get("args"),
        "flair": answer.get("flair"),
        "answer": answer.get("answer") or "",
        "credits": answer.get("credits") or [],
        "blocked": bool((state.get("gate") or {}).get("blocked")),
        "notes": [{key: note.get(key) for key in ("agent", "answer", "sources")} for note in state.get("notes", [])],
        "evidence": [
            {key: item.get(key) for key in ("id", "collection", "recipe_id", "section", "score", "text")}
            for item in state.get("evidence", [])
        ],
        "tool_events": [
            {key: event.get(key) for key in ("server", "kind", "name", "args", "result", "ok")}
            for event in state.get("tool_events", [])
        ],
        "seconds": round(seconds, 2),
        "tokens": sum(u["input_tokens"] + u["output_tokens"] for u in usage.usage_metadata.values()),
    }
    telemetry.log_turn(
        state.get("turn_id"),
        thread_id,
        state.get("lead"),
        "text",
        query["question"],
        result["route"],
        result["answer"],
        seconds * 1000,
        run_hash,
        settings,
    )
    # a broken turn (model down, server down, index missing) is reported but never replayed from the cache
    if failed(result, settings):
        print(f"  {query['id']}: failed turn, not cached")
        return result
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(result, ensure_ascii=False, default=str), encoding="utf-8")
    return result


def contexts_for(result):
    # exactly what the specialists saw: retrieved texts plus the results of tools that ran (EVAL_SPEC §3)
    texts = [item["text"] for item in result["evidence"] if item.get("text")]
    texts += [
        f"{event['server']}/{event['name']} {json.dumps(event['args'], default=str)} -> {event['result']}"
        for event in result["tool_events"]
        if event["ok"] and event["kind"] != "proposal"
    ]
    return texts


def first_rank(evidence, match):
    for rank, item in enumerate(evidence, start=1):
        if match(item):
            return rank
    return None


def retrieval_scores(query, result, ks):
    gold_ids = set(query.get("gold_recipe_ids") or [])
    gold_sections = set(query.get("gold_sections") or [])
    if not gold_ids:
        return {}
    evidence = [item for item in result["evidence"] if item.get("recipe_id")]
    recipe_rank = first_rank(evidence, lambda item: item["recipe_id"] in gold_ids)
    section_rank = first_rank(
        evidence, lambda item: item["recipe_id"] in gold_ids and (not gold_sections or item["section"] in gold_sections)
    )
    scores = {"recipe_rank": recipe_rank, "section_rank": section_rank}
    for k in ks:
        scores[f"section_hit@{k}"] = int(section_rank is not None and section_rank <= k)
    scores["recipe_mrr"] = round(1 / recipe_rank, 3) if recipe_rank else 0.0
    scores["section_mrr"] = round(1 / section_rank, 3) if section_rank else 0.0
    return scores


def abstained(answer, settings):
    text = answer.lower()
    lines = [line.lower() for line in personas.NOTHING_FOUND.values()]
    return any(line in text for line in lines) or any(p in text for p in settings["eval"]["abstain_phrases"])


def average(rows, key):
    values = [row[key] for row in rows if row.get(key) is not None]
    return round(mean(values), 3) if values else None


def summarize(rows, suite, settings):
    summary = {
        "queries": len(rows),
        "route_exact": average(rows, "route_exact"),
        "mean_seconds": average(rows, "seconds"),
        "mean_tokens": average(rows, "tokens"),
    }
    if suite == "unanswerable":
        summary["abstained"] = f"{sum(row['abstained'] for row in rows)}/{len(rows)}"
        return summary
    for k in settings["eval"]["hit_ks"]:
        summary[f"section_hit@{k}"] = average(rows, f"section_hit@{k}")
    summary["recipe_mrr"] = average(rows, "recipe_mrr")
    summary["section_mrr"] = average(rows, "section_mrr")
    for metric in METRICS:
        summary[metric] = average(rows, metric)
        summary[f"{metric}_scored"] = sum(1 for row in rows if row.get(metric) is not None)
    return summary


def write_csv(path, rows, columns):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def markdown(meta, summary, rows):
    lines = [f"# {meta['tag']}", "", json.dumps(meta), "", "| metric | value |", "|---|---|"]
    lines += [f"| {key} | {value} |" for key, value in summary.items()]
    lines += [
        "",
        "| id | route | expected | section rank | CP | CR | F | s | answer |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        answer = (row["answer"] or "").replace("\n", " ").replace("|", "/")[:160]
        scores = [row.get(m) for m in METRICS]
        shown = ["-" if s is None else f"{s:.2f}" for s in scores]
        lines.append(
            f"| {row['id']} | {', '.join(row['route']) or '-'} | {', '.join(row['expected_routes']) or '-'} | "
            f"{row.get('section_rank') or '-'} | {' | '.join(shown)} | {row['seconds']} | {answer} |"
        )
    return "\n".join(lines) + "\n"


def apply_overrides(settings, pairs):
    # one change per run (EVAL_SPEC §5): --set personas.cards=false; the value is read as YAML
    for pair in pairs:
        path, _, value = pair.partition("=")
        *parents, last = path.split(".")
        node = settings
        for key in parents:
            node = node[key]
        if last not in node:
            raise SystemExit(f"--set {pair}: '{path}' is not in config.yaml")
        node[last] = yaml.safe_load(value)
    return settings


def run_folder(settings, tag):
    run = ROOT / settings["paths"]["eval_runs"] / f"{time.strftime('%Y%m%d_%H%M')}_{tag}"
    base, number = run, 1
    while run.exists():
        number += 1
        run = base.with_name(f"{base.name}_{number}")
    run.mkdir(parents=True)
    return run


async def main():
    parser = argparse.ArgumentParser(description="Run an eval suite through the graph the UI uses, then the judge.")
    parser.add_argument("--suite", choices=["main", "holdout", "unanswerable"], default="main")
    parser.add_argument("--tag", required=True, help="what this run changes, e.g. baseline or c2_topk8")
    parser.add_argument("--extra", nargs="*", default=[], help="more query files, e.g. eval/contrib/*_queries.jsonl")
    parser.add_argument("--no-judge", action="store_true", help="answers and retrieval metrics only")
    parser.add_argument("--limit", type=int, help="only the first N queries (smoke test)")
    parser.add_argument("--set", nargs="*", default=[], help="override one setting, e.g. personas.cards=false")
    args = parser.parse_args()

    settings = apply_overrides(load_config(), args.set)
    if not is_local(settings):
        raise SystemExit("Reported numbers come from the local model: use ollama on 127.0.0.1 (CLAUDE.md)")
    queries = load_queries(settings, args.suite, args.extra)[: args.limit]
    preflight(settings)
    run_hash = config_hash(settings)
    run = run_folder(settings, args.tag)
    print(f"{len(queries)} queries, config {run_hash}, run folder {run.relative_to(ROOT)}")

    with_test_profile(settings, "eval")
    graph = build_graph(settings, checkpointer=InMemorySaver())
    rows = []
    for number, query in enumerate(queries, start=1):
        result = await ask(graph, settings, run_hash, run.name, query)
        expected = query.get("expected_routes") or []
        row = {
            "id": query["id"],
            "category": query.get("category"),
            "question": query["question"],
            "reference": query.get("reference"),
            "expected_routes": expected,
            "route_exact": int(sorted(result["route"]) == sorted(expected)) if expected else None,
            **result,
            **retrieval_scores(query, result, settings["eval"]["hit_ks"]),
        }
        if args.suite == "unanswerable":
            row["abstained"] = int(abstained(row["answer"], settings))
        rows.append(row)
        print(f"[{number}/{len(queries)}] {query['id']} route={result['route']} {result['seconds']} s")

    judge_errors = []
    if not args.no_judge and args.suite != "unanswerable":
        metrics = make_judge(settings)
        for number, row in enumerate(rows, start=1):
            contexts = contexts_for(row)
            # Ragas can't score an empty context or a blocked turn; the row stays unscored and is counted as such
            if not contexts or row["blocked"] or not row["answer"]:
                continue
            try:
                scores = await score_sample(
                    metrics, row["question"], row["answer"], contexts, row["reference"], settings
                )
                row.update(scores)
            except Exception as error:
                judge_errors.append(f"{row['id']}: {type(error).__name__}: {str(error)[:200]}")
            print(f"judge [{number}/{len(rows)}] {row['id']} " + ", ".join(f"{m}={row.get(m)}" for m in METRICS))

    lead = settings["leads"]["default"]
    meta = {
        "tag": args.tag,
        "suite": args.suite,
        "config_hash": run_hash,
        "lead": lead,
        "model": settings["models"][f"lead_{lead}"],
        "judge": None if args.no_judge else settings["judge"]["model"],
        "chunking": settings["retrieval"]["chunking"],
        "top_k": settings["retrieval"]["top_k"],
        "files": [settings["eval"]["suites"][args.suite]] + args.extra,
        "overrides": args.set,
        "judge_errors": judge_errors,
    }
    summary = summarize(rows, args.suite, settings)
    # the merged settings, config.local.yaml included, so the run can be repeated exactly
    (run / "config.yaml").write_text(yaml.safe_dump(settings, sort_keys=False, allow_unicode=True), encoding="utf-8")
    (run / "results.json").write_text(
        json.dumps({"meta": meta, "summary": summary, "rows": rows}, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    (run / "summary.json").write_text(json.dumps({"meta": meta, "summary": summary}, indent=2), encoding="utf-8")
    write_csv(run / "ragas.csv", rows, ["id", "category", *METRICS])
    retrieval_columns = ["id", "category", "recipe_rank", "section_rank", "recipe_mrr", "section_mrr"]
    retrieval_columns += [f"section_hit@{k}" for k in settings["eval"]["hit_ks"]]
    write_csv(run / "retrieval.csv", rows, retrieval_columns)
    (run / "summary.md").write_text(markdown(meta, summary, rows), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"run folder: {run.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
