import asyncio
import json
import time
from contextlib import asynccontextmanager

import httpx
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.resources import load_mcp_resources
from langchain_mcp_adapters.tools import load_mcp_tools
from pydantic import BaseModel

from psychef import personas, retrieve
from psychef.ingest import DIET_KEYS
from psychef.leads import user_block, with_metadata
from psychef.llm import RuntimeDown, ask_json, call_model
from psychef.state import Specialist, blocked_allergens

CONNECTION_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, ConnectionError)

SPECIALIST_TASK = """ANSWER: answer only the part of the USER's question that belongs to your domain.
Use the EVIDENCE, TOOL RESULTS and NOTES only; copy numbers exactly as they appear there.
Put the point first and keep it short. In sources, list the exact ids you used: the text in square brackets
above an EVIDENCE item (like r011:ingredients) or before a TOOL RESULT (like kitchen_lab/convert).
If part of the question belongs to a teammate, put their name in handoff.
If neither the EVIDENCE nor the TOOL RESULTS answer your part, answer with your nothing-found line:
"{nothing_found}"."""

TOOL_TASK = """TOOLS: decide which of your tools this question needs and call them with the exact quantities,
units and names from the USER's question, the CASE and the NOTES. For a follow-up like "what is that in liters?",
the CASE holds what the lead carried over from earlier turns. Call no tool if none fits. Don't answer the user yet."""


class SpecialistReply(BaseModel):
    flair: str
    answer: str
    sources: list[str]
    handoff: list[Specialist]


def make_mcp_client(settings):
    mcp = settings["mcp"]
    return MultiServerMCPClient(
        {
            "kitchen_lab": {"url": mcp["kitchen_lab_url"], "transport": "streamable_http"},
            "pantry": {"url": mcp["pantry_url"], "transport": "streamable_http"},
        }
    )


def recipe_key(text):
    return (text or "").strip().lower() or None


def collection_name(spec, settings):
    if spec["collection"] == "recipes":
        return f"recipes_{settings['retrieval']['chunking']}"
    return spec["collection"]


def leaf_errors(error):
    if isinstance(error, BaseExceptionGroup):
        return [leaf for inner in error.exceptions for leaf in leaf_errors(inner)]
    return [error]


def text_of(message):
    artifact = message.artifact if isinstance(message.artifact, dict) else {}
    if artifact.get("structured_content"):
        return json.dumps(artifact["structured_content"], ensure_ascii=False)
    if isinstance(message.content, list):
        return " ".join(part.get("text", "") for part in message.content if isinstance(part, dict))
    return str(message.content)


def note(name, answer, flair="", sources=(), handoff=()):
    return {"agent": name, "flair": flair, "answer": answer, "sources": list(sources), "handoff": list(handoff)}


def tool_event(server, name, args, result, ms, ok):
    return {"server": server, "kind": "tool", "name": name, "args": args, "result": result, "ms": ms, "ok": ok}


def resource_evidence(server, blob):
    uri = blob.metadata["uri"]
    return {
        "id": str(uri),
        "collection": server,
        "recipe_id": None,
        "section": None,
        "score": 1.0,
        "rerank_score": None,
        "text": blob.as_string(),
    }


@asynccontextmanager
async def open_server(client, spec):
    async with client.session(spec["server"]) as session:
        tools = [tool for tool in await load_mcp_tools(session) if tool.name in spec["tools"]]
        blobs = await load_mcp_resources(session, uris=spec["resources"]) if spec["resources"] else []
        yield tools, [resource_evidence(spec["server"], blob) for blob in blobs]


def cited_recipe_ids(evidence, sources):
    # a source is a chunk id (C4: a node id) or the recipe id itself; the evidence knows which recipe it belongs to
    cited = set(sources)
    ids = [item["recipe_id"] for item in evidence if item.get("recipe_id") and {item["id"], item["recipe_id"]} & cited]
    return list(dict.fromkeys(ids))


def known_recipe_ids(state):
    jules_notes = [note for note in state.get("notes", []) if note["agent"] == "jules"]
    # when Jules searched this turn, only what he found counts, so a failed search can't fall back to last turn's
    if jules_notes:
        sources = [source for note in jules_notes for source in note["sources"]]
        return set(cited_recipe_ids(state.get("evidence", []), sources))
    return {state["active_recipe_id"]} if state.get("active_recipe_id") else set()


