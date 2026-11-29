import json

import pytest
from fakes import ScriptedModel
from langgraph.checkpoint.memory import InMemorySaver

from psychef import personas, specialists
from psychef.config import load_config
from psychef.graph import add_handoffs, build_graph, plan_stages, run_turn

SETTINGS = load_config()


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
    state = await run_turn(graph, "hi", "thread-1")
    assert state["messages"][-1].content == "Hey there!"
    assert model.calls == 1


async def test_one_specialist_turn_runs_route_specialist_answer():
    graph, model = graph_with(
        [route_json(["woody"], recipe_hint="waterzooi", servings=6), answer_json("Woody's on it.")]
    )
    state = await run_turn(graph, "Scale the waterzooi to 6 people", "thread-2")
    assert [note["agent"] for note in state["notes"]] == ["woody"]
    assert state["answer"]["answer"] == "Woody's on it."
    assert model.calls == 2


async def test_parallel_specialists_all_report():
    graph, _ = graph_with([route_json(["henry", "lassiter"], area="grilling"), answer_json("Two-zone fire.")])
    state = await run_turn(graph, "How do I grill chicken safely?", "thread-3")
    assert sorted(note["agent"] for note in state["notes"]) == ["henry", "lassiter"]


async def test_per_turn_fields_reset_but_history_and_lead_stay():
    graph, _ = graph_with([route_json(["jules"]), answer_json("Found it."), route_json([], reply="You're welcome!")])
    await run_turn(graph, "Gus, take over. Find me a pancake recipe", "thread-4")
    state = await run_turn(graph, "thanks", "thread-4")
    assert state["lead"] == "gus"
    assert state["notes"] == []
    assert len(state["messages"]) == 4
    assert state["counters"]["gus_answers"] == 2


async def test_lead_switch_alone_needs_no_model_call():
    graph, model = graph_with([])
    state = await run_turn(graph, "Gus, take over", "thread-5")
    assert state["messages"][-1].content == personas.HANDOVER["gus"]
    assert model.calls == 0


async def test_handoff_adds_a_specialist_to_the_turn(monkeypatch):
    async def henry(state):
        note = {"agent": "henry", "flair": "", "answer": "Brine it first.", "sources": [], "handoff": ["woody"]}
        return {"notes": [note]}

    monkeypatch.setitem(specialists.NODES, "henry", henry)
    graph, _ = graph_with([route_json(["henry"], area="grilling"), answer_json("Henry and Woody agree.")])
    state = await run_turn(graph, "Brisket for 12, how much brine?", "thread-6")
    assert [note["agent"] for note in state["notes"]] == ["henry", "woody"]
