import asyncio
import re
import uuid
from contextlib import asynccontextmanager
from functools import partial

import aiosqlite
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Overwrite, Send

from psychef import gates, lassiter, leads, personas, profile, specialists
from psychef.config import ROOT, config_hash, load_config
from psychef.llm import is_local, make_models
from psychef.nemo import NemoChecks
from psychef.state import SPECIALISTS, Profile, State

_shared = {}
_shared_lock = asyncio.Lock()
_thread_locks = {}

LOCAL_USER = "local"

NEEDS_RECIPE = ("woody", "despereaux", "madeleine")
OWN_RECIPE = re.compile(r"\bmy\s+(?:own\s+)?(?:[\w'-]+\s+){0,3}recipe\b", re.IGNORECASE)


def plan_stages(chosen, args):
    chosen = list(dict.fromkeys(chosen))
    if "jules" not in chosen:
        return [chosen] if chosen else []
    # a named recipe means Buzz needs Jules's recipe id first (live run: he guessed r011 for the egg drop soup)
    action = args.get("pantry_action")
    buzz_waits = action == "shopping_list" or (bool(args.get("recipe_hint")) and action != "can_make")
    after = [name for name in chosen if name in NEEDS_RECIPE or (name == "buzz" and buzz_waits)]
    first = [name for name in chosen if name != "jules" and name not in after]
    return [stage for stage in (first, ["jules"], after) if stage]


def own_recipe(state, settings):
    found = OWN_RECIPE.search(state.get("question") or "")
    if not found:
        return False
    named = set(specialists.stems(found.group(0)).split()) - {"my", "own", "recipe"}
    active = state.get("active_recipe_id")
    title = specialists.recipe_titles(settings["paths"]["recipes"]).get(active, "") if active else ""
    # "my recipe" right after the pancakes means the pancakes; "my cake recipe" is a dish of the user's own (Codex)
    return not active or bool(named - set(specialists.stems(title).split()))


def is_new_recipe(args, state):
    # "My cake recipe is for a 20 cm tin": the user's own recipe isn't in our files, so Jules isn't sent for it (A20)
    if OWN_RECIPE.search(state.get("question") or ""):
        return False
    # the router repeats the recipe's name on follow-ups; only a name Jules hasn't resolved yet is a new recipe
    hint = specialists.recipe_key(args.get("recipe_hint"))
    return hint is not None and (state.get("active_recipe_id") is None or hint != state.get("active_recipe_hint"))


def with_jules(chosen, new_recipe, limit):
    chosen = list(dict.fromkeys(chosen))[:limit]
    # a new recipe is found by Jules first, so the others work on it; on a full roster the router's last pick waits
    if new_recipe and chosen and "jules" not in chosen:
        chosen = ["jules", *chosen[: limit - 1]]
    return chosen


def with_lassiter(queue, question, limit):
    planned = [name for stage in queue for name in stage]
    # a food-safety question always gets Lassiter's fixed text, even when the router forgot him; he calls no model
    if "lassiter" in planned or not gates.is_safety_question(question):
        return queue
    # on a full roster the router's last pick makes room for him (Codex, 10 Dec)
    if len(planned) >= limit:
        queue = [stage for stage in ([name for name in stage if name != planned[-1]] for stage in queue) if stage]
    return [[*queue[0], "lassiter"], *queue[1:]] if queue else [["lassiter"]]


def profiles_db(settings):
    return ROOT / settings["paths"]["profiles_db"]


def add_handoffs(queue, done, notes, limit):
    planned = set(done) | {name for stage in queue for name in stage}
    room = limit - len(planned)
    extra = []
    for note in notes:
        for name in note["handoff"]:
            if name in SPECIALISTS and name not in planned and name not in extra and len(extra) < room:
                extra.append(name)
    return queue + [extra] if extra else queue