def refused(server, call, args, text):
    message = ToolMessage(text, tool_call_id=call["id"], status="error")
    return message, tool_event(server, call["name"], args, text, 0.0, False)


async def call_tool(tool, call, allergens, server, recipes=frozenset()):
    args = dict(call["args"])
    if tool is None:
        return refused(server, call, args, f"There is no tool called {call['name']}.")
    if "allergens" in tool.args:
        args["allergens"] = list(allergens)
    # only recipes Jules found this turn (or the one we're on) may be used; the 4b model guessed r011 for a soup
    if "recipe_ids" in tool.args:
        wanted = args.get("recipe_ids")
        found = ", ".join(sorted(recipes)) or "none"
        if not isinstance(wanted, list) or not wanted or not all(isinstance(recipe, str) for recipe in wanted):
            return refused(server, call, args, f"recipe_ids must be a list of recipe ids. Found this turn: {found}.")
        unknown = [recipe for recipe in wanted if recipe not in recipes]
        if unknown:
            return refused(server, call, args, f"Not a recipe found this turn: {unknown}. Found this turn: {found}.")
    start = time.perf_counter()
    message = await tool.ainvoke({"type": "tool_call", "id": call["id"], "name": tool.name, "args": args})
    ms = round((time.perf_counter() - start) * 1000, 1)
    return message, tool_event(server, tool.name, args, text_of(message), ms, message.status != "error")


async def use_tools(model, messages, tools, allergens, server, rounds, run_config, recipes=frozenset()):
    bound = model.bind_tools(tools)
    by_name = {tool.name: tool for tool in tools}
    events = []
    done = {}
    for _ in range(rounds):
        reply = await call_model(bound, messages, run_config)
        keys = [(call["name"], json.dumps(call["args"], sort_keys=True)) for call in reply.tool_calls]
        # the 4b model often repeats its first call in round two; running it again adds nothing
        if not keys or all(key in done for key in keys):
            break
        messages = messages + [reply]
        for call, key in zip(reply.tool_calls, keys, strict=True):
            if key in done:
                earlier = done[key]
                messages.append(ToolMessage(earlier.content, tool_call_id=call["id"], status=earlier.status))
                continue
            message, event = await call_tool(by_name.get(call["name"]), call, allergens, server, recipes)
            done[key] = message
            messages.append(message)
            events.append(event)
    return events


def evidence_block(evidence):
    if not evidence:
        return "EVIDENCE:\n<<<\n(none)\n>>>"
    return "EVIDENCE:\n<<<\n" + "\n\n".join(f"[{item['id']}]\n{item['text']}" for item in evidence) + "\n>>>"


def tool_block(events):
    if not events:
        return "TOOL RESULTS:\n<<<\n(none)\n>>>"
    lines = []
    for event in events:
        status = "ok" if event["ok"] else "ERROR"
        args = json.dumps(event["args"], ensure_ascii=False)
        lines.append(f"[{event['server']}/{event['name']}] {status} {args} -> {event['result']}")
    return "TOOL RESULTS:\n<<<\n" + "\n".join(lines) + "\n>>>"


def team_notes_block(notes):
    if not notes:
        return "NOTES:\n<<<\n(none yet)\n>>>"
    return "NOTES:\n<<<\n" + "\n".join(f"[{item['agent']}] {item['answer']}" for item in notes) + "\n>>>"


def case_line(args, state):
    filled = {key: value for key, value in args.items() if value not in (None, [], "")}
    if state.get("active_recipe_id"):
        filled["active_recipe_id"] = state["active_recipe_id"]
    return "CASE: " + (", ".join(f"{key}={value}" for key, value in filled.items()) or "no details")


# no past turns: with them the 4b model copied the lead's earlier "nothing found" answers or re-ran old requests
def specialist_messages(name, task, state, args, settings, blocks):
    system = personas.system_prompt(name, task, False, state["profile"], use_card=settings["personas"]["cards"])
    content = "\n\n".join([*blocks, case_line(args, state), user_block(state["question"])])
    return [SystemMessage(system), HumanMessage(content)]


