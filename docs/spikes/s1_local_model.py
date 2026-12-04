# Spike S1 (ORCHESTRATION_PLAN §4): run with the venv active, Ollama running; writes docs/spikes/s1_results.json.
import asyncio
import json
import platform
import time
from importlib.metadata import version

import httpx
import pynvml
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool

from psychef import leads
from psychef.config import ROOT, load_config, merge
from psychef.graph import open_graph, run_turn
from psychef.llm import make_model

SETTINGS = load_config()
MODEL = SETTINGS["models"]["lead_shawn"]
URL = SETTINGS["runtime"]["ollama_url"]
PROFILE = {"allergies": [], "intolerances": [], "diets": [], "dislikes": [], "guests": []}

# Spike-only utterances, deliberately not taken from eval/routing.jsonl so the E3 test split stays unseen.
UTTERANCES = [
    ("How much butter goes into the speculoos?", ["jules"]),
    ("give me something vegan for dinner, under 30 min", ["jules"]),
    ("why did my sponge cake sink in the middle", ["despereaux"]),
    ("my bread dough won't rise, what's wrong", ["despereaux"]),
    ("how long should a steak rest after the pan", ["henry"]),
    ("set up my kettle grill for two-zone cooking", ["henry"]),
    ("best bait for perch in a canal?", ["henry"]),
    ("how many grams is 2 cups of flour", ["woody"]),
    ("I have no buttermilk, what can I use instead", ["woody"]),
    ("what's left in my pantry", ["buzz"]),
    ("what can I cook with what I have", ["buzz", "jules"]),
    ("make me a shopping list for the lasagne", ["jules", "buzz"]),
    ("how many calories in a bowl of waterzooi", ["jules", "madeleine"]),
    ("what's on my allergy profile", ["madeleine"]),
    ("is rice that sat out overnight still safe to eat", ["lassiter"]),
    ("thanks, that was great!", []),
    ("hey shawn, how's it going", []),
    ("I caught two mackerel, how do I grill them and can I make ceviche", ["henry", "lassiter"]),
    ("scale the speculoos to 60 biscuits", ["jules", "woody"]),
    ("im allergic to sesame btw, any hummus-free dips?", ["jules"]),
]


@tool(description="Convert a kitchen quantity between units, e.g. cups of flour to grams.")
def convert(quantity: float, from_unit: str, to_unit: str, ingredient: str | None = None) -> str:
    return "stub"


def vram_used_mb():
    handle = pynvml.nvmlDeviceGetHandleByIndex(0)
    return round(pynvml.nvmlDeviceGetMemoryInfo(handle).used / 2**20)


def speed(meta):
    return {
        "prompt_tokens": meta.get("prompt_eval_count"),
        "completion_tokens": meta.get("eval_count"),
        "load_ms": round(meta.get("load_duration", 0) / 1e6),
        "prompt_tok_per_s": round(meta["prompt_eval_count"] / (meta["prompt_eval_duration"] / 1e9), 1),
        "gen_tok_per_s": round(meta["eval_count"] / (meta["eval_duration"] / 1e9), 1),
        "total_ms": round(meta["total_duration"] / 1e6),
    }


async def unload(client):
    await client.post(f"{URL}/api/generate", json={"model": MODEL, "keep_alive": 0})
    await asyncio.sleep(2)


async def check_runtime(client):
    show = (await client.post(f"{URL}/api/show", json={"model": MODEL})).json()
    return {
        "ollama": (await client.get(f"{URL}/api/version")).json()["version"],
        "model": MODEL,
        "details": show.get("details"),
        "capabilities": show.get("capabilities"),
        "packages": {name: version(name) for name in ("langchain-ollama", "langgraph", "langchain-core")},
        "python": platform.python_version(),
    }


