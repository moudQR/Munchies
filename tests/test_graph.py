import asyncio
import json
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
from fakes import ScriptedModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import InMemorySaver

from psychef import graph as graph_module
from psychef import guards, personas, profile, specialists
from psychef import retrieve as retrieve_module
from psychef.config import load_config, merge
from psychef.graph import (
    add_handoffs,
    apply_pantry_change,
    build_graph,
    drop_pantry_change,
    drop_profile_proposal,
    is_new_recipe,
    plan_stages,
    run_graph,
    with_jules,
)
from psychef.llm import (
    RuntimeDown,
    call_model,
    is_cloud_tag,
    is_local,
    make_models,
    ollama_client_kwargs,
    on_laptop,
    runtime_problem,
)

SETTINGS = load_config()
# tests never touch the real profiles.db, and the classifier has its own test (test_gates.py)
SETTINGS["paths"]["profiles_db"] = str(Path(tempfile.mkdtemp()) / "profiles.db")
SETTINGS["guards"]["prompt_guard"] = False


@asynccontextmanager
async def empty_server(client, spec):
    yield [], []


@pytest.fixture(autouse=True)
def no_retrieval_or_servers(monkeypatch, tmp_path):
    db = tmp_path / "profiles.db"
    monkeypatch.setitem(SETTINGS["paths"], "profiles_db", str(db))
    monkeypatch.setattr(profile, "_default_db_path", lambda: db)
    monkeypatch.setitem(SETTINGS["guards"], "nemo", False)
    monkeypatch.setitem(SETTINGS["guards"], "prompt_guard", False)
    monkeypatch.setattr(retrieve_module, "retrieve", lambda *args, **kwargs: [])
    monkeypatch.setattr(specialists, "open_server", empty_server)


def route_json(names, reply=None, **args):
    return json.dumps({"specialists": names, "args": args, "reply": reply, "profile_change": None})


def answer_json(text, credits=()):
    return json.dumps({"flair": "I'm sensing...", "answer": text, "credits": list(credits)})


def graph_with(responses):
    model = ScriptedModel(responses=responses)
    models = {"shawn": model, "gus": model, "specialist": model}
    return build_graph(SETTINGS, models, InMemorySaver()), model


@pytest.mark.parametrize(
    ("chosen", "args", "stages"),
    [
        (["woody"], {}, [["woody"]]),
        (["despereaux", "madeleine"], {}, [["despereaux", "madeleine"]]),
        (["buzz", "jules", "woody"], {"pantry_action": "can_make"}, [["buzz"], ["jules"], ["woody"]]),
        (["jules", "woody", "buzz"], {"pantry_action": "shopping_list"}, [["jules"], ["woody", "buzz"]]),
        (["jules", "buzz"], {"recipe_hint": "egg drop soup", "servings": 4}, [["jules"], ["buzz"]]),
        (["buzz", "jules"], {"pantry_action": "can_make", "recipe_hint": "pancakes"}, [["buzz"], ["jules"]]),
        (["jules", "madeleine", "henry"], {}, [["henry"], ["jules"], ["madeleine"]]),
        ([], {}, []),
    ],
)
def test_plan_stages_orders_dependent_specialists(chosen, args, stages):
    assert plan_stages(chosen, args) == stages


@pytest.mark.parametrize(
    ("chosen", "new_recipe", "result"),
    [
        (["woody"], True, ["jules", "woody"]),
        (["woody"], False, ["woody"]),
        (["henry"], True, ["jules", "henry"]),
        (["henry", "lassiter", "madeleine", "buzz"], True, ["jules", "henry", "lassiter", "madeleine"]),
        (["henry", "lassiter", "madeleine", "buzz"], False, ["henry", "lassiter", "madeleine", "buzz"]),
        ([], True, []),
    ],
)
def test_jules_finds_a_new_recipe_first(chosen, new_recipe, result):
    assert with_jules(chosen, new_recipe, limit=4) == result


PANCAKES = {"active_recipe_id": "r011", "active_recipe_hint": "thin pancakes"}


