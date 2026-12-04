import asyncio
import json
from contextlib import asynccontextmanager

import pytest
from fakes import ScriptedModel
from langgraph.checkpoint.memory import InMemorySaver

from psychef import graph as graph_module
from psychef import personas, specialists, stub_retrieve
from psychef.config import load_config
from psychef.graph import add_handoffs, build_graph, plan_stages, run_graph

SETTINGS = load_config()


@asynccontextmanager
async def empty_server(client, spec):
    yield [], []


@pytest.fixture(autouse=True)
def no_retrieval_or_servers(monkeypatch):
    monkeypatch.setattr(stub_retrieve, "retrieve", lambda *args, **kwargs: [])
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
        (["jules", "madeleine", "henry"], {}, [["henry"], ["jules"], ["madeleine"]]),
        ([], {}, []),
    ],
)
def test_plan_stages_orders_dependent_specialists(chosen, args, stages):
    assert plan_stages(chosen, args) == stages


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
    graph, model = graph_with(
        [route_json(["woody"], recipe_hint="waterzooi", servings=6), answer_json("Woody's on it.")]
    )
    state = await run_graph(graph, "Scale the waterzooi to 6 people", "thread-2")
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


async def test_two_turns_sent_at_once_on_one_thread_both_stay_in_the_history(monkeypatch, tmp_path):
    use_shared_graph(monkeypatch, tmp_path, ["One.", "Two."])
    assert await two_turns_at_once("thread-race") == ["first", "One.", "second", "Two."]


def test_run_turn_works_again_in_a_new_event_loop_after_closing(monkeypatch, tmp_path):
    use_shared_graph(monkeypatch, tmp_path, ["One.", "Two.", "Three.", "Four."])
    assert asyncio.run(two_turns_at_once("loop-1")) == ["first", "One.", "second", "Two."]
    assert asyncio.run(two_turns_at_once("loop-2")) == ["first", "Three.", "second", "Four."]


async def test_allergy_is_reloaded_every_turn_and_holds_at_turn_12_after_a_switch_and_in_a_new_thread(monkeypatch):
    saved = {"allergies": ["peanuts"], "intolerances": [], "diets": [], "dislikes": [], "guests": []}
    seen = []

    def load_profile(user_id):
        return {key: list(value) for key, value in saved.items()}

    def retrieve(*args, allergens=(), **kwargs):
        seen.append(allergens)
        return []

    monkeypatch.setattr(graph_module.stubs, "load_profile", load_profile)
    monkeypatch.setattr(stub_retrieve, "retrieve", retrieve)
    small_talk = [route_json([], reply="Sure.") for _ in range(11)]
    cookies = [route_json(["jules"], recipe_hint="cookies"), answer_json("Nothing safe found.")]
    graph, _ = graph_with([*small_talk, *cookies, *cookies])
    for turn in range(1, 12):
        if turn == 6:
            saved["guests"] = ["sesame"]
        await run_graph(graph, f"chat {turn}", "long-thread")
    state = await run_graph(graph, "Gus, take over. Which cookies can I bake?", "long-thread")
    assert state["lead"] == "gus"
    assert len(state["messages"]) == 24
    assert seen == [["peanuts", "sesame"]]
    await run_graph(graph, "Which cookies can I bake?", "new-thread")
    assert seen[-1] == ["peanuts", "sesame"]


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
    monkeypatch.setattr(stub_retrieve, "retrieve", retrieve)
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
    assert result["note"]["answer"] == personas.NOTHING_FOUND["lassiter"]
    assert result["tool_events"] == []


async def test_specialist_without_evidence_answers_with_its_fixed_line_and_no_model_call():
    graph, model = graph_with([route_json(["jules"]), answer_json("Nobody has it.")])
    state = await run_graph(graph, "Find me a durian cheesecake", "thread-7")
    assert state["notes"][0]["answer"] == personas.NOTHING_FOUND["jules"]
    assert model.calls == 2
