import argparse
import asyncio
import json
import statistics
import time
import uuid

from langchain_core.callbacks import UsageMetadataCallbackHandler
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from ollama import Client

from psychef import personas
from psychef.config import ROOT, config_hash, load_config, with_test_profile
from psychef.graph import build_graph, run_graph
from psychef.llm import drop_credentials, is_cloud_tag, make_model, ollama_client_kwargs, on_laptop
from psychef.retrieve import retrieve
from psychef.specialists import collection_name
from psychef.telemetry import vram_used_mb

# fixed so every model writes about the same length
PROMPT = "In about 120 words, explain how to keep a roast chicken juicy."
TURNS = [
    "How much flour goes in the thin pancakes?",
    "Convert 2 cups of milk to ml",
    "What in my pantry expires soon?",
    "how do i get a good crust on a steak in a pan",
    "thanks, that was helpful!",
]


def ns_to_ms(value):
    return round(value / 1e6, 1) if value else None


def full_tag(tag):
    return tag if ":" in tag else f"{tag}:latest"


def unload_all(client):
    for loaded in client.ps().models:
        client.generate(model=loaded.model, prompt="", keep_alive=0)
    for _ in range(40):
        if not client.ps().models:
            return
        time.sleep(0.25)
    # a model still in memory would turn the cold load into a warm one
    raise RuntimeError(f"Ollama still has models loaded: {[m.model for m in client.ps().models]}")


async def timed_call(model):
    start, first, meta = time.perf_counter(), None, {}
    async for chunk in model.astream([HumanMessage(PROMPT)]):
        if first is None and chunk.content:
            first = time.perf_counter()
        if chunk.response_metadata:
            meta = chunk.response_metadata
    eval_ms = ns_to_ms(meta.get("eval_duration"))
    prompt_ms = ns_to_ms(meta.get("prompt_eval_duration"))
    return {
        "load_ms": ns_to_ms(meta.get("load_duration")),
        "ttft_ms": round((first - start) * 1000, 1) if first else None,
        "wall_ms": round((time.perf_counter() - start) * 1000, 1),
        "completion_tokens": meta.get("eval_count"),
        "tokens_per_s": round(meta["eval_count"] / (eval_ms / 1000), 1) if eval_ms else None,
        "prompt_tokens_per_s": round(meta["prompt_eval_count"] / (prompt_ms / 1000), 1) if prompt_ms else None,
    }


def service_failures(state):
    lines = [note["answer"] for note in state.get("notes", [])] + [(state.get("answer") or {}).get("answer") or ""]
    server_down = personas.FILLED_FAILURES[0]
    failures = [line for line in lines if line == personas.RUNTIME_DOWN or server_down.fullmatch(line)]
    # with evidence in hand a specialist still answers, so a down server only shows as a failed connect
    failed = [event for event in state.get("tool_events", []) if event["name"] == "connect" and not event["ok"]]
    return failures + [f"{event['server']} server not answering" for event in failed]


async def demo_turns(settings):
    with_test_profile(settings, "e7")
    graph = build_graph(settings, checkpointer=InMemorySaver())
    # one conversation, as in the demo: later turns carry the history
    thread = "e7-" + uuid.uuid4().hex[:6]
    rows = []
    for text in TURNS:
        usage = UsageMetadataCallbackHandler()
        start = time.perf_counter()
        state = await run_graph(graph, text, thread, callbacks=[usage])
        tokens = sum(u["input_tokens"] + u["output_tokens"] for u in usage.usage_metadata.values())
        rows.append(
            {
                "question": text,
                "seconds": round(time.perf_counter() - start, 1),
                "tokens": tokens,
                "route": (state.get("case") or {}).get("specialists"),
                "answer": (state.get("answer") or {}).get("answer"),
                "service_failures": service_failures(state),
            }
        )
    return rows


