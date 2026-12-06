import asyncio
import functools
import json
import re
import time
import uuid
from contextlib import asynccontextmanager

import httpx
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.resources import load_mcp_resources
from langchain_mcp_adapters.tools import load_mcp_tools
from mcp.shared.exceptions import McpError
from mcp.types import CONNECTION_CLOSED
from pydantic import BaseModel

from psychef import pantry, personas, retrieve, validate
from psychef.config import ROOT
from psychef.ingest import DIET_KEYS
from psychef.leads import user_block, with_metadata
from psychef.llm import RuntimeDown, ask_json, call_model
from psychef.numbers import numbers_in, ungrounded
from psychef.recipe import EU14
from psychef.state import Specialist, blocked_allergens

CONNECTION_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, ConnectionError)
# a pantry write runs only after a click, whatever a config.local.yaml says (Codex review, 6 Dec)
PANTRY_WRITES = {"add_item", "use_item"}
UNSURE_WRITE = "the connection dropped during this change: check the pantry before asking again"

SPECIALIST_TASK = """ANSWER: answer only the part of the USER's question that belongs to your domain.
Use the EVIDENCE, TOOL RESULTS and NOTES only; copy numbers exactly as they appear there.
Never rescale, convert or add up a number yourself: a TOOL RESULT is already for the quantities and servings
in its call. Put the point first and keep it short. In sources, list the exact ids you
used: the text in square brackets above an EVIDENCE item (like r011:ingredients) or before a TOOL RESULT
(like kitchen_lab/convert).
If part of the question belongs to a teammate, put their name in handoff and leave that part to them: don't
answer it and don't say it can't be done.
If neither the EVIDENCE nor the TOOL RESULTS answer your part, answer with your nothing-found line:
"{nothing_found}"."""

TOOL_TASK = """TOOLS: decide which of your tools this question needs and call them with the exact quantities,
units and names from the USER's question, the CASE and the NOTES. For a follow-up like "what is that in liters?",
the CASE holds what the lead carried over from earlier turns. Call no tool if none fits. Don't answer the user yet."""


NUMBERS_RETRY = """These numbers in your answer are not in the EVIDENCE, TOOL RESULTS, NOTES or the question: {bad}.
Copy every number exactly as it appears there and do no arithmetic. Send the corrected JSON only."""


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


@functools.lru_cache
def allergen_terms(path):
    return validate.load_allergen_terms(ROOT / path)


@functools.lru_cache
def recipe_words(folder):
    recipes, _ = validate.load_recipes(ROOT / folder)
    return {recipe.id: " ".join([recipe.title, *(i.item for i in recipe.ingredients)]).lower() for recipe in recipes}


@functools.lru_cache
def recipe_diets(folder):
    recipes, _ = validate.load_recipes(ROOT / folder)
    return {recipe.id: {key for key in DIET_KEYS if getattr(recipe.diet, key)} for recipe in recipes}


def turn_diets(state, args):
    saved = [diet for diet in state["profile"]["diets"] if diet in DIET_KEYS]
    return sorted(set(args.get("diet") or ()) | set(saved))


def transport_lost(error):
    if isinstance(error, McpError):
        return error.error.code in (CONNECTION_CLOSED, httpx.codes.REQUEST_TIMEOUT)
    return isinstance(error, CONNECTION_ERRORS)


@functools.lru_cache
def recipe_titles(folder):
    recipes, _ = validate.load_recipes(ROOT / folder)
    return {recipe.id: recipe.title for recipe in recipes}


def words(text):
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def named_recipe(hint, evidence, titles):
    key = words(hint)
    found = sorted({item["recipe_id"] for item in evidence if item.get("recipe_id")})
    if not key:
        return None
    exact = [recipe for recipe in found if words(titles.get(recipe)) == key]
    partial = [recipe for recipe in found if f" {key} " in f" {words(titles.get(recipe))} "]
    # "pancakes" fits two titles, so it names nothing; "thin pancakes" names r011
    return exact[0] if exact else partial[0] if len(partial) == 1 else None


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