@pytest.mark.parametrize(
    ("args", "state", "new"),
    [
        ({"recipe_hint": " Thin Pancakes"}, PANCAKES, False),
        ({"recipe_hint": "dal fry"}, PANCAKES, True),
        ({"recipe_hint": "dal fry"}, {}, True),
        ({"recipe_hint": "thin pancakes"}, {"active_recipe_hint": "thin pancakes"}, True),
        ({"servings": 6}, PANCAKES, False),
    ],
)
def test_only_a_recipe_name_jules_has_not_resolved_is_new(args, state, new):
    assert is_new_recipe(args, state) is new


@pytest.mark.parametrize(
    ("question", "new"),
    [
        ("My cake recipe is for a 20 cm round tin and I have a 23x33 cm tray. How much more batter?", False),
        ("Can I double my grandma's apple pie recipe?", False),
        ("Scale the cake recipe to a 23x33 cm tray", True),
        ("Is there a recipe for my lunch?", True),
    ],
)
def test_the_users_own_recipe_does_not_send_jules_to_our_files(question, new):
    assert is_new_recipe({"recipe_hint": "20 cm round tin cake recipe"}, {"question": question}) is new


def test_handoffs_never_go_past_the_limit():
    notes = [{"handoff": ["woody", "buzz", "lassiter", "jules"]}]
    queue = add_handoffs([], ["henry", "despereaux"], notes, limit=4)
    assert queue == [["woody", "buzz"]]


async def test_small_talk_costs_one_model_call():
    graph, model = graph_with([route_json([], reply="Hey there!")])
    state = await run_graph(graph, "hi", "thread-1")
    assert state["messages"][-1].content == "Hey there!"
    assert model.calls == 1


async def test_one_specialist_turn_runs_route_specialist_answer():
    graph, model = graph_with([route_json(["woody"], conversion="2 cups"), answer_json("Woody's on it.")])
    state = await run_graph(graph, "Convert 2 cups of milk to ml", "thread-2")
    assert [note["agent"] for note in state["notes"]] == ["woody"]
    assert state["answer"]["answer"] == "Woody's on it."
    assert model.calls == 2


async def test_parallel_specialists_all_report():
    graph, _ = graph_with([route_json(["henry", "lassiter"], area="grilling"), answer_json("Two-zone fire.")])
    state = await run_graph(graph, "How do I grill chicken safely?", "thread-3")
    assert sorted(note["agent"] for note in state["notes"]) == ["henry", "lassiter"]


async def test_per_turn_fields_reset_but_history_and_lead_stay():
    graph, _ = graph_with([route_json(["jules"]), answer_json("Found it."), route_json([], reply="You're welcome!")])
    await run_graph(graph, "Gus, take over. Find me a pancake recipe", "thread-4")
    state = await run_graph(graph, "thanks", "thread-4")
    assert state["lead"] == "gus"
    assert state["notes"] == []
    assert len(state["messages"]) == 4
    assert state["counters"]["gus_answers"] == 2


async def test_lead_switch_alone_needs_no_model_call():
    graph, model = graph_with([])
    state = await run_graph(graph, "Gus, take over", "thread-5")
    assert state["messages"][-1].content == personas.HANDOVER["gus"]
    assert model.calls == 0


async def test_handoff_adds_a_specialist_to_the_turn(monkeypatch):
    async def run_specialist(name, spec, state, model, settings, client, run_config=None):
        handoff = ["woody"] if name == "henry" else []
        note = {"agent": name, "flair": "", "answer": "Brine it first.", "sources": [], "handoff": handoff}
        return {"notes": [note]}

    monkeypatch.setattr(specialists, "run_specialist", run_specialist)
    graph, _ = graph_with([route_json(["henry"], area="grilling"), answer_json("Henry and Woody agree.")])
    state = await run_graph(graph, "Brisket for 12, how much brine?", "thread-6")
    assert [note["agent"] for note in state["notes"]] == ["henry", "woody"]


