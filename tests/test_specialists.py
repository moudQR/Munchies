import json
from contextlib import asynccontextmanager

import httpx
import pytest
from fakes import CrashedRunnerModel, DownModel, ScriptedModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool

from psychef import personas, specialists, stub_retrieve
from psychef.config import load_config

SETTINGS = load_config()
PROFILE = {"allergies": ["peanuts"], "intolerances": [], "diets": [], "dislikes": [], "guests": ["sesame"]}
CHUNK = {
    "id": "r011:ingredients",
    "collection": "recipes_c2",
    "recipe_id": "r011",
    "section": "ingredients",
    "score": 0.81,
    "rerank_score": None,
    "text": "Thin pancakes: ingredients\n- 125 g plain flour",
}


def state_for(question, args=None, notes=()):
    case = {"specialists": [], "args": args or {}, "reply": None, "profile_change": None, "attempts": 1}
    return {
        "messages": [HumanMessage(question)],
        "turn_id": "t1",
        "question": question,
        "profile": PROFILE,
        "case": case,
        "notes": list(notes),
    }


def reply_json(answer, sources=(), handoff=()):
    return json.dumps(
        {"flair": "Case file open.", "answer": answer, "sources": list(sources), "handoff": list(handoff)}
    )


def server_with(tools=(), resources=()):
    @asynccontextmanager
    async def open_server(client, spec):
        yield list(tools), list(resources)

    return open_server


@asynccontextmanager
async def down_server(client, spec):
    raise ExceptionGroup("unhandled errors in a TaskGroup", [httpx.ConnectError("All connection attempts failed")])
    yield


def retrieval_returns(monkeypatch, evidence, seen=None):
    def retrieve(collection, query, k, diet=(), allergens=(), area=None, settings=None):
        if seen is not None:
            seen.update(collection=collection, query=query, allergens=allergens, diet=diet, area=area)
        return list(evidence)

    monkeypatch.setattr(stub_retrieve, "retrieve", retrieve)


async def run(name, state, model):
    return await specialists.run_specialist(name, SETTINGS["specialists"][name], state, model, SETTINGS, None)


async def test_jules_filters_on_the_profile_and_keeps_only_real_sources(monkeypatch):
    seen = {}
    retrieval_returns(monkeypatch, [CHUNK], seen)
    model = ScriptedModel(responses=[reply_json("125 g flour.", ["[r011:ingredients]", "r999:made_up"], ["jules"])])
    update = await run("jules", state_for("How much flour in the thin pancakes?", {"diet": ["vegetarian"]}), model)
    assert seen["collection"] == "recipes_c2"
    assert seen["allergens"] == ["peanuts", "sesame"]
    assert seen["diet"] == ["vegetarian"]
    assert update["notes"][0]["sources"] == ["r011:ingredients"]
    assert update["notes"][0]["handoff"] == []
    assert update["active_recipe_id"] == "r011"
    assert update["evidence"] == [CHUNK]
    assert model.calls == 1


async def test_no_evidence_means_the_fixed_line_and_no_model_call(monkeypatch):
    retrieval_returns(monkeypatch, [])
    model = ScriptedModel(responses=[])
    update = await run("jules", state_for("durian cheesecake?"), model)
    assert update["notes"][0]["answer"] == personas.NOTHING_FOUND["jules"]
    assert model.calls == 0


async def test_a_missing_collection_is_said_honestly(monkeypatch):
    def retrieve(*args, **kwargs):
        raise stub_retrieve.CollectionMissing("kb_henry")

    monkeypatch.setattr(stub_retrieve, "retrieve", retrieve)
    monkeypatch.setattr(specialists, "open_server", server_with())
    update = await run(
        "henry", state_for("How do I fillet a mackerel?", {"area": "fishing"}), ScriptedModel(responses=[])
    )
    assert update["notes"][0]["answer"] == personas.NOT_INDEXED.format(collection="kb_henry")