def tool_event(server, name, args, result, ms, ok, kind="tool"):
    return {"server": server, "kind": kind, "name": name, "args": args, "result": result, "ms": ms, "ok": ok}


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


def turn_exclusions(state, settings):
    items = set(blocked_allergens(state["profile"]))
    # this turn's routing only: a proposal left pending or cancelled in the UI must not keep filtering
    change = (state.get("case") or {}).get("profile_change") or {}
    # an allergy said in chat filters at once; only the click saves it ("allergic to sesame" put r006 first, 6 Dec)
    if change.get("action") == "add" and change.get("kind") in ("allergy", "intolerance") and change.get("item"):
        items.add(change["item"])
    terms = allergen_terms(settings["paths"]["allergens"])
    keys, ingredients = set(), set()
    for item in (item.strip().lower() for item in items):
        mapped = {item} if item in EU14 else pantry.item_allergens(item, terms)
        keys |= mapped
        # an ingredient outside the EU 14 (kiwi, banana) has no metadata filter, so recipes are checked by name
        if not mapped:
            ingredients.add(item)
    return sorted(keys), sorted(ingredients)


def excluded_recipes(ingredients, settings):
    words = recipe_words(settings["paths"]["recipes"])
    patterns = [re.compile(rf"\b{re.escape(word)}(e?s)?\b") for word in ingredients]
    return {recipe for recipe, text in words.items() if any(pattern.search(text) for pattern in patterns)}


def known_recipe_ids(state):
    jules_notes = [note for note in state.get("notes", []) if note["agent"] == "jules"]
    if not jules_notes:
        return {state["active_recipe_id"]} if state.get("active_recipe_id") else set()
    # Jules searched this turn, so only this search counts: a new allergen may rule out last turn's recipe
    found = {item.get("recipe_id") for item in state.get("evidence", [])}
    hint = recipe_key(((state.get("case") or {}).get("args") or {}).get("recipe_hint"))
    # a named dish means that one recipe, once its title was found this turn, whatever else Jules's note cited
    if hint:
        active = state.get("active_recipe_id")
        return {active} if hint == state.get("active_recipe_hint") and active in found else set()
    sources = [source for note in jules_notes for source in note["sources"]]
    return set(cited_recipe_ids(state.get("evidence", []), sources))


def refused(server, call, args, text):
    message = ToolMessage(text, tool_call_id=call["id"], status="error")
    return message, tool_event(server, call["name"], args, text, 0.0, False)


async def call_tool(tool, call, allergens, server, recipes=frozenset(), confirm=()):
    args = dict(call["args"])
    if tool is None:
        return refused(server, call, args, f"There is no tool called {call['name']}.")
    # a write never runs from the model: it becomes a proposal the user confirms in the UI (AGENT_SPEC §5)
    if tool.name in confirm:
        text = "Proposed to the user; it runs only after they click Confirm."
        message = ToolMessage(text, tool_call_id=call["id"])
        return message, tool_event(server, tool.name, args, text, 0.0, True, kind="proposal")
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


async def use_tools(model, messages, tools, allergens, server, rounds, run_config, recipes=frozenset(), confirm=()):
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
            message, event = await call_tool(by_name.get(call["name"]), call, allergens, server, recipes, confirm)
            done[key] = message
            messages.append(message)
            events.append(event)
    return events


async def run_confirmed(client, spec, calls):
    events, current = [], None
    try:
        writes = sorted(set(spec.get("confirm") or ()) | PANTRY_WRITES)
        async with open_server(client, {**spec, "tools": writes, "resources": []}) as (tools, _):
            by_name = {tool.name: tool for tool in tools}
            for number, call in enumerate(calls):
                current = call
                tool = by_name.get(call["tool"])
                if tool is None:
                    events.append(tool_event(spec["server"], call["tool"], call["args"], "not confirmable", 0.0, False))
                    continue
                start = time.perf_counter()
                request = {"type": "tool_call", "id": f"confirmed-{number}", "name": tool.name, "args": call["args"]}
                message = await tool.ainvoke(request)
                ms = round((time.perf_counter() - start) * 1000, 1)
                events.append(
                    tool_event(spec["server"], tool.name, call["args"], text_of(message), ms, message.status != "error")
                )
                current = None
    except Exception as error:
        if not all(transport_lost(leaf) for leaf in leaf_errors(error)):
            raise
        # a write cut off mid-call may have run, so it is never retried by itself
        if current:
            events.append(tool_event(spec["server"], current["tool"], current["args"], UNSURE_WRITE, 0.0, False))
        # the calls before the drop ran; the graph keeps only the rest for another click
        events.append(tool_event(spec["server"], "connect", {}, "server not answering", 0.0, False))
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