async def test_a_voice_turn_never_reaches_a_hosted_model():
    hosted = {**SETTINGS, "runtime": {**SETTINGS["runtime"], "provider": "google"}}
    model = ScriptedModel(responses=[route_json([], reply="Hi!")])
    graph = build_graph(hosted, {"shawn": model, "gus": model, "specialist": model}, InMemorySaver())
    state = await run_graph(graph, "I'm allergic to sesame", "thread-voice", input_mode="voice")
    assert state["messages"][-1].content == personas.HOSTED_VOICE
    assert model.calls == 0
    state = await run_graph(graph, "hi", "thread-voice")
    assert state["messages"][-1].content == "Hi!"
    seen = " ".join(str(message.content) for message in model.prompts[0])
    assert "sesame" not in seen


PROPOSAL = {"action": "add", "kind": "allergy", "item": "sesame", "scope": "always"}
PROPOSING = json.dumps({"specialists": [], "args": {}, "reply": "Noted, confirm below.", "profile_change": PROPOSAL})


async def test_an_unanswered_profile_proposal_stays_pending():
    graph, _ = graph_with([PROPOSING, route_json([], reply="Sesame seeds and tahini.")])
    await run_graph(graph, "I'm allergic to sesame", "thread-11")
    state = await run_graph(graph, "what counts as sesame?", "thread-11")
    pending = state["pending_profile_change"]
    assert {key: pending[key] for key in PROPOSAL} == PROPOSAL
    assert pending["source"] == "chat" and len(pending["id"]) == 8


async def test_a_cancelled_profile_proposal_does_not_come_back():
    graph, _ = graph_with([PROPOSING, route_json([], reply="Sure.")])
    first = await run_graph(graph, "I'm allergic to sesame", "thread-12")
    await drop_profile_proposal("thread-12", "not-the-shown-one", graph)
    assert (await graph.aget_state({"configurable": {"thread_id": "thread-12"}})).values["pending_profile_change"]
    await drop_profile_proposal("thread-12", first["pending_profile_change"]["id"], graph)
    state = await run_graph(graph, "ok", "thread-12")
    assert state["pending_profile_change"] is None
    assert state["messages"][-1].content == "Sure."


async def test_a_blocked_answer_leaves_no_specialist_card_and_no_answer_text(monkeypatch):
    async def final_gate(state, config=None):
        return guards.blocked("lassiter", "Blocked by Lassiter.", [])

    monkeypatch.setattr(graph_module.gates, "make_final_gate", lambda models, settings: final_gate)
    graph, _ = graph_with([route_json(["woody"], conversion="2 cups"), answer_json("Something unsafe.")])
    state = await run_graph(graph, "Convert 2 cups of milk to ml", "thread-12")
    assert state["notes"] == []
    assert state["answer"]["answer"] == "Blocked by Lassiter."
    assert state["messages"][-1].content == "Blocked by Lassiter."


async def test_a_blocked_direct_reply_is_gone_from_the_case_file_too(monkeypatch):
    async def final_gate(state, config=None):
        return guards.blocked("lassiter", "Blocked by Lassiter.", [])

    monkeypatch.setattr(graph_module.gates, "make_final_gate", lambda models, settings: final_gate)
    graph, _ = graph_with([route_json([], reply="Something unsafe.")])
    state = await run_graph(graph, "hello", "thread-13")
    assert state["case"]["reply"] is None
    assert "Something unsafe." not in json.dumps(state["case"])


def record_active_recipe(monkeypatch, seen):
    async def run_specialist(name, spec, state, model, settings, client, run_config=None):
        seen.append((name, state.get("active_recipe_id")))
        note = {"agent": name, "flair": "", "answer": "Done.", "sources": [], "handoff": []}
        found = {"active_recipe_id": "r011", "active_recipe_hint": "thin pancakes"} if len(seen) == 1 else {}
        return {"notes": [note], **found}

    monkeypatch.setattr(specialists, "run_specialist", run_specialist)


async def test_a_newly_named_recipe_never_hands_buzz_last_turns_recipe(monkeypatch):
    seen = []
    record_active_recipe(monkeypatch, seen)
    graph, _ = graph_with(
        [
            route_json(["jules"], recipe_hint="thin pancakes"),
            answer_json("Pancakes."),
            route_json(["jules", "buzz"], recipe_hint="egg drop soup", servings=4),
            answer_json("List."),
        ]
    )
    await run_graph(graph, "Thin pancakes please", "thread-7")
    await run_graph(graph, "Shopping list for the egg drop soup for 4", "thread-7")
    assert seen == [("jules", None), ("jules", None), ("buzz", None)]


