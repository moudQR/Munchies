# Spike S2: a FastMCP server over HTTP, called from a LangGraph node on Windows

Mohammed (with Claude Code), 2026-11-30. Script: `docs/spikes/s2_mcp.py`; every number below is in `docs/spikes/s2_results.json`.

**Machine**: Windows 11, Python 3.11.9, RTX 2050 (4 GB; not used here). `fastmcp` 3.4.11, `mcp` 1.30.0, `langchain-mcp-adapters` 0.3.2, `langgraph` 1.2.24. No Ollama on this laptop, so the node calls the tool directly; S1 (Aarya) already showed `qwen3.5:4b` choosing `convert` through `bind_tools`.

**What runs**: `mcp_servers/kitchen_lab.py` (FastMCP, one tool `convert`, logic in `src/psychef/units.py`) as its own process on `http://127.0.0.1:8001/mcp` (streamable HTTP). The client is `MultiServerMCPClient` with `transport: streamable_http`; a one-node LangGraph graph (`woody`) calls the tool.

## Results

| # | Check | Result | Decision |
|---|---|---|---|
| 1 | Server start | port open after **3.7–4.2 s** (imports) | Start both MCP servers before the app; the app checks the ports at startup |
| 2 | Bound to localhost | listens on `127.0.0.1:8001` only; **not reachable on the laptop's LAN IP** | Keep `host` from `config.yaml`; never `0.0.0.0` |
| 3 | `get_tools()` | 800–850 ms; the model sees the name, the `description=` text and a JSON Schema with `quantity > 0`, `from_unit`, `to_unit` required and `ingredient` optional | Descriptions matter: they are all the model knows about the tool |
| 4 | Calls through `client.get_tools()` tools | right answers (2 cup → 473.2 ml, 8 ounces → 226.8 g), but **~600 ms per call** (median 630) | Too slow: each call opens a **new MCP session** (new `initialize` handshake) |
| 5 | Calls inside `client.session(...)` + `load_mcp_tools(session)` | **median 14 ms** (11–15), same results | **Open one session per server and reuse it** (per turn or per app); ~40× faster |
| 6 | Errors | unknown unit, missing density and `quantity: 0` come back as text. Called with plain args, an error **looks like a normal result**. Called with a `ToolCall` (as `ToolNode` does), the `ToolMessage` has **`status: "error"`** | Always call tools as ToolCalls / through `ToolNode`, and branch on `status`; the specialist then says "I can't convert that" instead of reading an error as a number |
| 7 | Schema check | `quantity: 0` is refused by the server's JSON Schema before our code runs | Constraints in `Annotated[..., Field(gt=0)]` are a free first guard |

## Bugs this spike found (fixed)
1. **The spike hung for 5 minutes**: the server's stderr went to a pipe nobody read; once the log filled the pipe buffer, the server blocked mid-request. Server logs now go to `storage/s2_server.log`. The same trap applies to anyone starting the MCP servers from the app (Aarya, Azaam).

## Not covered yet
- The pantry server (resources `pantry://items`, `pantry://expiring`; `get_resources()`): Tier 1, Wed 2 Dec.
- `data/densities.csv` doesn't exist yet, so volume → mass returns the "no density" error, as designed.
- The LLM choosing the tool on this laptop: no Ollama here. The 4 GB GPU is below the 6 GB tier: post it in the hardware survey (probably `qwen3.5:2b` or the hosted fallback for development).