def case_line(args, state, keys=None):
    filled = {
        key: value for key, value in args.items() if value not in (None, [], "") and (keys is None or key in keys)
    }
    if state.get("active_recipe_id"):
        filled["active_recipe_id"] = state["active_recipe_id"]
    return "CASE: " + (", ".join(f"{key}={value}" for key, value in filled.items()) or "no details")


# no past turns: with them the 4b model copied the lead's earlier "nothing found" answers or re-ran old requests
def specialist_messages(name, task, state, args, settings, blocks):
    system = personas.system_prompt(name, task, False, state["profile"], use_card=settings["personas"]["cards"])
    # each desk sees only its own case fields: Jules read servings=4 and refused the soup "because it serves 2"
    keys = settings["specialists"][name].get("case_args")
    content = "\n\n".join([*blocks, case_line(args, state, keys), user_block(state["question"])])
    return [SystemMessage(system), HumanMessage(content)]


async def find_evidence(spec, state, args, allergens, settings):
    if not spec["collection"]:
        return []
    query = " ".join(part for part in (args.get("recipe_hint"), state["question"]) if part)
    return await asyncio.to_thread(
        retrieve.retrieve,
        collection_name(spec, settings),
        query,
        settings["retrieval"]["top_k"],
        diet=turn_diets(state, args),
        allergens=allergens,
        area=args.get("area"),
        settings=settings,
    )


def tools_for(spec, args):
    # Buzz gets only the tools his pantry action needs: "what expires soon" is answered by the resources alone
    by_action = spec.get("by_action") or {}
    action = args.get("pantry_action")
    return {**spec, "tools": by_action[action]} if action in by_action else spec


def describe(call):
    args = call["args"]
    verb = {"add_item": "add", "use_item": "take out"}.get(call["tool"], call["tool"])
    parts = [verb, args.get("qty"), args.get("unit"), args.get("item")]
    # everything the click changes is shown: place and expiry too
    if args.get("place"):
        parts.append(f"to the {args['place']}")
    if args.get("expires_in_days") is not None:
        parts.append(f"(expires in {args['expires_in_days']} days)")
    return " ".join(str(part) for part in parts if part not in (None, ""))


def shopping_text(event):
    # anything unexpected in the result falls back to the model's own answer
    try:
        data, args = json.loads(event["result"]), event["args"]
        return shopping_lines(data, args.get("servings"), len(args["recipe_ids"]))
    except (ValueError, TypeError, KeyError):
        return None


def shopping_lines(data, servings, requested):
    items, refused = data["items"], data["refused"]

    def amount(item):
        return f"{format(item['qty'], 'g')} {item['unit']} {item['item']}"

    titles = "; ".join(f"{item['title']} ({', '.join(item['allergens'])})" for item in refused)
    # every recipe was left out, so there is no list and nothing is "covered"
    if refused and len(refused) >= requested:
        return personas.SHOPPING_REFUSED.format(recipes=titles)
    lines = [personas.SHOPPING_FOR.format(servings=servings) if servings else personas.SHOPPING_OWN]
    buy = [amount(item) for item in items if not item.get("note")]
    check = [f"{amount(item)} ({item['note']})" for item in items if item.get("note")]
    if buy:
        lines.append(personas.SHOPPING_BUY.format(items="; ".join(buy)))
    elif not check:
        lines.append(personas.SHOPPING_NOTHING)
    if check:
        lines.append(personas.SHOPPING_CHECK.format(items="; ".join(check)))
    if refused:
        lines.append(personas.SHOPPING_REFUSED.format(recipes=titles))
    return "\n".join(lines)


