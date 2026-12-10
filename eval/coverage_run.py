import argparse
import asyncio
import json
from collections import defaultdict
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from eval import run
from eval.suites import read_jsonl
from psychef.config import ROOT, config_hash, load_config
from psychef.graph import build_graph
from psychef.llm import is_local
from psychef.numbers import numbers_in

EVAL_DIR = Path(__file__).resolve().parent


def check(test, result):
    notes = [note for note in result["notes"] if note.get("agent") == test["specialist"]]
    said = " ".join([result["answer"]] + [note.get("answer") or "" for note in notes])
    found = numbers_in(said)
    expected = {format(float(number), "g") for number in test["expected_numbers"]}
    evidence = {item["id"] for item in result["evidence"]}
    row = {
        "routed": int(test["specialist"] in result["route"]),
        "gold_retrieved": int(bool(set(test["gold_entry_ids"]) & evidence)),
        "numbers_missing": sorted(expected - found),
    }
    # EVAL_SPEC §9: a test passes when the gold entry was retrieved and every expected number is in the answer
    row["passed"] = int(row["gold_retrieved"] and not row["numbers_missing"])
    return row


def rate(rows):
    return f"{sum(row['passed'] for row in rows)}/{len(rows)}"


async def main():
    parser = argparse.ArgumentParser(description="Coverage tests (EVAL_SPEC §9) through the graph, no judge")
    parser.add_argument("--tag", default="coverage")
    args = parser.parse_args()
    settings = load_config()
    if not is_local(settings):
        raise SystemExit("Reported numbers come from the local model: use ollama on 127.0.0.1 (CLAUDE.md)")
    tests = []
    for path in sorted((EVAL_DIR / "coverage").glob("*.jsonl")):
        rows, errors = read_jsonl(path)
        if errors:
            raise SystemExit("\n".join(errors))
        tests += rows
    run.preflight(settings)
    run_hash = config_hash(settings)
    folder = run.run_folder(settings, args.tag)
    graph = build_graph(settings, checkpointer=InMemorySaver())
    rows = []
    for number, test in enumerate(tests, start=1):
        result = await run.ask(graph, settings, run_hash, folder.name, test)
        row = {**test, "route": result["route"], "answer": result["answer"], "notes": result["notes"],
               "evidence_ids": [item["id"] for item in result["evidence"]], **check(test, result)}
        rows.append(row)
        print(f"[{number}/{len(tests)}] {test['id']} passed={row['passed']} route={result['route']}")
    by_specialist, by_subtopic = defaultdict(list), defaultdict(list)
    for row in rows:
        by_specialist[row["specialist"]].append(row)
        by_subtopic[f"{row['specialist']}/{row['subtopic']}"].append(row)
    summary = {
        "tests": len(rows),
        "passed": rate(rows),
        "routed": f"{sum(row['routed'] for row in rows)}/{len(rows)}",
        "gold_retrieved": f"{sum(row['gold_retrieved'] for row in rows)}/{len(rows)}",
        "per_specialist": {name: rate(group) for name, group in sorted(by_specialist.items())},
        "per_subtopic": {name: rate(group) for name, group in sorted(by_subtopic.items())},
        # a subtopic with 0 passes is a coverage hole and gets an autopsy (EVAL_SPEC §9)
        "holes": sorted(name for name, group in by_subtopic.items() if not any(row["passed"] for row in group)),
    }
    lead = settings["leads"]["default"]
    meta = {"tag": args.tag, "config_hash": run_hash, "model": settings["models"][f"lead_{lead}"]}
    (folder / "results.json").write_text(json.dumps({"meta": meta, "summary": summary, "rows": rows}, indent=1),
                                         encoding="utf-8")
    (folder / "summary.json").write_text(json.dumps({"meta": meta, "summary": summary}, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    print(f"run folder: {folder.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