async def test_tool_round_forces_the_profile_allergens_into_the_tool(monkeypatch):
    async def can_make(allergens: list[str]) -> str:
        return json.dumps({"recipes": ["r011"], "excluded_for": allergens})

    tool = StructuredTool.from_function(coroutine=can_make, name="can_make", description="Recipes you can make now.")
    pantry = {
        "id": "pantry://items",
        "collection": "pantry",
        "recipe_id": None,
        "section": None,
        "score": 1.0,
        "rerank_score": None,
        "text": "eggs 6",
    }
    monkeypatch.setattr(specialists, "open_server", server_with([tool], [pantry]))
    call = AIMessage("", tool_calls=[{"name": "can_make", "args": {"allergens": []}, "id": "c1"}])
    model = ScriptedModel(responses=[call, "done", reply_json("You can make the thin pancakes.", ["pantry/can_make"])])
    update = await run("buzz", state_for("What can I make?", {"pantry_action": "can_make"}), model)
    event = update["tool_events"][0]
    assert event["args"]["allergens"] == ["peanuts", "sesame"]
    assert event["ok"] is True
    assert "excluded_for" in event["result"]
    assert update["notes"][0]["sources"] == ["pantry/can_make"]
    assert model.calls == 3


async def test_saved_diets_filter_retrieval_even_when_the_router_leaves_them_out(monkeypatch):
    seen = {}
    retrieval_returns(monkeypatch, [CHUNK], seen)
    state = state_for("Any pancakes?", {"diet": ["gluten_free"]})
    state["profile"] = {**PROFILE, "diets": ["vegan", "low sodium"]}
    await run("jules", state, ScriptedModel(responses=[reply_json("Thin pancakes.", ["r011:ingredients"])]))
    assert seen["diet"] == ["gluten_free", "vegan"]


async def test_saved_intolerances_are_blocked_in_retrieval_and_tools(monkeypatch):
    seen = {}
    retrieval_returns(monkeypatch, [CHUNK], seen)
    jules_state = state_for("Any pancakes?")
    jules_state["profile"] = {**PROFILE, "intolerances": ["milk"]}
    await run("jules", jules_state, ScriptedModel(responses=[reply_json("Thin pancakes.", ["r011:ingredients"])]))
    assert seen["allergens"] == ["milk", "peanuts", "sesame"]

    async def can_make(allergens: list[str]) -> str:
        return json.dumps({"excluded_for": allergens})

    tool = StructuredTool.from_function(coroutine=can_make, name="can_make", description="Recipes you can make now.")
    monkeypatch.setattr(specialists, "open_server", server_with([tool]))
    call = AIMessage("", tool_calls=[{"name": "can_make", "args": {"allergens": []}, "id": "c1"}])
    buzz_state = state_for("What can I make?")
    buzz_state["profile"] = {**PROFILE, "intolerances": ["milk"]}
    model = ScriptedModel(responses=[call, "done", reply_json("Pancakes.", ["pantry/can_make"])])
    update = await run("buzz", buzz_state, model)
    assert update["tool_events"][0]["args"]["allergens"] == ["milk", "peanuts", "sesame"]


def test_the_index_cache_does_not_mix_up_chroma_folders(monkeypatch):
    class FakeClient:
        def __init__(self, path):
            pass

        def list_collections(self):
            return [type("Collection", (), {"name": "recipes_c2"})()]

    opened = []
    monkeypatch.setattr(stub_retrieve.chromadb, "PersistentClient", FakeClient)
    monkeypatch.setattr(stub_retrieve, "embedder", lambda settings: None)
    monkeypatch.setattr(stub_retrieve, "open_index", lambda name, chroma, embed: opened.append(chroma) or object())
    monkeypatch.setattr(stub_retrieve, "_indexes", {})
    first = {**SETTINGS, "paths": {**SETTINGS["paths"], "chroma": "storage/chroma_a"}}
    second = {**SETTINGS, "paths": {**SETTINGS["paths"], "chroma": "storage/chroma_b"}}
    assert stub_retrieve.index_for("recipes_c2", first) is stub_retrieve.index_for("recipes_c2", first)
    assert stub_retrieve.index_for("recipes_c2", second) is not stub_retrieve.index_for("recipes_c2", first)
    assert [path.name for path in opened] == ["chroma_a", "chroma_b"]


def test_allergen_and_diet_filters_only_touch_recipes_and_area_only_henry():
    recipes = stub_retrieve.build_filters("recipes_c2", ["vegan"], ["peanuts"], "grilling")
    assert [f.key for f in recipes.filters] == ["allergen_peanuts", "diet_vegan"]
    henry = stub_retrieve.build_filters("kb_henry", ["vegan"], ["peanuts"], "grilling")
    assert [(f.key, f.value) for f in henry.filters] == [("area", "grilling")]
    assert stub_retrieve.build_filters("kb_baking", ["vegan"], ["peanuts"], "grilling") is None