def can_make_text(event, excluded):
    try:
        result = json.loads(event["result"])
        result = result["result"] if isinstance(result, dict) else result
        recipes = [recipe for recipe in result if recipe["recipe_id"] not in excluded]
        ready = [recipe["title"] for recipe in recipes if not recipe["missing"]]
        short = [
            f"{recipe['title']} (missing {', '.join(recipe['missing'])})" for recipe in recipes if recipe["missing"]
        ]
    except (ValueError, TypeError, KeyError):
        return None
    lines = [personas.CAN_MAKE_READY.format(recipes="; ".join(ready))] if ready else []
    if short:
        lines.append(personas.CAN_MAKE_SHORT.format(recipes="; ".join(short)))
    return "\n".join(lines) or personas.CAN_MAKE_NONE


def built_text(event, excluded):
    if event["name"] == "shopping_list":
        return shopping_text(event)
    if event["name"] == "can_make":
        return can_make_text(event, excluded)
    return None


def proposal(events):
    calls = [{"tool": event["name"], "args": event["args"]} for event in events if event["kind"] == "proposal"]
    # the id lets Confirm check it runs the proposal the user saw, not a newer one
    return {"id": uuid.uuid4().hex[:8], "server": events[0]["server"], "calls": calls} if calls else None


def number_sources(state, args, evidence, tool_events, earlier):
    texts = [state["question"], case_line(args, state)]
    texts += [item["text"] for item in evidence]
    # a failed call proves nothing, so its arguments can't vouch for a number
    texts += [json.dumps(event["args"]) + " " + str(event["result"]) for event in tool_events if event["ok"]]
    return texts + [item["answer"] for item in earlier]


def keep_strong(evidence, min_score):
    if min_score is None:
        return evidence
    return [item for item in evidence if item["score"] is not None and item["score"] >= min_score]