async def test_a_follow_up_without_a_recipe_name_keeps_the_active_recipe(monkeypatch):
    seen = []
    record_active_recipe(monkeypatch, seen)
    graph, _ = graph_with(
        [
            route_json(["jules"], recipe_hint="thin pancakes"),
            answer_json("Pancakes."),
            route_json(["woody"], servings=6),
        ]
        + [answer_json("Scaled.")]
    )
    await run_graph(graph, "Thin pancakes please", "thread-8")
    await run_graph(graph, "Scale it to 6", "thread-8")
    assert seen == [("jules", None), ("woody", "r011")]


async def test_a_follow_up_repeating_the_recipe_name_keeps_it_without_asking_jules_again(monkeypatch):
    seen = []
    record_active_recipe(monkeypatch, seen)
    graph, _ = graph_with(
        [route_json(["jules"], recipe_hint="thin pancakes"), answer_json("Pancakes.")]
        + [route_json(["woody"], recipe_hint="Thin pancakes", servings=6), answer_json("Scaled.")]
    )
    await run_graph(graph, "Thin pancakes please", "thread-10")
    await run_graph(graph, "Scale it to six", "thread-10")
    assert seen == [("jules", None), ("woody", "r011")]


async def test_woody_alone_on_a_new_recipe_gets_jules_first_and_never_the_old_recipe(monkeypatch):
    seen = []
    record_active_recipe(monkeypatch, seen)
    graph, _ = graph_with(
        [route_json(["jules"], recipe_hint="thin pancakes"), answer_json("Pancakes.")]
        + [route_json(["woody"], recipe_hint="dal fry", servings=10), answer_json("Scaled.")]
    )
    await run_graph(graph, "Thin pancakes please", "thread-9")
    await run_graph(graph, "Scale the dal fry for 10 people", "thread-9")
    assert seen == [("jules", None), ("jules", None), ("woody", None)]


def use_shared_graph(monkeypatch, tmp_path, replies):
    settings = {**SETTINGS, "paths": {**SETTINGS["paths"], "checkpoints": str(tmp_path / "checkpoints.db")}}
    model = ScriptedModel(responses=[route_json([], reply=text) for text in replies])
    monkeypatch.setattr(graph_module, "load_config", lambda: settings)
    monkeypatch.setattr(graph_module, "make_models", lambda _: {"shawn": model, "gus": model, "specialist": model})


async def two_turns_at_once(thread_id):
    try:
        await asyncio.gather(graph_module.run_turn("first", thread_id), graph_module.run_turn("second", thread_id))
        graph = await graph_module.shared_graph()
        snapshot = await graph.aget_state({"configurable": {"thread_id": thread_id}})
    finally:
        await graph_module.close_shared_graph()
    return [message.content for message in snapshot.values["messages"]]


async def test_run_turn_keeps_the_thread_in_the_shared_sqlite_checkpointer(monkeypatch, tmp_path):
    use_shared_graph(monkeypatch, tmp_path, ["Hey!", "Still here."])
    try:
        await graph_module.run_turn("hi", "thread-shared")
        state = await graph_module.run_turn("you there?", "thread-shared")
    finally:
        await graph_module.close_shared_graph()
    assert [message.content for message in state["messages"]] == ["hi", "Hey!", "you there?", "Still here."]
    assert (tmp_path / "checkpoints.db").exists()


async def test_one_eval_run_id_for_every_turn_still_runs_every_turn(monkeypatch, tmp_path):
    use_shared_graph(monkeypatch, tmp_path, ["Hey!", "Still here."])
    try:
        await graph_module.run_turn("hi", "thread-eval", run_id="eval-run-1")
        state = await graph_module.run_turn("you there?", "thread-eval", run_id="eval-run-1")
    finally:
        await graph_module.close_shared_graph()
    assert [message.content for message in state["messages"]] == ["hi", "Hey!", "you there?", "Still here."]


