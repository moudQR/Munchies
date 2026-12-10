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

from psychef import pantry, personas, retrieve, validate, vick
from psychef.config import ROOT
from psychef.ingest import DIET_KEYS
from psychef.leads import passed_on, turn_profile, user_block, with_metadata
from psychef.llm import RuntimeDown, ask_json, call_model
from psychef.numbers import numbers_in, ungrounded
from psychef.recipe import EU14
from psychef.state import Specialist, blocked_allergens

CONNECTION_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, ConnectionError)
# a pantry write runs only after a click, whatever a config.local.yaml says (Codex review, 6 Dec)
PANTRY_WRITES = {"add_item", "use_item"}
DIET_ORDER = ("vegan", "vegetarian", "gluten_free", "dairy_free", "nut_free")  # strictest first
DIET_ALLERGENS = {tag: keys for tag, _words, _alike, keys, _label in validate.DIET_RULES}
NUMBER_WORDS = {
    word: n for n, word in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)
}
COUNT = r"(\d+|" + "|".join(NUMBER_WORDS) + r")"
# words that may follow "for 4" and still leave it a number of servings ("for 4 please", "to four instead")
PLAIN_AFTER = "please|instead|now|then|thanks|thank|again|today|tonight|of|and|with"
# "6 servings", "4 people", "for 4", "scale it to six"; "for 4 cups" or "350F to 180 C" is a quantity, not servings
SERVINGS = re.compile(
    rf"\b{COUNT}\s+(?:servings?|portions?|people|persons?|guests?)\b"
    rf"|\b(?:serves?|feeds?|for|scaled?(?:\s+\w+){{0,4}}\s+to)\s+{COUNT}\b(?!\s*(?!(?:{PLAIN_AFTER})\b)[a-z°%])",
    re.IGNORECASE,
)
UNSURE_WRITE = "the connection dropped during this change: check the pantry before asking again"
# anything past the list or scale ("and what equipment do I need?") asks Jules something too (Codex, 9 Dec)
RECIPE_QUESTION = re.compile(
    r"\b(?:and|also|plus|then|what|which|how|why|when|where|who|tell|explain|steps?|method|instructions?|tips?)\b"
    r"|\b(?:equipment|tools?)\b",
    re.IGNORECASE,
)
LEAVE_OUT = {
    "shopping_list": "Buzz makes the shopping list from this recipe: answer the rest and leave the list out.",
    "scale": "Woody scales this recipe: answer the rest and leave the amounts out.",
}
HINT_FILLER = {"the", "my", "your", "dish", "recipe", "recipes"}
LISTED = "Code shows the user the list from {tools} as the tool gave it: answer only the rest and leave that list out."
OVEN_TEMPERATURE = re.compile(
    r"\bgas(?:\s+mark)?\s*(\d+(?:\.\d+)?)"
    r"|(\d+(?:\.\d+)?)\s*(?:°|º|degrees?)?\s*(c|f|celsius|fahrenheit)\b(\s*fan)?"
    r"|\bfan(?:\s+oven)?\s*(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
SWAP_ASK = re.compile(r"\b(?:instead of|in place of|substitut\w*|swap\w*|replac\w*|alternatives?)\b", re.IGNORECASE)
ITEM_PARTS = re.compile(r",|&|/|\band\b|\bor\b")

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

CLAIM_RETRY = """You wrote an allergy or safety claim: "{claim}". Only the guards write that text, never a specialist.
Keep the dish's name and the facts from the EVIDENCE, leave the claim out. Send the corrected JSON only."""

SECOND_LOOK = """Your tools answered: {tools}. Read their TOOL RESULTS again. If one of them answers your part of the
USER's question, answer from it, copy its numbers exactly and put it in sources. Only if none of them answers it,
send your nothing-found line again. Send the JSON only."""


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


# "quick question" isn't a request for a quick recipe
QUICK = re.compile(r"\b(?:quick(?!\s+question)|quickly|fast|speedy|hurry)\b", re.IGNORECASE)


def filtered_block(blocked, diets, slow, settings):
    rules = []
    if blocked:
        rules.append("contains " + " or ".join(item.replace("_", " ") for item in blocked))
    if diets:
        rules.append("isn't " + " and ".join(diet.replace("_", "-") for diet in sorted(diets)))
    if slow:
        rules.append(f"takes more than {settings['corpus']['quick_max_min']} minutes in total")
    if not rules:
        return None
    removed = ", or that ".join(rules)
    line = f"Code already removed every recipe that {removed}. Every recipe in EVIDENCE fits all of that."
    return f"FILTERED:\n<<<\n{line}\n>>>"


def stems(text):
    words = []
    for word in re.findall(r"[a-z]+", text.lower()):
        # one form for singular and plural: raspberry/raspberries -> raspberri, banana/bananas -> banana
        if word.endswith("ies") and len(word) > 4:
            word = word[:-3] + "i"
        elif word.endswith("ie"):
            word = word[:-1]
        elif word.endswith("y") and len(word) > 2 and word[-2] not in "aeiou":
            word = word[:-1] + "i"
        elif word.endswith(("oes", "ches", "shes", "xes", "sses")):
            word = word[:-2]
        elif word.endswith("s") and not word.endswith(("ss", "us", "is")) and len(word) > 3:
            word = word[:-1]
        words.append(word)
    return " ".join(words)


@functools.lru_cache
def recipe_words(folder):
    recipes, _ = validate.load_recipes(ROOT / folder)
    return {
        recipe.id: " | ".join(stems(text) for text in [recipe.title, *(i.item for i in recipe.ingredients)])
        for recipe in recipes
    }


@functools.lru_cache
def recipe_minutes(folder):
    recipes, _ = validate.load_recipes(ROOT / folder)
    return {recipe.id: recipe.time.total_min for recipe in recipes}


@functools.lru_cache
def recipe_diets(folder):
    recipes, _ = validate.load_recipes(ROOT / folder)
    return {recipe.id: {key for key in DIET_KEYS if getattr(recipe.diet, key)} for recipe in recipes}


@functools.lru_cache
def recipe_allergens(folder, terms_path):
    recipes, _ = validate.load_recipes(ROOT / folder)
    terms = allergen_terms(terms_path)
    found = {}
    for recipe in recipes:
        found[recipe.id] = {key: [] for key in recipe.allergens}
        for ingredient in recipe.ingredients:
            for key in pantry.item_allergens(ingredient.item, terms) & set(recipe.allergens):
                found[recipe.id][key].append(ingredient.item)
    return found


def allergen_list(keys, carriers):
    named = []
    for key in sorted(keys):
        named.append(key.replace("_", " ") + (f" ({', '.join(carriers[key])})" if carriers[key] else ""))
    return ", ".join(named)


def left_out(hint, settings, allergens, ingredients, diets):
    folder = settings["paths"]["recipes"]
    titles = recipe_titles(folder)
    recipe = title_match(hint, sorted(titles), titles)
    if not recipe:
        return None
    labels = {tag: label for tag, _words, _alike, _keys, label in validate.DIET_RULES}
    carriers = recipe_allergens(folder, settings["paths"]["allergens"])[recipe]
    why, told = [], set()
    for diet in sorted(set(diets) - recipe_diets(folder)[recipe]):
        bad = set(carriers) & DIET_ALLERGENS.get(diet, set())
        told |= bad
        why.append(f"it isn't {labels[diet]}" + (f", it contains {allergen_list(bad, carriers)}" if bad else ""))
    if bad := (set(carriers) & set(allergens)) - told:
        why.append(f"it contains {allergen_list(bad, carriers)}")
    text = recipe_words(folder)[recipe]
    why += [f"it has {word}" for word in ingredients if any(p.search(text) for p in ingredient_patterns([word]))]
    return (recipe, titles[recipe], "; ".join(why)) if why else None


def turn_diets(state, args):
    saved = [diet for diet in state["profile"]["diets"] if diet in DIET_KEYS]
    # a diet said in chat filters this turn like an allergy does; only the click saves it ("I'm vegan", 8 Dec)
    change = (state.get("case") or {}).get("profile_change") or {}
    said = re.sub(r"[\s-]+", "_", (change.get("item") or "").strip().lower())
    if change.get("action") == "add" and change.get("kind") == "diet" and said in DIET_KEYS:
        saved.append(said)
    return sorted(set(args.get("diet") or ()) | set(saved))


def transport_lost(error):
    if isinstance(error, McpError):
        # MCP 1.30's HTTP client reports an expired session (a 404) as code 32600 "Session terminated"
        expired = error.error.code == 32600 and "terminated" in error.error.message.lower()
        return expired or error.error.code in (CONNECTION_CLOSED, httpx.codes.REQUEST_TIMEOUT)
    return isinstance(error, CONNECTION_ERRORS)


@functools.lru_cache
def recipe_titles(folder):
    recipes, _ = validate.load_recipes(ROOT / folder)
    return {recipe.id: recipe.title for recipe in recipes}


def words(text):
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def title_key(text):
    # the router writes "silken tofu dish" for the silken tofu, so filler words don't count on either side
    return " ".join(word for word in words(text).split() if word not in HINT_FILLER)


def title_match(hint, ids, titles):
    key = title_key(hint)
    if not key:
        return None
    exact = [recipe for recipe in ids if title_key(titles.get(recipe)) == key]
    partial = [recipe for recipe in ids if f" {key} " in f" {title_key(titles.get(recipe))} "]
    # "pancakes" fits two titles, so it names nothing; "thin pancakes" names r011
    return exact[0] if exact else partial[0] if len(partial) == 1 else None


def named_recipe(hint, evidence, titles):
    found = sorted({item["recipe_id"] for item in evidence if item.get("recipe_id")})
    return title_match(hint, found, titles)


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


def screened_resource(text):
    # stored pantry text is data, not orders: an item that reads like an instruction never reaches a prompt (Codex)
    try:
        items = json.loads(text)
    except ValueError:
        return "[]" if vick.screened(text) else text
    if not isinstance(items, list):
        return "[]" if vick.screened(text) else text
    kept = [item for item in items if not vick.screened(json.dumps(item))]
    return text if len(kept) == len(items) else json.dumps(kept)


def resource_evidence(server, blob):
    uri = blob.metadata["uri"]
    return {
        "id": str(uri),
        "collection": server,
        "recipe_id": None,
        "section": None,
        "score": 1.0,
        "rerank_score": None,
        "text": screened_resource(blob.as_string()),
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
        keys |= {item} if item in EU14 else pantry.item_allergens(item, terms)
        # one item can name several ("sesame and banana"): a known allergen mustn't hide the other one
        for part in item_parts(item)[1:] or [item]:
            mapped = {part} if part in EU14 else pantry.item_allergens(part, terms)
            keys |= mapped
            # an ingredient outside the EU 14 (kiwi, banana) has no metadata filter, so recipes are checked by name
            if part and not mapped:
                ingredients.add(part)
    return sorted(keys), sorted(ingredients)


def item_parts(item):
    item = item.strip().lower()
    parts = [part.strip() for part in ITEM_PARTS.split(item) if part.strip()]
    return list(dict.fromkeys([item, *parts])) if len(parts) > 1 else [item]


def ingredient_patterns(ingredients):
    return [re.compile(rf"\b{re.escape(stems(word))}\b") for word in ingredients if stems(word)]


def mentions(data, patterns):
    text = stems(json.dumps(data))
    return any(pattern.search(text) for pattern in patterns)


def excluded_recipes(ingredients, settings):
    words = recipe_words(settings["paths"]["recipes"])
    patterns = ingredient_patterns(ingredients)
    return {recipe for recipe, text in words.items() if any(pattern.search(text) for pattern in patterns)}


def slow_recipes(state, settings):
    if not QUICK.search(state["question"]):
        return set()
    limit = settings["corpus"]["quick_max_min"]
    return {recipe for recipe, minutes in recipe_minutes(settings["paths"]["recipes"]).items() if minutes > limit}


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


def recipe_refusal(tool, args, recipes):
    found = ", ".join(sorted(recipes)) or "none"
    # scale_recipe takes one id, shopping_list a list: both may only use recipes found this turn
    if "recipe_id" in tool.args:
        wanted = args.get("recipe_id")
        if not isinstance(wanted, str) or wanted not in recipes:
            return f"Not a recipe found this turn: {wanted!r}. Found this turn: {found}."
    if "recipe_ids" in tool.args:
        wanted = args.get("recipe_ids")
        if not isinstance(wanted, list) or not wanted or not all(isinstance(recipe, str) for recipe in wanted):
            return f"recipe_ids must be a list of recipe ids. Found this turn: {found}."
        unknown = [recipe for recipe in wanted if recipe not in recipes]
        if unknown:
            return f"Not a recipe found this turn: {unknown}. Found this turn: {found}."
    return None


def servings_refusal(tool, args, asked):
    wanted = args.get("servings")
    if "servings" not in tool.args or wanted is None:
        return None
    said = numbers_in(str(wanted))
    # "how much flour in the pancakes?" came back scaled to 4 servings nobody asked for (8 Dec)
    if said and said <= set(asked):
        return None
    return f"servings={wanted!r} isn't a number of servings the user asked for: leave servings out."


def oven_temperatures(texts):
    found = set()
    for text in texts:
        for gas, degrees, scale, fan, fan_first in OVEN_TEMPERATURE.findall(text):
            if gas:
                found.add((float(gas), "gas"))
            elif fan_first:
                found.add((float(fan_first), "fan_c"))
            else:
                mode = "f" if scale.lower().startswith("f") else "fan_c" if fan else "c"
                found.add((float(degrees), mode))
    return frozenset(found)


def said_temperatures(state, evidence):
    texts = [str(message.content) for message in state.get("messages", []) if isinstance(message, HumanMessage)]
    return oven_temperatures([state["question"], *texts, *(item["text"] for item in evidence)])


def temperature_refusal(tool, args, temperatures):
    wanted = args.get("temp")
    if "temp" not in tool.args or wanted is None:
        return None
    # Woody fed convert's 473.2 ml into oven_convert (A22); "200 g" or a °F read as °C isn't one either (Codex, 9 Dec)
    try:
        if (float(wanted), str(args.get("from_mode"))) in temperatures:
            return None
    except (TypeError, ValueError):
        pass
    return (
        f"temp={wanted!r} from_mode={args.get('from_mode')!r} isn't a temperature the user or the evidence gave "
        "on that scale: only convert one from the question."
    )


def servings_in(text):
    found = set()
    for match in SERVINGS.finditer(text or ""):
        count = (match[1] or match[2]).lower()
        found.add(str(NUMBER_WORDS[count]) if count in NUMBER_WORDS else format(float(count), "g"))
    return found


def said_servings(state, args):
    # only servings the user wrote count, not the router's CASE nor "4 cups" from earlier (Codex, 8 Dec)
    now = servings_in(state["question"])
    hint = recipe_key(args.get("recipe_hint"))
    # "actually, for two" replaces the 6 said before; only with none now may a same-dish follow-up use the last message
    if now or (hint is not None and hint != state.get("active_recipe_hint")):
        return now
    users = [str(m.content) for m in state.get("messages", []) if isinstance(m, HumanMessage)]
    return set().union(*(servings_in(text) for text in users[-2:-1]))


def handed_on(state, args):
    if args.get("pantry_action") == "shopping_list":
        return "shopping_list"
    routed = (state.get("case") or {}).get("specialists") or []
    # servings the user wrote, with Woody routed this turn, is a scale request: his scale_recipe does it
    return "scale" if "woody" in routed and said_servings(state, args) else None


def without_excluded(message, patterns):
    # the server checks the EU 14 only: "banana" from an allergy outside them is taken out here (Codex, 8 Dec)
    try:
        data = json.loads(text_of(message))
        options = data["substitutes"]
        data["substitutes"] = [option for option in options if not mentions(option, patterns)]
        data["removed_for_other_allergies"] = len(options) - len(data["substitutes"])
        text, status = json.dumps(data, ensure_ascii=False), "success"
    except (ValueError, TypeError, KeyError):
        text, status = "This result couldn't be checked against the user's allergies, so it isn't shown.", "error"
    return ToolMessage(text, tool_call_id=message.tool_call_id, status=status)


def takes_list(tool, name):
    schema = tool.args.get(name) or {}
    return any(option.get("type") == "array" for option in schema.get("anyOf", [schema]))


async def call_tool(
    tool,
    call,
    allergens,
    server,
    recipes=frozenset(),
    confirm=(),
    diets=(),
    asked=frozenset(),
    patterns=(),
    temperatures=frozenset(),
    said="",
):
    args = dict(call["args"])
    if tool is None:
        return refused(server, call, args, f"There is no tool called {call['name']}.")
    # a write never runs from the model: it becomes a proposal the user confirms in the UI (AGENT_SPEC §5)
    if tool.name in confirm:
        # an item name that reads like an instruction is never stored, so it can't come back as pantry text later
        if vick.screened(json.dumps(args)):
            return refused(server, call, args, "That item text isn't accepted.")
        text = "Proposed to the user; it runs only after they click Confirm."
        message = ToolMessage(text, tool_call_id=call["id"])
        return message, tool_event(server, tool.name, args, text, 0.0, True, kind="proposal")
    if "allergens" in tool.args:
        args["allergens"] = list(allergens)
    # the turn's diets filter in code: the strictest goes in as the tool's one diet, every diet's allergens join it
    strictest = next((diet for diet in DIET_ORDER if diet in diets), None)
    if "diet" in tool.args and strictest:
        # can_make takes every diet as a list, substitute takes one; a string sent to can_make failed (10 Dec)
        args["diet"] = [diet for diet in DIET_ORDER if diet in diets] if takes_list(tool, "diet") else strictest
        if "allergens" in tool.args:
            extra = {key for diet in diets for key in DIET_ALLERGENS.get(diet, ())}
            args["allergens"] = sorted(set(args["allergens"]) | extra)
    elif "diet" in tool.args:
        # the request sets the filters, not the model: an unasked "vegan" turned a ready recipe into "nothing" (Codex)
        args["diet"] = None
    if "exclude_ingredients" in tool.args:
        args["exclude_ingredients"] = [
            item for item in args.get("exclude_ingredients") or [] if stems(item) and stems(item) in stems(said)
        ]
    if "exclude_recipe_ids" in tool.args:
        args["exclude_recipe_ids"] = []
    # "a shopping list for 4 people" with servings left out came back for the recipe's own 2 (Codex, 8 Dec)
    if "servings" in tool.args and args.get("servings") is None and len(asked) == 1:
        args["servings"] = int(float(next(iter(asked))))
    # only recipes Jules found this turn (or the one we're on) may be used; the 4b model guessed r011 for a soup
    problem = (
        recipe_refusal(tool, args, recipes)
        or servings_refusal(tool, args, asked)
        or temperature_refusal(tool, args, temperatures)
    )
    if problem:
        return refused(server, call, args, problem)
    start = time.perf_counter()
    message = await tool.ainvoke({"type": "tool_call", "id": call["id"], "name": tool.name, "args": args})
    ms = round((time.perf_counter() - start) * 1000, 1)
    if patterns and tool.name == "substitute" and message.status != "error":
        message = without_excluded(message, patterns)
    return message, tool_event(server, tool.name, args, text_of(message), ms, message.status != "error")


async def use_tools(
    model,
    messages,
    tools,
    allergens,
    server,
    rounds,
    run_config,
    recipes=frozenset(),
    confirm=(),
    diets=(),
    asked=frozenset(),
    patterns=(),
    temperatures=frozenset(),
    said="",
):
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
            tool = by_name.get(call["name"])
            message, event = await call_tool(
                tool, call, allergens, server, recipes, confirm, diets, asked, patterns, temperatures, said
            )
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


def gave_up(answer):
    return personas.is_failure_line(answer) or answer in personas.NOTHING_FOUND.values()


def passed_to_team(answer):
    # "Woody has the scaled amounts" told Woody the work was done: he wrote "the amounts are ready" and none (9 Dec)
    return not gave_up(answer) and not answer.startswith(personas.RECIPE_FOUND.split("{")[0])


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
    system = personas.system_prompt(
        name,
        task,
        False,
        turn_profile(state),
        use_card=settings["personas"]["cards"],
        canary=settings["guards"]["canary"],
    )
    # each desk sees only its own case fields: Jules read servings=4 and refused the soup "because it serves 2"
    keys = settings["specialists"][name].get("case_args")
    content = "\n\n".join([*blocks, case_line(args, state, keys), user_block(state["question"])])
    return [SystemMessage(system), HumanMessage(content)]


async def find_evidence(spec, state, args, allergens, settings, k=None):
    if not spec["collection"]:
        return []
    query = " ".join(part for part in (args.get("recipe_hint"), state["question"]) if part)
    return await asyncio.to_thread(
        retrieve.retrieve,
        collection_name(spec, settings),
        query,
        k or settings["retrieval"]["top_k"],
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


@functools.lru_cache
def recipe_items(folder):
    recipes, _ = validate.load_recipes(ROOT / folder)
    return {recipe.id: frozenset(validate.normalise(item.item) for item in recipe.ingredients) for recipe in recipes}


def alias_risky(patterns, settings):
    if not patterns:
        return set()
    # the pantry counts stock "cherry tomato" toward "tomato" and knows only the EU 14, so its result can't show it
    aliases = settings["mcp"]["pantry_aliases"]
    risky = {item for item, names in aliases.items() if any(mentions(name, patterns) for name in names)}
    return {recipe for recipe, items in recipe_items(settings["paths"]["recipes"]).items() if items & risky}


def shopping_text(event, patterns=(), risky=frozenset()):
    # anything unexpected in the result falls back to the model's own answer
    try:
        data, args = json.loads(event["result"]), event["args"]
        # the pantry may fill "tomatoes" from stock "cherry tomatoes": a short list shows it, a fully covered one can't
        if mentions(data["items"], patterns) or set(args["recipe_ids"]) & risky:
            return personas.SHOPPING_EXCLUDED
        return shopping_lines(data, args.get("servings"), len(args["recipe_ids"]))
    except (ValueError, TypeError, KeyError):
        return None


def shopping_lines(data, servings, requested):
    items, refused = data["items"], data["refused"]

    def amount(item):
        return f"{format(item['qty'], 'g')} {item['unit']} {item['item']}"

    # every recipe was left out, so there is no list and nothing is "covered"
    if refused and len(refused) >= requested:
        return refused_line(refused)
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
        lines.append(refused_line(refused))
    return "\n".join(lines)


def refused_line(refused):
    titles = "; ".join(f"{item['title']} ({', '.join(item['allergens'])})" for item in refused)
    return personas.SHOPPING_REFUSED.format(recipes=titles) if refused else None


def can_make_text(event, excluded, patterns=()):
    try:
        result = json.loads(event["result"])
        result = result["result"] if isinstance(result, dict) else result
        recipes = [r for r in result if r["recipe_id"] not in excluded and not mentions(r, patterns)]
        ready = [recipe["title"] for recipe in recipes if not recipe["missing"]]
        short = [
            f"{recipe['title']} (missing {', '.join(recipe['missing'])})" for recipe in recipes if recipe["missing"]
        ]
    except (ValueError, TypeError, KeyError):
        return None
    lines = [personas.CAN_MAKE_READY.format(recipes="; ".join(ready))] if ready else []
    if short:
        lines.append(personas.CAN_MAKE_SHORT.format(recipes="; ".join(short)))
    # the server sends only its closest few, so when the filter removed them all, others may still fit
    if not lines and result:
        return personas.CAN_MAKE_FILTERED
    return "\n".join(lines) or personas.CAN_MAKE_NONE


def scaled_item(row):
    prep = f", {row['prep']}" if row["prep"] else ""
    if row["qty"] is None:
        return f"{row['item']} {row['unit'].replace('_', ' ')}{prep}"
    unit = "" if row["unit"] == "piece" else f" {row['unit']}"
    return f"{format(row['qty'], 'g')}{unit} {row['item']}{prep}"


def scale_text(event):
    # Woody's own sentence was "the scaled amounts are ready" with no amounts in it (A17, 9 Dec)
    try:
        data = json.loads(event["result"])
        head = personas.SCALED.format(
            servings=data["servings_to"],
            title=data["title"],
            factor=format(data["factor"], "g"),
            servings_from=data["servings_from"],
        )
        items = "; ".join(scaled_item(row) for row in data["ingredients"])
        notes = list(data["notes"].values())
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    return "\n".join([head, items, *notes])


def built_text(event, excluded, patterns=(), risky=frozenset()):
    if event["name"] == "shopping_list":
        return shopping_text(event, patterns, risky)
    if event["name"] == "scale_recipe":
        return scale_text(event)
    if event["name"] == "can_make":
        # "ready" may rest on stock the user avoids, counted by an alias
        return can_make_text(event, excluded | risky, patterns)
    return None


def proposal(events):
    calls = [{"tool": event["name"], "args": event["args"]} for event in events if event["kind"] == "proposal"]
    # the id lets Confirm check it runs the proposal the user saw, not a newer one
    return {"id": uuid.uuid4().hex[:8], "server": events[0]["server"], "calls": calls} if calls else None


def number_sources(state, evidence, tool_events, earlier):
    # what the user wrote counts, the router's CASE doesn't: an invented servings=8 let "serves 8" through (Codex)
    texts = [state["question"], *(str(m.content) for m in state.get("messages", []) if isinstance(m, HumanMessage))]
    texts += [item["text"] for item in evidence]
    # a failed call proves nothing, so its arguments can't vouch for a number
    texts += [json.dumps(event["args"]) + " " + str(event["result"]) for event in tool_events if event["ok"]]
    return texts + [item["answer"] for item in earlier]


async def grounded_reply(model, messages, sources_text, run_config, retries):
    parsed, reply, _ = await ask_json(model, messages, SpecialistReply, run_config, retries)
    bad = ungrounded(parsed.answer, *sources_text) if parsed else []
    claims = personas.safety_claims(parsed.answer) if parsed else []
    # PERSONAS rules 3 and 4: one correction; numbers still wrong drop the note, a claim left is cut in `settled`
    if bad or claims:
        fixes = [NUMBERS_RETRY.format(bad=", ".join(bad))] if bad else []
        fixes += [CLAIM_RETRY.format(claim=" ".join(claims))] if claims else []
        retry = messages + [reply, HumanMessage("\n".join(fixes))]
        parsed, reply, _ = await ask_json(model, retry, SpecialistReply, run_config, retries)
        if parsed and ungrounded(parsed.answer, *sources_text):
            return None, reply, personas.NUMBERS_FAILED
    return parsed, reply, None if parsed else personas.SPECIALIST_FAILED


def computed_by(answer, worked):
    said = numbers_in(answer)
    return [e for e in worked if said & (numbers_in(str(e["result"])) - numbers_in(json.dumps(e["args"])))]


def settled(name, parsed, evidence, worked):
    # the model often cites the recipe (r011) instead of the chunk (r011:ingredients); both are real evidence
    known = {item["id"] for item in evidence} | {item["recipe_id"] for item in evidence if item["recipe_id"]}
    known |= {f"{event['server']}/{event['name']}" for event in worked}
    sources = list(dict.fromkeys(source.strip("[]") for source in parsed.sources if source.strip("[]") in known))
    answer = personas.without_safety_claims(parsed.answer)
    if not answer:
        return personas.NOTHING_FOUND[name], []
    # an uncited tool is shown by a number it worked out, in the text left after claims are cut (Codex, 9 Dec)
    if not sources:
        sources = list(dict.fromkeys(f"{e['server']}/{e['name']}" for e in computed_by(answer, worked)))
    # an answer without a valid source is never published: card, lead and teammates all get the fixed line
    return passed_on({"agent": name, "answer": answer, "sources": sources}), sources


def keep_strong(evidence, min_score):
    if min_score is None:
        return evidence
    return [item for item in evidence if item["score"] is not None and item["score"] >= min_score]


async def run_specialist(name, spec, state, model, settings, client, run_config=None):
    allergens, ingredients = turn_exclusions(state, settings)
    excluded = excluded_recipes(ingredients, settings) if ingredients else set()
    patterns = ingredient_patterns(ingredients)
    args = (state.get("case") or {}).get("args") or {}
    diets = set(turn_diets(state, args))
    # the pantry tool doesn't know diets, so "a quick vegan dinner" listed the pancakes as ready (6 Dec)
    off_diet = {recipe for recipe, tags in recipe_diets(settings["paths"]["recipes"]).items() if not diets <= tags}
    # "quick" is DATA_SPEC's 20 minutes; it only narrows a search, never a recipe the user named
    searching = name in ("jules", "buzz") and not args.get("recipe_hint")
    slow = slow_recipes(state, settings) if searching else set()
    # a teammate's give-up isn't news: after Jules's "not in our files" Despereaux dropped his own pan_scale (8 Dec)
    earlier = [item for item in state.get("notes", []) if passed_to_team(item["answer"])]
    missing = None
    try:
        top_k = settings["retrieval"]["top_k"]
        # a quick search fetches more, so the slow recipes it drops don't leave the quick ones out
        found = await find_evidence(
            spec, state, args, allergens, settings, settings["retrieval"]["quick_top_k"] if slow else top_k
        )
        # a knowledge chunk like "mashed banana, 60 g per egg" belongs to no recipe, so it's checked by its words
        evidence = [
            item
            for item in keep_strong(found, settings["retrieval"]["min_score"])
            if item.get("recipe_id") not in excluded | slow and not mentions(item["text"], patterns)
        ][:top_k]
    except retrieve.CollectionMissing as error:
        evidence, missing = [], str(error)

    turn_recipes = known_recipe_ids(state)
    # the active recipe no longer fits ("make that a vegan list" after the pancakes): no list, a fixed line
    if (
        name == "buzz"
        and args.get("pantry_action") == "shopping_list"
        and turn_recipes
        and not turn_recipes - excluded - off_diet
    ):
        return {"evidence": evidence, "tool_events": [], "notes": [note(name, personas.SHOPPING_NOT_ALLOWED)]}

    tool_events, down = [], False
    if spec["server"]:
        try:
            async with open_server(client, tools_for(spec, args)) as (tools, resources):
                evidence += resources
                if tools:
                    blocks = [evidence_block(evidence), team_notes_block(earlier)]
                    messages = specialist_messages(name, TOOL_TASK, state, args, settings, blocks)
                    rounds = settings["routing"]["max_tool_rounds"]
                    recipes = turn_recipes - excluded - off_diet
                    confirm = set(spec.get("confirm") or ()) | PANTRY_WRITES
                    tool_events = await use_tools(
                        model,
                        messages,
                        tools,
                        allergens,
                        spec["server"],
                        rounds,
                        run_config,
                        recipes,
                        confirm,
                        sorted(diets),
                        said_servings(state, args),
                        patterns,
                        said_temperatures(state, evidence),
                        state["question"],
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
    # "is the shakshuka ok for a dairy-free friend?": the filter removed it, and "not in our files" was false (q_aa04)
    hint = args.get("recipe_hint")
    gone = left_out(hint, settings, allergens, ingredients, diets) if name == "jules" and hint and not named else None
    if gone:
        recipe, title, why = gone
        line = personas.RECIPE_LEFT_OUT.format(title=title, why=why)
        # "what instead of soy sauce?" still needs an answer: Woody's checked substitute tool gives it (Codex, 9 Dec)
        routed = (state.get("case") or {}).get("specialists") or []
        swap = ["woody"] if SWAP_ASK.search(state["question"]) and "woody" not in routed else []
        return {**update, "notes": [note(name, line, sources=[recipe], handoff=swap)]}
    part = handed_on(state, args)
    # a list or scale request only needs Jules to find the recipe: he wrote "can't for 4" on his card (A17, A20)
    if name == "jules" and named and part and not RECIPE_QUESTION.search(state["question"]):
        title = recipe_titles(settings["paths"]["recipes"])[named]
        teammate, what = personas.HANDED_ON[part]
        line = personas.RECIPE_FOUND.format(title=title, teammate=teammate, part=what)
        return {**update, "notes": [note(name, line, sources=[named])]}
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
    risky = alias_risky(patterns, settings)
    built = [built_text(event, excluded | off_diet | slow, patterns, risky) for event in worked]
    # one list per call the request sets, the first one's: the filters are code's, so a repeat adds nothing (10 Dec)
    kept = {}
    for event, text in zip(worked, built, strict=True):
        if text:
            kept.setdefault((event["name"], json.dumps(event["args"], sort_keys=True)), text)
    lists = list(dict.fromkeys(kept.values()))
    listed = list(dict.fromkeys(f"{spec['server']}/{tool}" for tool, _ in kept))
    # lists are copied by code: the 4b model kept 1 of 6 soup items and called recipes short of items ready (6 Dec)
    if worked and all(built):
        return {**update, "notes": [note(name, "\n".join(lists), sources=listed)]}
    if not evidence and (down or not worked):
        if down:
            line = personas.SERVER_DOWN.format(server=spec["server"])
        elif missing:
            line = personas.NOT_INDEXED.format(collection=missing)
        else:
            line = personas.NOTHING_FOUND[name]
        return {**update, "notes": [note(name, line)]}

    task = SPECIALIST_TASK.format(nothing_found=personas.NOTHING_FOUND[name])
    # a list or scale plus a cooking question keeps Jules's answer; only the prompt can keep that part out of it
    if name == "jules" and part:
        task += "\n" + LEAVE_OUT[part]
    if lists:
        task += "\n" + LISTED.format(tools=", ".join(listed))
    blocks = [evidence_block(evidence), tool_block(tool_events), team_notes_block(earlier)]
    # the filters ran in code; unsaid, the 4b model refused r007 for an allergy said only in chat (6 Dec)
    filtered = filtered_block([*allergens, *ingredients], diets, slow, settings)
    if spec["collection"] == "recipes" and filtered:
        blocks.append(filtered)
    messages = specialist_messages(name, task, state, args, settings, blocks)
    retries = settings["leads"]["json_retries"]
    sources_text = number_sources(state, evidence, tool_events, earlier)
    try:
        parsed, reply, failed = await grounded_reply(model, messages, sources_text, run_config, retries)
        answer, sources = settled(name, parsed, evidence, worked) if parsed else (failed, [])
        # the 4b model gave up next to a tool result that answered it (sauerkraut); a question with numbers is a sum
        if worked and answer == personas.NOTHING_FOUND[name] and numbers_in(state["question"]):
            tools = ", ".join(dict.fromkeys(f"{event['server']}/{event['name']}" for event in worked))
            look = messages + [reply, HumanMessage(SECOND_LOOK.format(tools=tools))]
            again, _, _ = await grounded_reply(model, look, sources_text, run_config, retries)
            # it only counts with a number the tool worked out: a "why" answer citing convert stays a give-up (8 Dec)
            if again and computed_by(personas.without_safety_claims(again.answer), worked):
                parsed = again
                answer, sources = settled(name, parsed, evidence, worked)
    except RuntimeDown:
        return {**update, "notes": [note(name, personas.RUNTIME_DOWN)]}
    if parsed is None:
        return {**update, "notes": [note(name, "\n".join(lists), sources=listed) if lists else note(name, failed)]}

    # "not in our files" is false once code found the title: the 4b model gave up on a recipe with no flour (q_aa01)
    if name == "jules" and named and answer == personas.NOTHING_FOUND[name]:
        title = recipe_titles(settings["paths"]["recipes"])[named]
        answer, sources = personas.RECIPE_SILENT.format(title=title), [named]
    handoff = [other for other in dict.fromkeys(parsed.handoff) if other != name]
    flair = personas.without_safety_claims(parsed.flair) if answer == parsed.answer else ""
    # a list built next to another tool's result stays the code's copy; the model only adds the rest (Codex, 9 Dec)
    if lists:
        answer = "\n".join([*lists, *([] if gave_up(answer) else [answer])])
        sources, flair = list(dict.fromkeys([*listed, *sources])), ""
    update["notes"] = [note(name, answer, flair, sources, handoff)]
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
