import re
import uuid
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from psychef import personas
from psychef.llm import RuntimeDown, ask_json
from psychef.numbers import numbers_in, spelled_quantities, ungrounded
from psychef.state import Specialist

SWAP = re.compile(r"\b(?:instead of|substitut\w*|swap\w*|replace\w*|in place of|alternative to)\b", re.IGNORECASE)
SWAP_OBJECT = r"(?:substitut\w*|swap\w*|replace\w*|alternative\w*|instead|in place|to use)"
# "suggest a substitute" asks Woody only, "recommend something vegan" asks Jules too (two Codex reviews, 8 Dec)
RECIPE_ASK = re.compile(
    r"\b(?:recipes?|dinner|lunch|breakfast|meal|dish|ideas?|what (?:can|should) i (?:make|cook)|something to cook)\b"
    rf"|\b(?:suggest|recommend)\s+(?:me\s+)?(?:something|anything|an?|some)\s+(?!{SWAP_OBJECT}\b)\w+",
    re.IGNORECASE,
)

ROUTING_TASK = """ROUTING: decide who works this case.
Pick the specialists whose domain the question needs (at most 4) and fill args.
When no specialist is needed (small talk, thanks, a clarifying question), answer yourself in reply.
- jules: find, explain or compare a recipe from our files; cook-along step by step; a recipe's diet tags and allergens
- despereaux: baking and pastry: bread, cakes, cookies, pastry, yeast, sourdough, custards, chocolate, baking problems
- henry: savoury cooking technique, grilling and BBQ, fishing from catch to plate (set args.area)
- woody: convert units, scale a recipe, brines, cures and pickling ratios; substitutes ("what can I use instead of
  X?", a swap for an allergy or a diet): no recipe needed, so no jules unless a dish is named
- buzz: what is in the pantry, adding or using items, what can I make, shopping lists
  (set args.pantry_action: list, expiring, can_make, shopping_list, add or use)
- madeleine: nutrition and calories, diets explained, what is on the user's profile
- lassiter: food safety: safe temperatures, storage and leftovers, cross-contamination, natural toxins, preserving
Specialists see only this message and args, not the earlier turns. For a follow-up ("and in liters?"), write in args
what it refers to from the earlier turns: amount, unit and ingredient in conversion, the recipe's name in recipe_hint.
If the user says they or a guest have an allergy, intolerance, diet or dislike, put it in profile_change (action add).
Never remove anything from the profile.
Leave reply null when you pick specialists."""

ANSWER_TASK = """ANSWER: write the main answer for the user from your team's NOTES only.
Put the point first and keep it short: a few sentences or a short numbered list. When a note holds a list
(a shopping list, steps, recipes), copy the whole list with its numbers as written; never shorten it to
"the team has a list".
Don't name your teammates in the answer: list who helped in credits, the app shows their cards.
If the notes found nothing, say so with your nothing-found line: "{nothing_found}"."""

SWITCH = {
    "gus": re.compile(r"^\W*(gus|burton)\W+(take over|you'?re up|your turn)\b\W*", re.IGNORECASE),
    "shawn": re.compile(r"^\W*shawn\W+(take over|you'?re up|your turn)\b\W*", re.IGNORECASE),
}


def turn_profile(state):
    # an allergy said this turn already filters (specialists.turn_exclusions), so prompts show it too; nothing is saved
    profile = state["profile"]
    change = (state.get("case") or {}).get("profile_change") or {}
    kind = {"allergy": "allergies", "intolerance": "intolerances", "diet": "diets"}.get(change.get("kind"))
    if change.get("action") != "add" or not kind or not change.get("item"):
        return profile
    return {**profile, kind: [*profile[kind], change["item"]]}


class RouteArgs(BaseModel):
    recipe_hint: str | None = None
    diet: list[Literal["vegetarian", "vegan", "gluten_free", "dairy_free", "nut_free"]] = Field(default_factory=list)
    servings: int | None = None
    conversion: str | None = None
    pantry_action: Literal["list", "expiring", "add", "use", "can_make", "shopping_list"] | None = None
    area: Literal["technique", "grilling", "fishing"] | None = None


class ProfileChange(BaseModel):
    action: Literal["add"]
    kind: Literal["allergy", "intolerance", "diet", "dislike"]
    item: str = Field(min_length=1, max_length=100, pattern=r"\S")
    scope: Literal["always", "this_session"]


class Route(BaseModel):
    specialists: list[Specialist]
    args: RouteArgs
    reply: str | None
    profile_change: ProfileChange | None