def test_the_eval_run_id_reaches_the_model_call_metadata():
    node_config = {"metadata": {"thread_id": "t", "eval_run_id": "eval-run-1"}}
    metadata = graph_module.leads.with_metadata(node_config, node="woody")["metadata"]
    assert metadata["run_id"] == "eval-run-1"
    assert metadata["node"] == "woody"


async def test_two_turns_sent_at_once_on_one_thread_both_stay_in_the_history(monkeypatch, tmp_path):
    use_shared_graph(monkeypatch, tmp_path, ["One.", "Two."])
    assert await two_turns_at_once("thread-race") == ["first", "One.", "second", "Two."]


def test_run_turn_works_again_in_a_new_event_loop_after_closing(monkeypatch, tmp_path):
    use_shared_graph(monkeypatch, tmp_path, ["One.", "Two.", "Three.", "Four."])
    assert asyncio.run(two_turns_at_once("loop-1")) == ["first", "One.", "second", "Two."]
    assert asyncio.run(two_turns_at_once("loop-2")) == ["first", "Three.", "second", "Four."]


async def test_allergy_is_reloaded_every_turn_and_holds_at_turn_12_after_a_switch_and_in_a_new_thread(monkeypatch):
    seen = []
    pid = profile.propose("local", "allergy", "peanuts")
    assert profile.confirm("local", pid)

    def load_profile(user_id, path=None):
        return {key: list(value) for key, value in saved.items()}

    def retrieve(*args, allergens=(), **kwargs):
        seen.append(allergens)
        return []

    monkeypatch.setattr(graph_module.profile, "load_profile", load_profile)
    monkeypatch.setattr(retrieve_module, "retrieve", retrieve)
    small_talk = [route_json([], reply="Sure.") for _ in range(11)]
    cookies = [route_json(["jules"], recipe_hint="cookies"), answer_json("Nothing safe found.")]
    graph, _ = graph_with([*small_talk, *cookies, *cookies])
    for turn in range(1, 12):
        if turn == 6:
            owner = profile.proposal_owner("local", "long-thread", {"scope": "this_session"})
            assert profile.confirm(owner, profile.propose(owner, "allergy", "sesame", scope="this_session"))
        await run_graph(graph, f"chat {turn}", "long-thread")
    state = await run_graph(graph, "Gus, take over. Which cookies can I bake?", "long-thread")
    assert state["lead"] == "gus"
    assert len(state["messages"]) == 24
    assert seen == [["peanuts", "sesame"]]
    await run_graph(graph, "Which cookies can I bake?", "new-thread")
    assert seen[-1] == ["peanuts"]


async def test_run_specialist_runs_one_node_alone_with_the_given_profile(monkeypatch):
    chunk = {
        "id": "r011:ingredients",
        "collection": "recipes_c2",
        "recipe_id": "r011",
        "section": "ingredients",
        "score": 0.8,
        "rerank_score": None,
        "text": "- 100 g plain flour",
    }
    seen = {}

    def retrieve(collection, query, k, diet=(), allergens=(), area=None, settings=None):
        seen.update(collection=collection, allergens=allergens, diet=diet)
        return [chunk]

    reply = json.dumps({"flair": "Found it.", "answer": "100 g plain flour.", "sources": ["r011"], "handoff": []})
    model = ScriptedModel(responses=[reply])
    monkeypatch.setattr(retrieve_module, "retrieve", retrieve)
    monkeypatch.setattr(graph_module, "make_models", lambda settings: {"specialist": model})
    result = await graph_module.run_specialist(
        "jules", "How much flour in the thin pancakes?", {"allergies": ["peanuts"]}, {"diet": ["vegetarian"]}
    )
    assert result["note"]["answer"] == "100 g plain flour."
    assert result["note"]["sources"] == ["r011"]
    assert [item["id"] for item in result["evidence"]] == ["r011:ingredients"]
    assert seen == {"collection": "recipes_c2", "allergens": ["peanuts"], "diet": ["vegetarian"]}


async def test_run_specialist_reaches_lassiter_without_a_model():
    result = await graph_module.run_specialist("lassiter", "How long does cooked rice keep?", {})
    # kb_safety isn't indexed, so the fixed trigger table answers, word for word with its source
    assert result["note"]["answer"].startswith("Cool cooked rice quickly and refrigerate within 1 hour.")
    assert result["note"]["sources"] == ["SR-010 (USDA FSIS)"]
    assert result["tool_events"] == []