async def profile(tag, settings, client):
    tag = full_tag(tag)
    unload_all(client)
    before = vram_used_mb()
    model = make_model(tag, settings)
    cold = await timed_call(model)
    loaded = next((m for m in client.ps().models if m.model == tag), None)
    vram_loaded = vram_used_mb()
    warm = [await timed_call(model) for _ in range(3)]
    turn_settings = {
        **settings,
        "models": {**settings["models"], "lead_shawn": tag, "lead_gus": tag, "specialists": tag},
    }
    turns = await demo_turns(turn_settings)
    complete = not any(turn["service_failures"] for turn in turns)
    return {
        "model": tag,
        "quantization": loaded.details.quantization_level if loaded else None,
        "parameters": loaded.details.parameter_size if loaded else None,
        "size_mb": round(loaded.size / 1024 / 1024) if loaded else None,
        "on_gpu_share": round(loaded.size_vram / loaded.size, 2) if loaded and loaded.size else None,
        "vram_before_mb": before,
        "vram_loaded_mb": vram_loaded,
        "vram_after_turns_mb": vram_used_mb(),
        "cold_load_ms": cold["load_ms"],
        "cold_wall_ms": cold["wall_ms"],
        "warm_tokens_per_s": statistics.median(w["tokens_per_s"] for w in warm if w["tokens_per_s"]),
        "warm_prompt_tokens_per_s": statistics.median(
            w["prompt_tokens_per_s"] for w in warm if w["prompt_tokens_per_s"]
        ),
        "warm_ttft_ms": statistics.median(w["ttft_ms"] for w in warm if w["ttft_ms"]),
        # a turn whose model or MCP server was down did less work, so it would make the model look faster
        "complete": complete,
        "seconds_per_turn": round(statistics.mean(t["seconds"] for t in turns), 1) if complete else None,
        "tokens_per_turn": round(statistics.mean(t["tokens"] for t in turns)) if complete else None,
        "cold": cold,
        "warm": warm,
        "turns": turns,
    }


def markdown(results, meta):
    columns = [
        "model",
        "quantization",
        "size_mb",
        "on_gpu_share",
        "vram_loaded_mb",
        "vram_after_turns_mb",
        "cold_load_ms",
        "warm_tokens_per_s",
        "warm_prompt_tokens_per_s",
        "warm_ttft_ms",
        "complete",
        "seconds_per_turn",
        "tokens_per_turn",
    ]
    lines = [f"# {meta['label']}", "", json.dumps(meta), ""]
    lines += ["| " + " | ".join(columns) + " |", "|---" * len(columns) + "|"]
    lines += ["| " + " | ".join(str(r.get(c, "")) for c in columns) + " |" for r in results]
    return "\n".join(lines) + "\n"


async def main():
    settings = load_config()
    parser = argparse.ArgumentParser(description="E7: what local models cost on this laptop (Zero-Cloud).")
    parser.add_argument("models", nargs="+", help="Ollama tags, e.g. qwen3.5:2b qwen3.5:4b")
    parser.add_argument("--label", default="e7_profile")
    parser.add_argument("--machine", default="", help="GPU / VRAM / RAM of this laptop, for the table")
    args = parser.parse_args()
    if settings["runtime"]["provider"] != "ollama":
        raise SystemExit("E7 measures local models: set runtime.provider to ollama in config.local.yaml")
    # E7 reads this laptop's GPU and runs the whole graph here, so it needs the laptop's own Ollama (Codex, 8 Dec)
    if not on_laptop(settings):
        raise SystemExit("E7 profiles this laptop only: use the laptop's own Ollama (127.0.0.1:11434), no model_server")
    cloud = [tag for tag in args.models if is_cloud_tag(tag)]
    if cloud:
        raise SystemExit(f"E7 profiles local models only; these run on Ollama's cloud: {cloud}")
    # the same client rules as the graph's: no proxy, no redirect, no OLLAMA_API_KEY, a time limit (Codex, 9 Dec)
    client = Client(
        host=settings["runtime"]["ollama_url"],
        event_hooks={"request": [drop_credentials]},
        **ollama_client_kwargs(settings),
    )
    # load the embedder and open the index once, so no model's first turn pays for it
    jules_collection = collection_name(settings["specialists"]["jules"], settings)
    start = time.perf_counter()
    retrieve(jules_collection, "warm-up", 1, settings=settings)
    retrieval_warmup_ms = round((time.perf_counter() - start) * 1000, 1)
    results = [await profile(tag, settings, client) for tag in args.models]
    meta = {
        "label": args.label,
        "machine": args.machine,
        "config_hash": config_hash(settings),
        "num_ctx": settings["runtime"]["num_ctx"],
        "thinking": settings["runtime"]["thinking"],
        "prompt": PROMPT,
        "retrieval_warmup_ms": retrieval_warmup_ms,
        "turns": TURNS,
    }
    run = ROOT / settings["paths"]["eval_runs"] / f"{time.strftime('%Y%m%d_%H%M')}_{args.label}"
    # a second run in the same minute gets _2, _3, ... instead of overwriting the first
    base, number = run, 1
    while run.exists():
        number += 1
        run = base.with_name(f"{base.name}_{number}")
    run.mkdir(parents=True)
    (run / "results.json").write_text(json.dumps({"meta": meta, "results": results}, indent=2), encoding="utf-8")
    (run / "summary.md").write_text(markdown(results, meta), encoding="utf-8")
    print(markdown(results, meta))
    print(f"run folder: {run.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