class LeadReply(BaseModel):
    flair: str
    answer: str
    credits: list[Specialist]


def lead_switch(text):
    for lead, pattern in SWITCH.items():
        match = pattern.match(text)
        if match:
            return lead, text[match.end() :].strip()
    return None, text.strip()


def history(messages, turns):
    earlier = messages[:-1]
    kept = []
    humans = 0
    for message in reversed(earlier):
        if not isinstance(message, (HumanMessage, AIMessage)):
            continue
        kept.append(message)
        if isinstance(message, HumanMessage):
            humans += 1
            if humans == turns:
                break
    return list(reversed(kept))


def user_block(question):
    return f"USER:\n<<<\n{question}\n>>>"


def notes_block(notes):
    if not notes:
        return "NOTES:\n<<<\n(no specialist was called)\n>>>"
    lines = []
    for note in notes:
        sources = ", ".join(note["sources"]) or "none"
        lines.append(f"[{note['agent']}] {note['answer']} (sources: {sources})")
    return "NOTES:\n<<<\n" + "\n".join(lines) + "\n>>>"


def with_metadata(run_config, **extra):
    run_config = dict(run_config or {})
    metadata = {**run_config.get("metadata", {}), **extra}
    # the telemetry table calls it run_id; inside a model call that key can't touch LangGraph's resume check
    metadata["run_id"] = metadata.get("eval_run_id")
    run_config["metadata"] = metadata
    return run_config


def catchphrase_allowed(state, settings, evidence_texts):
    if not settings["personas"]["catchphrases"]:
        return False
    if state["lead"] == "gus":
        return personas.gus_catchphrase_allowed(
            state.get("counters", {}), settings["personas"]["gus_catchphrase_every"]
        )
    return personas.shawn_catchphrase_allowed(state["question"], evidence_texts, personas.load_aliases())


def routing_messages(state, settings):
    system = personas.system_prompt(
        state["lead"],
        ROUTING_TASK,
        False,
        state["profile"],
        use_card=settings["personas"]["cards"],
        canary=settings["guards"]["canary"],
    )
    past = history(state["messages"], settings["leads"]["history_turns"])
    return [SystemMessage(system), *past, HumanMessage(user_block(state["question"]))]


def answer_messages(state, settings, allowed):
    task = ANSWER_TASK.format(nothing_found=personas.NOTHING_FOUND[state["lead"]])
    system = personas.system_prompt(
        state["lead"],
        task,
        allowed,
        turn_profile(state),
        use_card=settings["personas"]["cards"],
        canary=settings["guards"]["canary"],
    )
    past = history(state["messages"], settings["leads"]["history_turns"])
    content = notes_block(state.get("notes", [])) + "\n\n" + user_block(state["question"])
    return [SystemMessage(system), *past, HumanMessage(content)]


# Lassiter's notes are fixed text from code; any other answer without a valid source is not passed on
def passed_on(note):
    if note["sources"] or note["agent"] == "lassiter" or personas.is_failure_line(note["answer"]):
        return note["answer"]
    return personas.NOTHING_FOUND[note["agent"]]


def fixed_answer(lead, text):
    return {"lead": lead, "flair": "", "answer": text, "credits": []}


def without_idle_jules(chosen, args, state):
    # unasked, Jules pulled r008 into "instead of buttermilk?" (A15); a dinner idea next to a swap still needs him
    pure_swap = SWAP.search(state["question"]) and not RECIPE_ASK.search(state["question"])
    if pure_swap and "woody" in chosen and not args.get("recipe_hint") and not state.get("active_recipe_id"):
        return [name for name in chosen if name != "jules"]
    return chosen


async def route(state, model, settings, run_config=None, config_hash=None):
    lead = state["lead"]
    if not state["question"]:
        return {"case": None, "answer": fixed_answer(lead, personas.HANDOVER[lead])}
    run_config = with_metadata(
        run_config, node="lead_route", persona=lead, turn_id=state["turn_id"], config_hash=config_hash
    )
    try:
        parsed, _, attempts = await ask_json(
            model, routing_messages(state, settings), Route, run_config, settings["leads"]["json_retries"]
        )
    except RuntimeDown:
        return {"case": None, "answer": fixed_answer(lead, personas.RUNTIME_DOWN)}
    if parsed is None or (not parsed.specialists and not parsed.reply):
        return {"case": None, "answer": fixed_answer(lead, personas.REPHRASE[lead])}
    chosen = without_idle_jules(list(dict.fromkeys(parsed.specialists)), parsed.args.model_dump(), state)
    case = {
        "specialists": chosen,
        "args": parsed.args.model_dump(),
        "reply": None if chosen else parsed.reply,
        "profile_change": parsed.profile_change.model_dump() if parsed.profile_change else None,
        "attempts": attempts,
    }
    update = {"case": case}
    if case["profile_change"]:
        # a click confirms only the proposal the user saw; spoken ones are logged as voice in the profile DB
        source = "voice" if state.get("input_mode") == "voice" else "chat"
        update["pending_profile_change"] = {**case["profile_change"], "id": uuid.uuid4().hex[:8], "source": source}
    if not chosen:
        reply = case["reply"] or ""
        # PERSONAS rule 3 holds for a direct reply too: no tool ran, so it carries no number, not even the user's
        if numbers_in(reply) or spelled_quantities(reply) or personas.SAFETY_CLAIM.search(reply):
            reply = case["reply"] = personas.NOTHING_FOUND[lead]
        update["answer"] = fixed_answer(lead, reply)
    return update