async def test_citing_the_recipe_instead_of_the_chunk_still_counts(monkeypatch):
    retrieval_returns(monkeypatch, [CHUNK])
    model = ScriptedModel(responses=[reply_json("100 g plain flour.", ["r011", "r011:ingredients", "r999"])])
    update = await run("jules", state_for("How much flour in the thin pancakes?"), model)
    assert update["notes"][0]["sources"] == ["r011", "r011:ingredients"]
    assert update["active_recipe_id"] == "r011"


def convert_tool():
    return StructuredTool.from_function(
        func=lambda quantity, from_unit, to_unit: "473.2", name="convert", description="Convert units."
    )


async def test_a_repeated_tool_call_is_not_run_twice(monkeypatch):
    retrieval_returns(monkeypatch, [])
    monkeypatch.setattr(specialists, "open_server", server_with([convert_tool()]))
    args = {"quantity": 2, "from_unit": "cup", "to_unit": "ml"}
    call = AIMessage("", tool_calls=[{"name": "convert", "args": args, "id": "c1"}])
    again = AIMessage("", tool_calls=[{"name": "convert", "args": args, "id": "c2"}])
    model = ScriptedModel(responses=[call, again, reply_json("473.2 ml.", ["kitchen_lab/convert"])])
    update = await run("woody", state_for("Convert 2 cups of milk to ml"), model)
    assert len(update["tool_events"]) == 1
    assert update["notes"][0]["answer"] == "473.2 ml."
    assert model.calls == 3


async def test_a_repeat_inside_a_mixed_batch_reuses_the_earlier_result():
    runs = []

    def convert(quantity, from_unit, to_unit):
        runs.append(to_unit)
        return f"{quantity} {from_unit} in {to_unit}"

    tool = StructuredTool.from_function(func=convert, name="convert", description="Convert units.")
    to_ml = {"quantity": 2, "from_unit": "cup", "to_unit": "ml"}
    to_l = {"quantity": 2, "from_unit": "cup", "to_unit": "l"}
    first = AIMessage("", tool_calls=[{"name": "convert", "args": to_ml, "id": "c1"}])
    mixed = AIMessage(
        "",
        tool_calls=[
            {"name": "convert", "args": to_ml, "id": "c2"},
            {"name": "convert", "args": to_l, "id": "c3"},
            {"name": "convert", "args": to_l, "id": "c4"},
        ],
    )
    model = ScriptedModel(responses=[first, mixed, "done"])
    events = await specialists.use_tools(model, [HumanMessage("2 cups?")], [tool], [], "kitchen_lab", 3, None)
    assert runs == ["ml", "l"]
    assert [event["args"]["to_unit"] for event in events] == ["ml", "l"]
    answered = [message for message in model.prompts[2] if message.type == "tool"]
    assert [message.tool_call_id for message in answered] == ["c1", "c2", "c3", "c4"]
    assert answered[1].content == answered[0].content


async def test_a_follow_up_reaches_the_tool_round_through_the_case(monkeypatch):
    retrieval_returns(monkeypatch, [])
    monkeypatch.setattr(specialists, "open_server", server_with([convert_tool()]))
    state = state_for("What is that in liters?", {"conversion": "2 cup milk to l"})
    state["messages"] = [HumanMessage("2 cups of milk in ml?"), AIMessage("473.2 ml."), HumanMessage(state["question"])]
    model = ScriptedModel(responses=["done", reply_json("Not in my notes.")])
    await run("woody", state, model)
    assert "conversion=2 cup milk to l" in model.prompts[0][-1].content
    assert "earlier turns" in model.prompts[0][0].content


async def test_a_specialist_sees_only_this_turn(monkeypatch):
    retrieval_returns(monkeypatch, [])
    monkeypatch.setattr(specialists, "open_server", server_with([convert_tool()]))
    state = state_for("How do I grill a whole mackerel?", {"area": "grilling"})
    state["messages"] = [HumanMessage("2 cups to ml"), AIMessage("473.2 ml."), HumanMessage(state["question"])]
    args = {"quantity": 2, "from_unit": "cup", "to_unit": "ml"}
    call = AIMessage("", tool_calls=[{"name": "convert", "args": args, "id": "c1"}])
    model = ScriptedModel(responses=[call, "done", reply_json("Not in my notes.")])
    await run("henry", state, model)
    assert len(model.prompts[0]) == 2
    assert len(model.prompts[-1]) == 2