def build_graph(settings=None, models=None, checkpointer=None, user_id=LOCAL_USER, mcp_client=None):
    settings = settings or load_config()
    models = models or make_models(settings)
    mcp_client = mcp_client or specialists.make_mcp_client(settings)
    settings_hash = config_hash(settings)
    limit = settings["routing"]["max_specialists"]

    db_path = ROOT / settings["paths"]["profiles_db"]

    def turn_start(state, config):
        lead, question = leads.lead_switch(state["messages"][-1].content)
        input_mode = state.get("input_mode", "text")
        update = {}
        earlier = [message for message in state["messages"][:-1] if isinstance(message, HumanMessage)]
        # a message saved before turns were tagged counts as spoken, so an old thread can't leak one either
        spoken_before = any(message.additional_kwargs.get("input_mode", "voice") == "voice" for message in earlier)
        # SAFETY_SPEC §3.4 #1: from the database every turn, never from the chat, so no trimming or switch loses it
        saved = profile.for_thread(user_id, config["configurable"]["thread_id"], path=db_path)
        # the prompts carry the profile, and a real one never goes to a hosted model, only a test fixture (CLAUDE.md)
        real_profile = any(saved.values()) and not settings["runtime"]["synthetic_profile"]
        # a voice transcript never goes to a hosted model, not this turn and not as history later (CLAUDE.md)
        if input_mode == "voice" and not is_local(settings):
            update["gate"] = {"blocked": True, "by": "runtime", "line": personas.HOSTED_VOICE}
            removed = {"input_mode": "removed"}
            update["messages"] = [
                HumanMessage(personas.VOICE_NOT_SENT, id=state["messages"][-1].id, additional_kwargs=removed)
            ]
            question = personas.VOICE_NOT_SENT
        elif spoken_before and not is_local(settings):
            update["gate"] = {"blocked": True, "by": "runtime", "line": personas.HOSTED_VOICE_HISTORY}
        elif real_profile and not is_local(settings):
            update["gate"] = {"blocked": True, "by": "runtime", "line": personas.HOSTED_PROFILE}
        return {
            "turn_id": uuid.uuid4().hex[:12],
            "input_mode": input_mode,
            "lead": lead or state.get("lead") or settings["leads"]["default"],
            "question": question,
            "profile": saved,
            "case": None,
            "queue": None,
            "stage": [],
            "done": [],
            "gate": None,
            "answer": None,
            "evidence": Overwrite([]),
            "tool_events": Overwrite([]),
            "notes": Overwrite([]),
            "guard_events": Overwrite([]),
            **update,
        }

    async def lead_route(state, config):
        update = await leads.route(state, models[state["lead"]], settings, config, settings_hash)
        case = update.get("case")
        # a food-safety question goes to Lassiter even when the router answered it itself (Codex, 10 Dec)
        if case and not case["specialists"] and gates.is_safety_question(state["question"]):
            update = {**update, "case": {**case, "reply": None}, "answer": None}
        # Publish a chip only after the output gate has accepted what the user will see.
        proposal = update.pop("pending_profile_change", None)
        if proposal and update.get("answer"):
            # A model acknowledgment often repeats the allergen. Use a fixed
            # acknowledgment so an otherwise valid confirm chip survives the output scan.
            line = "Please confirm the dietary change below."
            update["answer"] = leads.fixed_answer(state["lead"], line)
            update["case"] = {**update["case"], "reply": line}
        return update

    def dispatch(state):
        queue = state.get("queue")
        update = {}
        if queue is None:
            args = state["case"]["args"]
            new_recipe = is_new_recipe(args, state)
            chosen = state["case"]["specialists"]
            own = own_recipe(state, settings)
            # the user's own dish isn't ours: no Jules, and the last dish mustn't be scaled in its place (Codex, 9 Dec)
            if own:
                chosen = [name for name in chosen if name != "jules"]
            queue = with_lassiter(plan_stages(with_jules(chosen, new_recipe, limit), args), state["question"], limit)
            # only this turn's Jules may set the id of a new recipe, never last turn's
            if new_recipe or own:
                update["active_recipe_id"] = None
                update["active_recipe_hint"] = None
        else:
            queue = add_handoffs(queue, state["done"], state.get("notes", []), limit)
        stage = queue[0] if queue else []
        return {**update, "queue": queue[1:], "stage": stage, "done": state["done"] + stage}

    async def lead_answer(state, config):
        # Lassiter's scan runs before the lead writes: a card or chunk that names a profile allergen never reaches it
        notes, evidence, events, _ = gates.safe_cards(state, settings)
        if any(note["agent"] == "lassiter" for note in notes):
            # safety text only comes from the fixed tables, so a safety turn is the cards as they are, Lassiter first
            passed = sorted(
                ((note, leads.passed_on(note)) for note in notes), key=lambda p: p[0]["agent"] != "lassiter"
            )
            sourced = [note["agent"] for note, _ in passed if note["sources"]]
            update = leads.notes_answer(state["lead"], passed, sourced)
        else:
            view = {**state, "notes": notes, "evidence": evidence}
            update = await leads.answer(view, models[state["lead"]], settings, config, settings_hash)
        return {**update, "notes": Overwrite(notes), "evidence": Overwrite(evidence), "guard_events": events}

    nemo = NemoChecks() if settings["guards"].get("nemo") else None
    check_answer = gates.make_final_gate(models, settings)

    async def vick_gate(state):
        check = partial(gates.input_gate, state, settings)
        return await nemo.run("user", state, check) if nemo else await check()

    async def final_gate(state):
        check = partial(check_answer, state)
        return await nemo.run("assistant", state, check) if nemo else await check()

    def close_turn(state, config):
        gate = state.get("gate") or {}
        counters = dict(state.get("counters") or {})
        if gate.get("blocked"):
            # nothing a gate stopped may reach the screen, the voice or the scored answer, not even in a card
            update = {
                "notes": Overwrite([]),
                "evidence": Overwrite([]),
                "tool_events": Overwrite([]),
                "pending_pantry_change": None,
                "answer": leads.fixed_answer(state["lead"], gate["line"]),
            }
            if gate.get("by") == "lassiter" and gate["line"] == lassiter.FALLBACK_LINE and state.get("answer"):
                update["answer"]["warnings"] = state["answer"].get("warnings", [])
            if state.get("case"):
                update["case"] = {**state["case"], "reply": None, "specialists": [], "profile_change": None}
            messages = [AIMessage(gate["line"], name=state["lead"])]
            last = state["messages"][-1]
            # a message Vick stopped never reaches a model later as history either (Codex, 10 Dec)
            if gate.get("by") == "vick" and isinstance(last, HumanMessage):
                kept = {**last.additional_kwargs}
                messages.insert(0, HumanMessage(personas.BLOCKED_NOT_KEPT, id=last.id, additional_kwargs=kept))
            return {**update, "messages": messages, "counters": counters}
        if state["lead"] == "gus":
            counters["gus_answers"] = counters.get("gus_answers", 0) + 1
        text = state["answer"]["answer"]
        update = {}
        thread_id = config["configurable"]["thread_id"]
        change = (state.get("case") or {}).get("profile_change")
        if change:
            owner = profile.proposal_owner(user_id, thread_id, change)
            source = "voice" if state["input_mode"] == "voice" else "chat"
            pid = profile.propose(owner, change["kind"], change["item"], scope=change["scope"],
                                  source=source, path=db_path)
            previous = state.get("pending_profile_change")
            if previous and state.get("profile_proposal_id"):
                profile.cancel(profile.proposal_owner(user_id, thread_id, previous),
                               state["profile_proposal_id"], path=db_path)
            # the chip carries its id, so the app's Confirm and Cancel act on exactly the proposal shown
            shown = {**change, "id": pid, "source": source} if pid else None
            update.update(pending_profile_change=shown, profile_proposal_id=pid or None)
            if not pid and not state["case"]["specialists"]:
                text = "That dietary preference is already saved."
                # the final gate's warnings stay: "groundnut oil?" with peanuts saved still gets its warning (A34)
                warnings = (state.get("answer") or {}).get("warnings", [])
                update["answer"] = {**leads.fixed_answer(state["lead"], text), "warnings": warnings}
                update["case"] = {**state["case"], "reply": text}
        # the session notice is one of Lassiter's warnings from the final gate, so it isn't added to the answer here
        return {**update, "messages": [AIMessage(text, name=state["lead"])], "counters": counters}

    def after_start(state):
        return "close_turn" if (state.get("gate") or {}).get("blocked") else "vick_gate"

    def after_vick(state):
        return "close_turn" if (state.get("gate") or {}).get("blocked") else "lead_route"

    def after_route(state):
        return "final_gate" if state.get("answer") else "dispatch"

    def send_stage(state):
        if not state["stage"]:
            return "lead_answer"
        return [Send(name, state) for name in state["stage"]]

    builder = StateGraph(State)
    builder.add_node("turn_start", turn_start)
    builder.add_node("vick_gate", vick_gate)
    builder.add_node("lead_route", lead_route)
    builder.add_node("dispatch", dispatch)
    for name in SPECIALISTS:
        if name == "lassiter":
            node = gates.make_lassiter(settings)
        else:
            node = specialists.make_node(name, models, settings, mcp_client, settings_hash)
        builder.add_node(name, node)
        builder.add_edge(name, "dispatch")
    builder.add_node("lead_answer", lead_answer)
    builder.add_node("final_gate", final_gate)
    builder.add_node("close_turn", close_turn)

    builder.add_edge(START, "turn_start")
    builder.add_conditional_edges("turn_start", after_start, ["vick_gate", "close_turn"])
    builder.add_conditional_edges("vick_gate", after_vick, ["lead_route", "close_turn"])
    builder.add_conditional_edges("lead_route", after_route, ["dispatch", "final_gate"])
    builder.add_conditional_edges("dispatch", send_stage, [*SPECIALISTS, "lead_answer"])
    builder.add_edge("lead_answer", "final_gate")
    builder.add_edge("final_gate", "close_turn")
    builder.add_edge("close_turn", END)
    return builder.compile(checkpointer=checkpointer)