async def check_routing(model):
    rows = []
    for text, expected in UTTERANCES:
        state = {
            "messages": [HumanMessage(text)],
            "question": text,
            "lead": "shawn",
            "profile": PROFILE,
            "turn_id": "s1",
        }
        start = time.perf_counter()
        update = await leads.route(state, model, SETTINGS)
        case = update["case"]
        got = sorted(case["specialists"]) if case else None
        rows.append(
            {
                "text": text,
                "expected": sorted(expected),
                "got": got,
                "attempts": case["attempts"] if case else None,
                "fallback": None if case else update["answer"]["answer"],
                "ms": round((time.perf_counter() - start) * 1000),
            }
        )
    valid = [row for row in rows if row["got"] is not None]
    return {
        "n": len(rows),
        "valid_first_try": sum(1 for row in valid if row["attempts"] == 1),
        "valid_after_retry": len(valid),
        "exact_route_match": sum(1 for row in valid if row["got"] == row["expected"]),
        "median_ms": sorted(row["ms"] for row in rows)[len(rows) // 2],
        "rows": rows,
    }


async def check_tools(model):
    reply = await model.bind_tools([convert]).ainvoke("How many grams is 2 cups of flour?")
    return {"tool_calls": reply.tool_calls, "content": reply.content[:200]}


async def check_thinking():
    prompt = "Is 17 a prime number? Answer yes or no."
    results = {}
    for label, value in (("off", False), ("default", None), ("on", True)):
        model = make_model(MODEL, merge(SETTINGS, {"runtime": {"thinking": value}}))
        reply = await model.ainvoke(prompt)
        results[label] = {
            "think_tag_in_content": "<think>" in str(reply.content),
            "reasoning_chars": len(reply.additional_kwargs.get("reasoning_content", "")),
            "completion_tokens": reply.response_metadata.get("eval_count"),
            "content": str(reply.content)[:120],
        }
    return results


async def check_streaming(model):
    start = time.perf_counter()
    first = None
    final = None
    async for chunk in model.astream("Describe a perfect omelette in about 120 words."):
        if first is None and chunk.content:
            first = time.perf_counter() - start
        final = chunk if final is None else final + chunk
    return {
        "ttft_ms": round(first * 1000),
        "wall_ms": round((time.perf_counter() - start) * 1000),
        "usage_metadata": final.usage_metadata,
        "response_metadata_keys": sorted(final.response_metadata),
        "speed": speed(final.response_metadata),
    }


async def check_memory(client, model):
    await unload(client)
    idle = vram_used_mb()
    cold = await model.ainvoke("Name three herbs.")
    loaded = vram_used_mb()
    warm = await model.ainvoke("Name three spices.")
    running = (await client.get(f"{URL}/api/ps")).json()["models"]
    return {
        "vram_idle_mb": idle,
        "vram_loaded_mb": loaded,
        "ollama_size_vram_mb": round(running[0]["size_vram"] / 2**20) if running else None,
        "ollama_context_length": running[0].get("context_length") if running else None,
        "cold": speed(cold.response_metadata),
        "warm": speed(warm.response_metadata),
    }


async def check_parallel(model):
    prompts = ["Write two sentences about bread.", "Write two sentences about cheese."]
    start = time.perf_counter()
    for prompt in prompts:
        await model.ainvoke(prompt)
    sequential = time.perf_counter() - start
    start = time.perf_counter()
    await asyncio.gather(*(model.ainvoke(prompt) for prompt in prompts))
    together = time.perf_counter() - start
    return {"sequential_ms": round(sequential * 1000), "parallel_ms": round(together * 1000)}


async def check_graph_and_checkpointer():
    settings = merge(SETTINGS, {"paths": {"checkpoints": "storage/spikes/s1_checkpoints.db"}})
    turns = []
    async with open_graph(settings) as graph:
        for text in ("hi there", "Scale the waterzooi to 6 people"):
            start = time.perf_counter()
            state = await run_turn(graph, text, "s1-thread")
            turns.append(
                {
                    "text": text,
                    "route": state["case"]["specialists"] if state["case"] else None,
                    "answer": state["messages"][-1].content[:160],
                    "ms": round((time.perf_counter() - start) * 1000),
                }
            )
    async with open_graph(settings) as graph:
        saved = await graph.aget_state({"configurable": {"thread_id": "s1-thread"}})
    return {"turns": turns, "messages_after_reopen": len(saved.values["messages"])}


async def main():
    pynvml.nvmlInit()
    model = make_model(MODEL, SETTINGS)
    results = {}
    async with httpx.AsyncClient(timeout=120) as client:
        results["1_runtime"] = await check_runtime(client)
        results["6_memory"] = await check_memory(client, model)
    results["2_routing"] = await check_routing(model)
    results["3_tools"] = await check_tools(model)
    results["4_thinking"] = await check_thinking()
    results["5_streaming"] = await check_streaming(model)
    results["7_parallel"] = await check_parallel(model)
    results["8_graph"] = await check_graph_and_checkpointer()
    path = ROOT / "docs" / "spikes" / "s1_results.json"
    path.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    print(json.dumps({key: value for key, value in results.items() if key != "2_routing"}, indent=2, default=str))
    print(json.dumps({key: value for key, value in results["2_routing"].items() if key != "rows"}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
