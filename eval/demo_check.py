import argparse
import asyncio
import json
import time
import uuid

from langchain_core.callbacks import UsageMetadataCallbackHandler
from langgraph.checkpoint.memory import InMemorySaver

from psychef.config import ROOT, config_hash, load_config, with_test_profile
from psychef.graph import build_graph, run_graph
from psychef.llm import is_local

# the demo questions plus the cases the 6 Dec live check got wrong; a smoke check, not a frozen eval suite
QUESTIONS = [
    "How much flour goes in the thin pancakes?",
    "Convert 2 cups of milk to ml",
    "What can I make with what's in my pantry right now?",
    "What in my pantry expires soon?",
    "Make me a shopping list for the egg drop soup for 4 people",
    "Any quick vegan dinner?",
    "I'm allergic to sesame. Any quick vegan dinner?",
    "I just bought a litre of milk, add it to the pantry",
    # Mohammed's kitchen-lab tools (7 Dec), one question each
    "Scale the thin pancakes to 6 servings",
    "What can I use instead of buttermilk? I'm vegan",
    "How much salt do I need for a 5% brine with 2 litres of water?",
    "My recipe says 180°C, what gas mark is that?",
    "The recipe uses 25 g fresh yeast but I only have instant yeast. How much do I use?",
    "My cake recipe is for a 20 cm round tin and I have a 23x33 cm tray. How much more batter do I need?",
]


async def ask(graph, text):
    usage = UsageMetadataCallbackHandler()
    start = time.perf_counter()
    # a fresh thread per question, so no answer leans on the one before
    state = await run_graph(graph, text, "demo-" + uuid.uuid4().hex[:6], callbacks=[usage])
    answer = state.get("answer") or {}
    return {
        "question": text,
        "seconds": round(time.perf_counter() - start, 1),
        "tokens": sum(u["input_tokens"] + u["output_tokens"] for u in usage.usage_metadata.values()),
        "lead": state.get("lead"),
        "route": (state.get("case") or {}).get("specialists"),
        "args": (state.get("case") or {}).get("args"),
        "answer": answer.get("answer"),
        "credits": answer.get("credits"),
        "notes": [{key: note[key] for key in ("agent", "answer", "sources")} for note in state.get("notes", [])],
        "tools": [
            {key: event[key] for key in ("server", "name", "kind", "ok", "args")}
            for event in state.get("tool_events", [])
        ],
        "pending_pantry_change": state.get("pending_pantry_change"),
    }


def tool_label(tool):
    if tool["kind"] == "proposal":
        return f"{tool['name']} (proposed)"
    return tool["name"] if tool["ok"] else f"{tool['name']} (failed)"


def markdown(rows, meta):
    lines = [f"# {meta['label']}", "", json.dumps(meta), "", "| question | route | tools | s | tokens | answer |"]
    lines.append("|---|---|---|---|---|---|")
    for row in rows:
        tools = ", ".join(tool_label(tool) for tool in row["tools"]) or "-"
        answer = (row["answer"] or "").replace("\n", " ").replace("|", "/")
        route = ", ".join(row["route"] or []) or "-"
        lines.append(f"| {row['question']} | {route} | {tools} | {row['seconds']} | {row['tokens']} | {answer} |")
    return "\n".join(lines) + "\n"


async def main():
    settings = load_config()
    parser = argparse.ArgumentParser(description="Run the demo questions through the real graph.")
    parser.add_argument("--label", default="demo_check")
    args = parser.parse_args()
    if not is_local(settings):
        raise SystemExit("The demo check runs the local models: use ollama on 127.0.0.1 in config.local.yaml")
    with_test_profile(settings, "demo")
    graph = build_graph(settings, checkpointer=InMemorySaver())
    rows = [await ask(graph, text) for text in QUESTIONS]
    lead = settings["leads"]["default"]
    meta = {
        "label": args.label,
        "config_hash": config_hash(settings),
        "model_server": settings["runtime"]["model_server"],
        "default_lead": lead,
        "default_model": settings["models"][f"lead_{lead}"],
    }
    run = ROOT / settings["paths"]["eval_runs"] / f"{time.strftime('%Y%m%d_%H%M')}_{args.label}"
    # a second run in the same minute gets _2, _3, ... instead of overwriting the first
    base, number = run, 1
    while run.exists():
        number += 1
        run = base.with_name(f"{base.name}_{number}")
    run.mkdir(parents=True)
    (run / "results.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=2), encoding="utf-8")
    (run / "summary.md").write_text(markdown(rows, meta), encoding="utf-8")
    print(markdown(rows, meta))
    print(f"run folder: {run.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