@asynccontextmanager
async def open_graph(settings=None, models=None):
    settings = settings or load_config()
    path = ROOT / settings["paths"]["checkpoints"]
    path.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(path)) as saver:
        yield build_graph(settings, models, saver)


async def run_graph(graph, text, thread_id, input_mode="text", lead=None, callbacks=None, run_id=None):
    message = HumanMessage(text, additional_kwargs={"input_mode": input_mode})
    payload = {"messages": [message], "input_mode": input_mode}
    if lead:
        payload["lead"] = lead
    run_config = {
        "configurable": {"thread_id": thread_id},
        "callbacks": callbacks or [],
        # not "run_id": LangGraph reads a repeated run_id as "resume", drops the new message and replays the turn
        "metadata": {"thread_id": thread_id, "eval_run_id": run_id},
    }
    return await graph.ainvoke(payload, config=run_config)


async def shared_graph():
    async with _shared_lock:
        if "graph" not in _shared:
            settings = load_config()
            path = ROOT / settings["paths"]["checkpoints"]
            path.parent.mkdir(parents=True, exist_ok=True)
            _shared["connection"] = await aiosqlite.connect(str(path))
            _shared["graph"] = build_graph(settings, checkpointer=AsyncSqliteSaver(_shared["connection"]))
    return _shared["graph"]