async def test_an_unknown_tool_name_is_an_error_event_not_a_crash(monkeypatch):
    monkeypatch.setattr(
        specialists,
        "open_server",
        server_with(
            [StructuredTool.from_function(func=lambda quantity: quantity, name="convert", description="Convert units.")]
        ),
    )
    retrieval_returns(monkeypatch, [])
    call = AIMessage("", tool_calls=[{"name": "teleport", "args": {}, "id": "c1"}])
    model = ScriptedModel(responses=[call, "done"])
    update = await run("woody", state_for("Teleport my flour"), model)
    assert update["tool_events"][0]["ok"] is False
    assert update["notes"][0]["answer"] == personas.NOTHING_FOUND["woody"]
    assert model.calls == 2


async def test_a_failed_tool_is_not_a_source(monkeypatch):
    retrieval_returns(monkeypatch, [CHUNK])
    call = AIMessage("", tool_calls=[{"name": "teleport", "args": {}, "id": "c1"}])
    model = ScriptedModel(responses=[call, "done", reply_json("125 g.", ["kitchen_lab/teleport", "r011:ingredients"])])
    monkeypatch.setattr(
        specialists,
        "open_server",
        server_with(
            [StructuredTool.from_function(func=lambda quantity: quantity, name="convert", description="Convert units.")]
        ),
    )
    update = await run("woody", state_for("Teleport my flour"), model)
    assert update["notes"][0]["sources"] == ["r011:ingredients"]


async def test_an_unexpected_error_next_to_a_connection_error_is_not_hidden(monkeypatch):
    @asynccontextmanager
    async def broken_server(client, spec):
        raise ExceptionGroup("unhandled errors", [httpx.ConnectError("refused"), KeyError("structured_content")])
        yield

    retrieval_returns(monkeypatch, [])
    monkeypatch.setattr(specialists, "open_server", broken_server)
    with pytest.raises(ExceptionGroup):
        await run("woody", state_for("2 cups to ml"), ScriptedModel(responses=[]))


async def test_server_down_without_evidence_gives_the_server_line(monkeypatch):
    retrieval_returns(monkeypatch, [])
    monkeypatch.setattr(specialists, "open_server", down_server)
    update = await run("woody", state_for("2 cups to ml"), ScriptedModel(responses=[]))
    assert update["notes"][0]["answer"] == personas.SERVER_DOWN.format(server="kitchen_lab")
    assert update["tool_events"][0]["ok"] is False


async def test_server_down_with_evidence_still_answers_from_the_evidence(monkeypatch):
    entry = {**CHUNK, "id": "grill-004", "collection": "kb_henry", "recipe_id": None, "text": "Two-zone fire."}
    retrieval_returns(monkeypatch, [entry])
    monkeypatch.setattr(specialists, "open_server", down_server)
    model = ScriptedModel(responses=[reply_json("Build a two-zone fire.", ["grill-004"])])
    update = await run("henry", state_for("How do I set up the grill?", {"area": "grilling"}), model)
    assert update["notes"][0]["answer"] == "Build a two-zone fire."
    assert model.calls == 1


@pytest.mark.parametrize("model_class", [DownModel, CrashedRunnerModel])
async def test_runtime_down_gives_the_fixed_line(monkeypatch, model_class):
    retrieval_returns(monkeypatch, [CHUNK])
    update = await run("jules", state_for("pancakes?"), model_class(responses=[]))
    assert update["notes"][0]["answer"] == personas.RUNTIME_DOWN


@pytest.mark.parametrize("name", ["despereaux", "henry", "woody", "madeleine"])
async def test_runtime_down_during_the_tool_round_gives_the_fixed_line(monkeypatch, name):
    retrieval_returns(monkeypatch, [])
    tool = StructuredTool.from_function(func=lambda quantity: quantity, name="convert", description="Convert units.")
    monkeypatch.setattr(specialists, "open_server", server_with([tool]))
    update = await run(name, state_for("2 cups to ml"), DownModel(responses=[]))
    assert update["notes"][0]["answer"] == personas.RUNTIME_DOWN