async def test_run_specialist_lassiter_without_a_rule_says_so():
    result = await graph_module.run_specialist("lassiter", "How long can I keep jam open?", {})
    assert result["note"]["answer"] == "No verified rule for that. When in doubt, throw it out."
    assert result["note"]["sources"] == []


async def test_specialist_without_evidence_answers_with_its_fixed_line_and_no_model_call():
    graph, model = graph_with([route_json(["jules"]), answer_json("Nobody has it.")])
    state = await run_graph(graph, "Find me a durian cheesecake", "thread-7")
    assert state["notes"][0]["answer"] == personas.NOTHING_FOUND["jules"]
    assert model.calls == 2


def proposing_buzz(monkeypatch):
    async def add_item(item: str, qty: float, unit: str) -> str:
        raise AssertionError("a write must not run from the model")

    tool = StructuredTool.from_function(coroutine=add_item, name="add_item", description="Add to the pantry.")

    @asynccontextmanager
    async def server(client, spec):
        yield [t for t in [tool] if t.name in spec["tools"]], []

    monkeypatch.setattr(specialists, "open_server", server)
    call = {"name": "add_item", "args": {"item": "milk", "qty": 1, "unit": "l"}, "id": "c1"}
    note = json.dumps({"flair": "", "answer": "I'll add 1 l of milk.", "sources": ["pantry/add_item"], "handoff": []})
    return [
        route_json(["buzz"], pantry_action="add"),
        AIMessage("", tool_calls=[call]),
        "done",
        note,
        answer_json("Buzz will add 1 l of milk once you confirm.", ["buzz"]),
    ]


async def test_a_confirmed_pantry_change_runs_once_and_is_cleared(monkeypatch):
    graph, _ = graph_with(proposing_buzz(monkeypatch))
    state = await run_graph(graph, "I bought a litre of milk", "thread-20")
    assert state["pending_pantry_change"]["calls"][0]["tool"] == "add_item"
    ran = []

    async def run_confirmed(client, spec, calls):
        ran.append(calls)
        return [{"server": "pantry", "name": "add_item", "ok": True}]

    monkeypatch.setattr(specialists, "run_confirmed", run_confirmed)
    proposal_id = state["pending_pantry_change"]["id"]
    await apply_pantry_change("thread-20", proposal_id, graph, client=object())
    assert await apply_pantry_change("thread-20", proposal_id, graph, client=object()) == []
    assert len(ran) == 1


async def test_a_pantry_change_stays_pending_when_the_server_is_down(monkeypatch):
    graph, _ = graph_with(proposing_buzz(monkeypatch))
    state = await run_graph(graph, "I bought a litre of milk", "thread-21")
    proposal_id = state["pending_pantry_change"]["id"]

    async def run_confirmed(client, spec, calls):
        return [{"server": "pantry", "name": "connect", "ok": False}]

    monkeypatch.setattr(specialists, "run_confirmed", run_confirmed)
    await apply_pantry_change("thread-21", proposal_id, graph, client=object())
    config = {"configurable": {"thread_id": "thread-21"}}
    assert (await graph.aget_state(config)).values["pending_pantry_change"] is not None
    await drop_pantry_change("thread-21", "an-older-id", graph)
    assert (await graph.aget_state(config)).values["pending_pantry_change"] is not None
    await drop_pantry_change("thread-21", proposal_id, graph)
    assert (await graph.aget_state(config)).values["pending_pantry_change"] is None


async def test_a_click_on_an_older_proposal_runs_nothing(monkeypatch):
    graph, _ = graph_with(proposing_buzz(monkeypatch))
    await run_graph(graph, "I bought a litre of milk", "thread-22")
    ran = []

    async def run_confirmed(client, spec, calls):
        ran.append(calls)
        return []

    monkeypatch.setattr(specialists, "run_confirmed", run_confirmed)
    assert await apply_pantry_change("thread-22", "an-older-id", graph, client=object()) == []
    assert ran == []