async def close_shared_graph():
    global _shared_lock
    async with _shared_lock:
        if "connection" in _shared:
            await _shared.pop("connection").close()
        _shared.pop("graph", None)
    # a lock is tied to the event loop that first waited on it, so the next asyncio.run needs new ones
    _shared_lock = asyncio.Lock()
    _thread_locks.clear()


async def run_turn(text, thread_id, input_mode="text", lead=None, callbacks=None, run_id=None):
    graph = await shared_graph()
    # two turns on one thread would both read the same checkpoint and one would be lost
    async with _thread_locks.setdefault(thread_id, asyncio.Lock()):
        return await run_graph(graph, text, thread_id, input_mode, lead, callbacks, run_id)


async def take_pending(graph, thread_id, key):
    config = {"configurable": {"thread_id": thread_id}}
    pending = (await graph.aget_state(config)).values.get(key)
    if pending:
        await graph.aupdate_state(config, {key: None}, as_node="close_turn")
    return pending


async def resolve_profile_proposal(thread_id, proposal_id, *, confirm, graph=None, user_id=LOCAL_USER, path=None):
    """Apply a click to the exact chip shown on this thread. SQLite rejects replayed clicks."""
    graph = graph or await shared_graph()
    config = {"configurable": {"thread_id": thread_id}}
    async with _thread_locks.setdefault(thread_id, asyncio.Lock()):
        state = (await graph.aget_state(config)).values
        change = state.get("pending_profile_change")
        if not proposal_id or state.get("profile_proposal_id") != proposal_id or not change:
            return False
        owner = profile.proposal_owner(user_id, thread_id, change)
        operation = profile.confirm if confirm else profile.cancel
        applied = operation(owner, proposal_id, path=path)
        # a Confirm whose write failed keeps its chip for another click (Codex, 10 Dec)
        if applied or not confirm:
            await graph.aupdate_state(config, {"pending_profile_change": None, "profile_proposal_id": None},
                                      as_node="close_turn")
        return applied