def notes_answer(lead, passed, sourced):
    text = "\n".join(f"{personas.DISPLAY[note['agent']]['name']}: {line}" for note, line in passed)
    return {"answer": {"lead": lead, "flair": "", "answer": text or personas.NOTHING_FOUND[lead], "credits": sourced}}


async def answer(state, model, settings, run_config=None, config_hash=None):
    lead = state["lead"]
    passed = [(note, passed_on(note)) for note in state.get("notes", [])]
    sourced = [note["agent"] for note, _ in passed if note["sources"]]
    if len(passed) == 1 and passed[0][0]["agent"] == "lassiter":
        return {"answer": {**fixed_answer(lead, passed[0][1]), "credits": sourced}}
    # pantry changes and lists built by code reach the user as they are, with no lead call ("added, now live", 6 Dec)
    if any(
        personas.is_proposal(line)
        or line == personas.PANTRY_NO_CHANGE
        or personas.is_built_list(line)
        or personas.is_left_out(line)
        for _, line in passed
    ):
        # next to Buzz's list, Jules's "found it" adds nothing; an answer to a cooking question asked too stays (Codex)
        found = personas.RECIPE_FOUND.split("{")[0]
        passed = [(note, line) for note, line in passed if not line.startswith(found)] or passed
        return notes_answer(lead, passed, sourced)
    run_config = with_metadata(
        run_config, node="lead_answer", persona=lead, turn_id=state["turn_id"], config_hash=config_hash
    )
    allowed = catchphrase_allowed(state, settings, [item["text"] for item in state.get("evidence", [])])
    try:
        parsed, _, _ = await ask_json(
            model,
            answer_messages(state, settings, allowed),
            LeadReply,
            run_config,
            settings["leads"]["json_retries"],
            settings["leads"]["answer_max_tokens"],
        )
    except RuntimeDown:
        return {"answer": fixed_answer(lead, personas.RUNTIME_DOWN)}
    if parsed is None:
        return {"answer": fixed_answer(lead, personas.ANSWER_FAILED)}
    flair = personas.without_safety_claims(parsed.flair if allowed else personas.strip_catchphrase(parsed.flair, lead))
    text = personas.strip_catchphrase(parsed.answer, lead)
    # "a safe, vegan option" for a sesame allergy: allergy wording is the guards' fixed text, so the cards go out (A13)
    claim = personas.SAFETY_CLAIM.search(text)
    ran = {note["agent"] for note, _ in passed}
    # the 4b lead says "nobody has it" next to a sourced note, often reworded, so match the opening (4 and 6 Dec)
    opening = personas.NOTHING_FOUND[lead].split(". ")[0]
    missed = text.strip().startswith(opening) and any(
        line != personas.NOTHING_FOUND[note["agent"]] for note, line in passed
    )
    # PERSONAS rule 3: a number the notes don't hold is the lead's own arithmetic (3.6 cups for 1.8, 6 Dec)
    invented = ungrounded(text, state["question"], *(line for _, line in passed))
    # naming a teammate who didn't work this turn is a false credit ("Jules found that 2 cups is 473.2 ml")
    strangers = [
        name
        for name in settings["specialists"]
        if name not in ran and re.search(rf"\b{personas.DISPLAY[name]['name']}\b", f"{text} {flair}")
    ]
    if missed or invented or strangers or claim:
        return notes_answer(lead, passed, sourced)
    # credit only who brought something with a source (the lead credited Jules for Woody's conversion, 6 Dec)
    credits = [name for name in dict.fromkeys(parsed.credits) if name in sourced] or sourced
    return {"answer": {"lead": lead, "flair": flair, "answer": text, "credits": credits}}
