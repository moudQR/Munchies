import asyncio
import json
import platform
import socket
import subprocess
import sys
import time
from importlib.metadata import version
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlparse

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
from langgraph.graph import END, START, StateGraph

from psychef.config import ROOT, load_config

config = load_config()
URL = config["mcp"]["kitchen_lab_url"]
OUT = Path(__file__).with_name("s2_results.json")
LOG = ROOT / config["paths"]["storage"] / "s2_server.log"

CASES = [
    {"name": "cups to ml", "args": {"quantity": 2, "from_unit": "cup", "to_unit": "ml"}},
    {"name": "ounces to grams (alias)", "args": {"quantity": 8, "from_unit": "ounces", "to_unit": "g"}},
    {
        "name": "cup of flour to grams (no density table yet)",
        "args": {"quantity": 1, "from_unit": "cup", "to_unit": "g", "ingredient": "plain flour"},
    },
    {"name": "unknown unit", "args": {"quantity": 1, "from_unit": "handful", "to_unit": "g"}},
    {"name": "quantity 0 (schema says gt=0)", "args": {"quantity": 0, "from_unit": "g", "to_unit": "kg"}},
]


class LabState(TypedDict):
    tool_args: dict
    result: dict | None
    error: str | None
    ms: float


def wait_for_port(host, port, seconds):
    start = time.perf_counter()
    while time.perf_counter() - start < seconds:
        with socket.socket() as s:
            if s.connect_ex((host, port)) == 0:
                return round((time.perf_counter() - start) * 1000)
        time.sleep(0.1)
    raise TimeoutError(f"kitchen-lab did not open {host}:{port}")


def lan_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 80))  # TEST-NET address: no packet is sent, it only picks the outgoing interface
        return s.getsockname()[0]


def make_graph(tool):
    async def woody(state):
        start = time.perf_counter()
        # a ToolCall (as ToolNode sends it) returns a ToolMessage whose status says "error"; plain args lose that
        call = {"type": "tool_call", "id": "spike", "name": tool.name, "args": state["tool_args"]}
        message = await asyncio.wait_for(tool.ainvoke(call), 30)
        if message.status == "error":
            result, error = None, text_of(message)
        else:
            result, error = (message.artifact or {}).get("structured_content") or text_of(message), None
        return {"result": result, "error": error, "ms": round((time.perf_counter() - start) * 1000, 1)}

    graph = StateGraph(LabState)
    graph.add_node("woody", woody)
    graph.add_edge(START, "woody")
    graph.add_edge("woody", END)
    return graph.compile()


def text_of(message):
    content = message.content
    if isinstance(content, list):
        return " ".join(part.get("text", "") for part in content if isinstance(part, dict))
    return str(content)


async def run_cases(graph, repeat):
    cases, warm = [], []
    for case in CASES:
        out = await graph.ainvoke({"tool_args": case["args"], "result": None, "error": None, "ms": 0.0})
        cases.append(
            {
                "name": case["name"],
                "args": case["args"],
                "result": out["result"],
                "error": out["error"],
                "ms": out["ms"],
            }
        )
    for _ in range(repeat):
        out = await graph.ainvoke({"tool_args": CASES[0]["args"], "result": None, "error": None, "ms": 0.0})
        warm.append(out["ms"])
    warm.sort()
    return cases, {"min": warm[0], "median": warm[len(warm) // 2], "max": warm[-1]}


async def run_spike():
    url = urlparse(URL)
    results = {
        "date": time.strftime("%Y-%m-%d %H:%M"),
        "machine": {"os": platform.platform(), "python": platform.python_version()},
        "packages": {p: version(p) for p in ["fastmcp", "mcp", "langchain-mcp-adapters", "langgraph"]},
        "url": URL,
    }
    # server logs go to a file: an unread PIPE fills up and blocks the server mid-request
    LOG.parent.mkdir(parents=True, exist_ok=True)
    log = open(LOG, "w", encoding="utf-8")
    server = subprocess.Popen(
        [sys.executable, str(ROOT / "mcp_servers" / "kitchen_lab.py")], stdout=log, stderr=log, cwd=ROOT
    )
    try:
        results["server_start_ms"] = wait_for_port(url.hostname, url.port, 30)

        lan = lan_ip()
        with socket.socket() as s:
            s.settimeout(1)
            results["reachable_from_lan_ip"] = {"ip": "<lan>", "open": s.connect_ex((lan, url.port)) == 0}

        client = MultiServerMCPClient({"kitchen_lab": {"url": URL, "transport": "streamable_http"}})
        start = time.perf_counter()
        tools = await client.get_tools()
        results["get_tools_ms"] = round((time.perf_counter() - start) * 1000, 1)
        tool = next(t for t in tools if t.name == "convert")
        schema = tool.args_schema if isinstance(tool.args_schema, dict) else tool.args_schema.model_json_schema()
        results["what_the_model_sees"] = {"name": tool.name, "description": tool.description, "args_schema": schema}

        cases, warm = await run_cases(make_graph(tool), 10)
        results["session_per_call"] = {"cases": cases, "warm_call_ms": warm}

        async with client.session("kitchen_lab") as session:
            tool = next(t for t in await load_mcp_tools(session) if t.name == "convert")
            cases, warm = await run_cases(make_graph(tool), 10)
            results["persistent_session"] = {
                "warm_call_ms": warm,
                "same_results": [c["result"] for c in cases]
                == [c["result"] for c in results["session_per_call"]["cases"]],
            }
    finally:
        server.terminate()
        server.wait(10)
        log.close()
    return results


if __name__ == "__main__":
    results = asyncio.run(run_spike())
    OUT.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(results, indent=2, ensure_ascii=False))