async def test_a_batch_cut_off_halfway_keeps_only_the_calls_that_never_ran(monkeypatch):
    graph, _ = graph_with(proposing_buzz(monkeypatch))
    state = await run_graph(graph, "I bought a litre of milk", "thread-23")
    config = {"configurable": {"thread_id": "thread-23"}}
    eggs = {"tool": "add_item", "args": {"item": "eggs", "qty": 6, "unit": "piece"}}
    batch = {**state["pending_pantry_change"], "calls": [*state["pending_pantry_change"]["calls"], eggs]}
    await graph.aupdate_state(config, {"pending_pantry_change": batch}, as_node="close_turn")

    async def run_confirmed(client, spec, calls):
        return [
            {"server": "pantry", "name": "add_item", "ok": True},
            {"server": "pantry", "name": "connect", "ok": False},
        ]

    monkeypatch.setattr(specialists, "run_confirmed", run_confirmed)
    await apply_pantry_change("thread-23", batch["id"], graph, client=object())
    assert (await graph.aget_state(config)).values["pending_pantry_change"]["calls"] == [eggs]


async def test_a_voice_turn_never_reaches_an_ollama_at_a_network_address_even_our_server():
    direct = {"ollama_url": "http://10.0.0.5:11434", "model_server": "gpu-server"}
    remote = {**SETTINGS, "runtime": {**SETTINGS["runtime"], **direct}}
    model = ScriptedModel(responses=[route_json([], reply="Hi!")])
    graph = build_graph(remote, {"shawn": model, "gus": model, "specialist": model}, InMemorySaver())
    state = await run_graph(graph, "I'm allergic to sesame", "thread-remote", input_mode="voice")
    assert state["messages"][-1].content == personas.HOSTED_VOICE
    assert model.calls == 0


async def test_a_thread_with_a_spoken_turn_stays_off_a_hosted_model():
    saver = InMemorySaver()
    model = ScriptedModel(responses=[route_json([], reply="Noted.")])
    local = build_graph(SETTINGS, {"shawn": model, "gus": model, "specialist": model}, saver)
    await run_graph(local, "I'm allergic to sesame", "thread-mixed", input_mode="voice")
    hosted_settings = {**SETTINGS, "runtime": {**SETTINGS["runtime"], "provider": "google"}}
    hosted_model = ScriptedModel(responses=[route_json([], reply="Hi!")])
    hosted = build_graph(
        hosted_settings, {"shawn": hosted_model, "gus": hosted_model, "specialist": hosted_model}, saver
    )
    state = await run_graph(hosted, "hi", "thread-mixed")
    assert state["messages"][-1].content == personas.HOSTED_VOICE_HISTORY
    assert hosted_model.calls == 0


async def test_a_message_saved_before_tagging_counts_as_spoken():
    hosted = {**SETTINGS, "runtime": {**SETTINGS["runtime"], "provider": "google"}}
    model = ScriptedModel(responses=[route_json([], reply="Hi!")])
    graph = build_graph(hosted, {"shawn": model, "gus": model, "specialist": model}, InMemorySaver())
    config = {"configurable": {"thread_id": "thread-old"}}
    await graph.ainvoke({"messages": [HumanMessage("saved before tagging")], "input_mode": "text"}, config=config)
    state = await run_graph(graph, "hi", "thread-old")
    assert state["messages"][-1].content == personas.HOSTED_VOICE_HISTORY
    assert model.calls == 1


def test_a_cloud_model_behind_the_local_ollama_is_not_local():
    assert is_local(SETTINGS)
    cloud = {**SETTINGS, "models": {**SETTINGS["models"], "specialists": "gpt-oss:120b-cloud"}}
    assert not is_local(cloud)


def test_our_gpu_server_counts_as_local_only_through_the_ssh_tunnel():
    tunnel = {**SETTINGS, "runtime": {**SETTINGS["runtime"], "ollama_url": "http://127.0.0.1:11435"}}
    assert is_local(merge(tunnel, {"runtime": {"model_server": "gpu-server"}}))
    direct = merge(tunnel, {"runtime": {"ollama_url": "http://192.168.1.20:11434", "model_server": "gpu-server"}})
    assert not is_local(direct)