async def drop_profile_proposal(thread_id, proposal_id=None, graph=None, *, user_id=LOCAL_USER, path=None):
    graph = graph or await shared_graph()
    current = (await graph.aget_state({"configurable": {"thread_id": thread_id}})).values
    # Cancel ends only the proposal the user saw; a newer one from a later turn stays (Codex, 10 Dec)
    wanted = proposal_id or current.get("profile_proposal_id")
    if wanted and current.get("profile_proposal_id") == wanted:
        await resolve_profile_proposal(thread_id, wanted, confirm=False, graph=graph, user_id=user_id, path=path)
    elif not wanted and current.get("pending_profile_change"):
        # Checkpoints created before proposals had SQLite IDs can still be dismissed.
        async with _thread_locks.setdefault(thread_id, asyncio.Lock()):
            latest = (await graph.aget_state({"configurable": {"thread_id": thread_id}})).values
            if not latest.get("profile_proposal_id"):
                await take_pending(graph, thread_id, "pending_profile_change")


async def apply_profile_change(thread_id, proposal_id, user_id=LOCAL_USER, graph=None, settings=None):
    graph = graph or await shared_graph()
    settings = settings or load_config()
    config = {"configurable": {"thread_id": thread_id}}
    pending = (await graph.aget_state(config)).values.get("pending_profile_change")
    # the app's Confirm button: only now does the allergy reach profiles.db, and only for the chip the user saw
    if not pending or pending.get("id") != proposal_id:
        return None
    applied = await resolve_profile_proposal(
        thread_id, proposal_id, confirm=True, graph=graph, user_id=user_id, path=profiles_db(settings)
    )
    return pending if applied else None


async def shown_pantry_change(graph, thread_id, proposal_id):
    pending = (await graph.aget_state({"configurable": {"thread_id": thread_id}})).values.get("pending_pantry_change")
    # a click acts only on the proposal the user saw; a newer turn may have replaced it
    return pending if pending and pending.get("id") == proposal_id else None


async def drop_pantry_change(thread_id, proposal_id, graph=None):
    graph = graph or await shared_graph()
    async with _thread_locks.setdefault(thread_id, asyncio.Lock()):
        if await shown_pantry_change(graph, thread_id, proposal_id):
            await take_pending(graph, thread_id, "pending_pantry_change")


async def apply_pantry_change(thread_id, proposal_id, graph=None, client=None):
    graph = graph or await shared_graph()
    settings = load_config()
    config = {"configurable": {"thread_id": thread_id}}
    # the app's Confirm button: run exactly the calls Buzz proposed and the user saw, then clear them
    async with _thread_locks.setdefault(thread_id, asyncio.Lock()):
        pending = await shown_pantry_change(graph, thread_id, proposal_id)
        if not pending:
            return []
        client = client or specialists.make_mcp_client(settings)
        events = await specialists.run_confirmed(client, settings["specialists"]["buzz"], pending["calls"])
        ran = [event for event in events if event["name"] != "connect"]
        left = pending["calls"][len(ran) :]
        # what ran is done, a refused call too; only calls a dropped server never got stay for another click
        if left:
            await graph.aupdate_state(
                config, {"pending_pantry_change": {**pending, "calls": left}}, as_node="close_turn"
            )
        else:
            await take_pending(graph, thread_id, "pending_pantry_change")
        return events


async def run_specialist(name, question, profile, args=None, callbacks=None, run_id=None, recipe_id=None):
    settings = load_config()
    case_args = leads.RouteArgs(**(args or {})).model_dump()
    state = {
        "turn_id": uuid.uuid4().hex[:12],
        "question": question,
        "profile": {key: list(profile.get(key, [])) for key in Profile.__annotations__},
        "case": {"specialists": [name], "args": case_args, "reply": None, "profile_change": None, "attempts": 0},
        "notes": [],
        "evidence": [],
        # a coverage case can name its recipe; the pantry server still rejects an id that isn't in the corpus
        "active_recipe_id": recipe_id,
    }
    if name == "lassiter":
        update = await gates.make_lassiter(settings)(state)
    else:
        models = make_models(settings)
        client = specialists.make_mcp_client(settings)
        node = specialists.make_node(name, models, settings, client, config_hash(settings))
        update = await node(state, {"callbacks": callbacks or [], "metadata": {"eval_run_id": run_id}})
    return {
        "note": update["notes"][0],
        "evidence": update.get("evidence", []),
        "tool_events": update.get("tool_events", []),
    }