async def run_specialist(name, spec, state, model, settings, client, run_config=None):
    allergens, ingredients = turn_exclusions(state, settings)
    excluded = excluded_recipes(ingredients, settings) if ingredients else set()
    args = (state.get("case") or {}).get("args") or {}
    earlier = state.get("notes", [])
    missing = None
    try:
        found = await find_evidence(spec, state, args, allergens, settings)
        evidence = [
            item
            for item in keep_strong(found, settings["retrieval"]["min_score"])
            if item.get("recipe_id") not in excluded
        ]
    except retrieve.CollectionMissing as error:
        evidence, missing = [], str(error)

    tool_events, down = [], False
    if spec["server"]:
        try:
            async with open_server(client, tools_for(spec, args)) as (tools, resources):
                evidence += resources
                if tools:
                    blocks = [evidence_block(evidence), team_notes_block(earlier)]
                    messages = specialist_messages(name, TOOL_TASK, state, args, settings, blocks)
                    rounds = settings["routing"]["max_tool_rounds"]
                    recipes = known_recipe_ids(state) - excluded
                    confirm = set(spec.get("confirm") or ()) | PANTRY_WRITES
                    tool_events = await use_tools(
                        model, messages, tools, allergens, spec["server"], rounds, run_config, recipes, confirm
                    )
        except Exception as error:
            leaves = leaf_errors(error)
            if not all(isinstance(leaf, RuntimeDown) or transport_lost(leaf) for leaf in leaves):
                raise
            if any(isinstance(leaf, RuntimeDown) for leaf in leaves):
                return {"notes": [note(name, personas.RUNTIME_DOWN)]}
            down = True
            tool_events = [tool_event(spec["server"], "connect", {}, "server not answering", 0.0, False)]

    update = {"evidence": evidence, "tool_events": tool_events}
    named = named_recipe(args.get("recipe_hint"), evidence, recipe_titles(settings["paths"]["recipes"]))
    # a named recipe is resolved by its title, not by how the model words its note (it handed off to Woody instead)
    if name == "jules" and named:
        update["active_recipe_id"] = named
        update["active_recipe_hint"] = recipe_key(args.get("recipe_hint"))
    pending = proposal(tool_events)
    if pending:
        # fixed text, not the model's: the 4b model said "I've added your milk" when nothing had run yet
        change = "; ".join(describe(call) for call in pending["calls"])
        sources = list(dict.fromkeys(f"{spec['server']}/{call['tool']}" for call in pending["calls"]))
        line = personas.PANTRY_PROPOSED.format(change=change)
        return {**update, "pending_pantry_change": pending, "notes": [note(name, line, sources=sources)]}
    # an add or a use with no proposal never reaches the model, which wrote "Milk added." (Codex review, 6 Dec)
    if name == "buzz" and args.get("pantry_action") in ("add", "use"):
        line = personas.SERVER_DOWN.format(server=spec["server"]) if down else personas.PANTRY_NO_CHANGE
        return {**update, "notes": [note(name, line)]}
    worked = [event for event in tool_events if event["ok"]]
    diets = set(turn_diets(state, args))
    # the pantry tool doesn't know diets, so "a quick vegan dinner" listed the pancakes as ready (6 Dec)
    off_diet = {recipe for recipe, tags in recipe_diets(settings["paths"]["recipes"]).items() if not diets <= tags}
    built = [built_text(event, excluded | off_diet) for event in worked]
    # lists are copied by code: the 4b model kept 1 of 6 soup items and called recipes short of items ready (6 Dec)
    if worked and all(built):
        sources = list(dict.fromkeys(f"{spec['server']}/{event['name']}" for event in worked))
        return {**update, "notes": [note(name, "\n".join(built), sources=sources)]}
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
    retries = settings["leads"]["json_retries"]
    try:
        parsed, reply, _ = await ask_json(model, messages, SpecialistReply, run_config, retries)
        sources_text = number_sources(state, args, evidence, tool_events, earlier)
        bad = ungrounded(parsed.answer, *sources_text) if parsed else []
        # PERSONAS rule 3: numbers come from tools; one correction, then the note isn't passed on
        if bad:
            retry = messages + [reply, HumanMessage(NUMBERS_RETRY.format(bad=", ".join(bad)))]
            parsed, _, _ = await ask_json(model, retry, SpecialistReply, run_config, retries)
            if parsed and ungrounded(parsed.answer, *sources_text):
                return {**update, "notes": [note(name, personas.NUMBERS_FAILED)]}
    except RuntimeDown:
        return {**update, "notes": [note(name, personas.RUNTIME_DOWN)]}
    if parsed is None:
        return {**update, "notes": [note(name, personas.SPECIALIST_FAILED)]}

    # the model often cites the recipe (r011) instead of the chunk (r011:ingredients); both are real evidence
    known = {item["id"] for item in evidence} | {item["recipe_id"] for item in evidence if item["recipe_id"]}
    known |= {f"{event['server']}/{event['name']}" for event in worked}
    sources = list(dict.fromkeys(source.strip("[]") for source in parsed.sources if source.strip("[]") in known))
    tool_numbers = set().union(*(numbers_in(str(event["result"])) for event in worked))
    # the 4b model forgets to cite the tool it used; a number from the result in the answer shows it used it
    if not sources and numbers_in(parsed.answer) & tool_numbers:
        sources = list(dict.fromkeys(f"{event['server']}/{event['name']}" for event in worked))
    handoff = [other for other in dict.fromkeys(parsed.handoff) if other != name]
    update["notes"] = [note(name, parsed.answer, parsed.flair, sources, handoff)]
    # a dish the user named but no title matched stays unresolved, so an unrelated citation can't stand in for it
    if name == "jules" and not named and not args.get("recipe_hint"):
        cited = cited_recipe_ids(evidence, sources)
        if cited:
            update["active_recipe_id"] = cited[0]
            # only a title found in code may stand for a named dish, not whatever the note cited
            update["active_recipe_hint"] = None
    return update


def make_node(name, models, settings, client, settings_hash):
    spec = settings["specialists"][name]

    async def node(state, config):
        run_config = with_metadata(config, node=name, persona=name, turn_id=state["turn_id"], config_hash=settings_hash)
        return await run_specialist(name, spec, state, models["specialist"], settings, client, run_config)

    node.__name__ = name
    return node