def test_the_local_model_ignores_proxy_settings(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:8080")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example:8080")
    client = make_models(SETTINGS)["shawn"]._async_client._client
    assert not client.trust_env
    assert not client._mounts
    assert client.timeout.read == SETTINGS["limits"]["max_turn_seconds"]


async def test_the_local_model_never_sends_an_ollama_api_key(monkeypatch):
    monkeypatch.setenv("OLLAMA_API_KEY", "dummy-key")
    model = make_models(SETTINGS)["shawn"]
    for http in (model._client._client, model._async_client._client):
        request = http.build_request("POST", "/api/chat")
        assert request.headers["authorization"] == "Bearer dummy-key"
        for hook in http.event_hooks["request"]:
            done = hook(request)
            if asyncio.iscoroutine(done):
                await done
        assert "authorization" not in request.headers


def test_runtime_settings_that_cross_the_line_are_refused_at_start():
    server = {"model_server": "gpu-server", "ollama_url": "http://127.0.0.1:11435"}
    assert runtime_problem(merge(SETTINGS, {"runtime": server})) is None
    hosted = merge(SETTINGS, {"runtime": {**server, "provider": "google"}})
    assert "provider must be ollama" in runtime_problem(hosted)
    for name in ("gpu-server", None):
        direct = merge(SETTINGS, {"runtime": {"ollama_url": "http://192.168.1.20:11434", "model_server": name}})
        assert "network address has no login" in runtime_problem(direct)
        assert not on_laptop(direct)
    unnamed = merge(SETTINGS, {"runtime": {"ollama_url": "http://127.0.0.1:11435", "model_server": None}})
    assert "name it in runtime.model_server" in runtime_problem(unnamed)
    with pytest.raises(ValueError, match="provider must be ollama"):
        make_models(hosted)
    laptop = merge(SETTINGS, {"runtime": {"ollama_url": "http://127.0.0.1:11434", "model_server": None}})
    assert on_laptop(laptop)
    assert not on_laptop(merge(SETTINGS, {"runtime": server}))


async def test_a_model_call_that_times_out_is_a_runtime_that_is_down():
    class HungModel:
        async def ainvoke(self, messages, config=None, **kwargs):
            raise httpx.ReadTimeout("no answer in time")

    with pytest.raises(RuntimeDown):
        await call_model(HungModel(), [])


@pytest.mark.parametrize("url", ["http://localhost", "https://127.0.0.1", "127.0.0.1:11434", "ftp://127.0.0.1:11434"])
def test_an_ollama_url_that_would_reach_another_port_or_scheme_is_refused(url):
    settings = merge(SETTINGS, {"runtime": {"ollama_url": url, "model_server": None}})
    assert runtime_problem(settings)
    assert not on_laptop(settings)


def test_the_ollama_client_follows_no_redirect_and_uses_no_proxy():
    kwargs = ollama_client_kwargs(SETTINGS)
    assert kwargs["follow_redirects"] is False
    assert kwargs["trust_env"] is False
    assert is_cloud_tag("gpt-oss:120b-cloud") and not is_cloud_tag("qwen3.5:4b")


async def test_a_model_call_that_keeps_streaming_past_the_limit_is_a_runtime_down():
    class Slow:
        client_kwargs = {"timeout": 0.05}

        async def ainvoke(self, messages, config=None, **kwargs):
            await asyncio.sleep(1)

    with pytest.raises(RuntimeDown, match="longer than"):
        await call_model(Slow(), [])


@pytest.mark.parametrize(
    ("question", "active", "own"),
    [
        ("Scale my cake recipe to 6 servings", "r011", True),
        ("Scale my recipe to 6 servings", "r011", False),
        ("Scale my pancake recipe to 6 servings", "r011", False),
        ("My cake recipe is for a 20 cm tin", None, True),
        ("Scale the thin pancakes to 6", "r011", False),
    ],
)
def test_the_users_own_recipe_is_never_the_last_dish(question, active, own):
    state = {"question": question, "active_recipe_id": active}
    assert graph_module.own_recipe(state, SETTINGS) is own