async def find_evidence(spec, state, args, allergens, settings):
    if not spec["collection"]:
        return []
    query = " ".join(part for part in (args.get("recipe_hint"), state["question"]) if part)
    saved_diets = [diet for diet in state["profile"]["diets"] if diet in DIET_KEYS]
    return await asyncio.to_thread(
        retrieve.retrieve,
        collection_name(spec, settings),
        query,
        settings["retrieval"]["top_k"],
        diet=sorted(set(args.get("diet") or ()) | set(saved_diets)),
        allergens=allergens,
        area=args.get("area"),
        settings=settings,
    )


def keep_strong(evidence, min_score):
    if min_score is None:
        return evidence
    return [item for item in evidence if item["score"] is not None and item["score"] >= min_score]


async def run_specialist(name, spec, state, model, settings, client, run_config=None):
    allergens = blocked_allergens(state["profile"])
    args = (state.get("case") or {}).get("args") or {}
    earlier = state.get("notes", [])
    missing = None
    try:
        evidence = keep_strong(
            await find_evidence(spec, state, args, allergens, settings), settings["retrieval"]["min_score"]
        )
    except retrieve.CollectionMissing as error:
        evidence, missing = [], str(error)

    tool_events, down = [], False
    if spec["server"]:
        try:
            async with open_server(client, spec) as (tools, resources):
                evidence += resources
                if tools:
                    blocks = [evidence_block(evidence), team_notes_block(earlier)]
                    messages = specialist_messages(name, TOOL_TASK, state, args, settings, blocks)
                    rounds = settings["routing"]["max_tool_rounds"]
                    recipes = known_recipe_ids(state)
                    tool_events = await use_tools(
                        model, messages, tools, allergens, spec["server"], rounds, run_config, recipes
                    )
        except Exception as error:
            leaves = leaf_errors(error)
            if not all(isinstance(leaf, (RuntimeDown, *CONNECTION_ERRORS)) for leaf in leaves):
                raise
            if any(isinstance(leaf, RuntimeDown) for leaf in leaves):
                return {"notes": [note(name, personas.RUNTIME_DOWN)]}
            down = True
            tool_events = [tool_event(spec["server"], "connect", {}, "server not answering", 0.0, False)]

    update = {"evidence": evidence, "tool_events": tool_events}
    worked = [event for event in tool_events if event["ok"]]
    if not evidence and (down or not worked):
        if down:
            line = personas.SERVER_DOWN.format(server=spec["server"])
        elif missing:
            line = personas.NOT_INDEXED.format(collection=missing)
        else:
            line = personas.NOTHING_FOUND[name]
        return {**update, "notes": [note(name, line)]}

    task = SPECIALIST_TASK.format(nothing_found=personas.NOTHING_FOUND[name])
    blocks = [evidence_block(evidence), tool_block(tool_events), team_notes_block(earlier)]
    messages = specialist_messages(name, task, state, args, settings, blocks)
    try:
        parsed, _, _ = await ask_json(model, messages, SpecialistReply, run_config, settings["leads"]["json_retries"])
    except RuntimeDown:
        return {**update, "notes": [note(name, personas.RUNTIME_DOWN)]}
    if parsed is None:
        return {**update, "notes": [note(name, personas.SPECIALIST_FAILED)]}

    # the model often cites the recipe (r011) instead of the chunk (r011:ingredients); both are real evidence
    known = {item["id"] for item in evidence} | {item["recipe_id"] for item in evidence if item["recipe_id"]}
    known |= {f"{event['server']}/{event['name']}" for event in worked}
    sources = list(dict.fromkeys(source.strip("[]") for source in parsed.sources if source.strip("[]") in known))
    handoff = [other for other in dict.fromkeys(parsed.handoff) if other != name]
    update["notes"] = [note(name, parsed.answer, parsed.flair, sources, handoff)]
    if name == "jules":
        cited = cited_recipe_ids(evidence, sources)
        if cited:
            update["active_recipe_id"] = cited[0]
            update["active_recipe_hint"] = recipe_key(args.get("recipe_hint"))
    return update


def make_node(name, models, settings, client, settings_hash):
    spec = settings["specialists"][name]

    async def node(state, config):
        run_config = with_metadata(config, node=name, persona=name, turn_id=state["turn_id"], config_hash=settings_hash)
        return await run_specialist(name, spec, state, models["specialist"], settings, client, run_config)

    node.__name__ = name
    return node
