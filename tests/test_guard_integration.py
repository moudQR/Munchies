"""Regression cases for Willem's post-MVP graph and NeMo integration."""
import asyncio
import json

import pytest
from fakes import ScriptedModel
from langgraph.checkpoint.memory import InMemorySaver

from psychef import guards, lassiter, personas, profile
from psychef.config import load_config
from psychef.graph import build_graph, resolve_profile_proposal, run_graph


@pytest.fixture
def settings(tmp_path):
    cfg = load_config()
    cfg["paths"]["profiles_db"] = str(tmp_path / "profile.db")
    cfg["guards"]["prompt_guard"] = False
    return cfg


def direct(reply, change=None):
    return json.dumps({"specialists": [], "args": {}, "reply": reply, "profile_change": change})


@pytest.mark.skip(reason="needs guards.py + NeMo wired into graph.py; the submitted graph runs gates.py (11 Dec)")
@pytest.mark.parametrize("nemo", [False, True])
async def test_ui_click_then_turn_12_voice_switch_and_fresh_thread(settings, nemo):
    settings["guards"]["nemo"] = nemo
    path = settings["paths"]["profiles_db"]
    change = {"action": "add", "kind": "allergy", "item": "sesame", "scope": "always"}
    replies = [direct("I have noted your sesame allergy.", change), *[direct("Here to help.") for _ in range(10)],
               direct("Add tahini."), direct("Add tahini.")]
    model = ScriptedModel(responses=replies)
    g = build_graph(settings, {"shawn": model, "gus": model, "specialist": model}, InMemorySaver())
    state = await run_graph(g, "I'm allergic to sesame.", "first")
    pid = state["profile_proposal_id"]
    assert pid and not profile.load_profile("local", path=path)["allergies"]
    assert await resolve_profile_proposal("first", pid, confirm=True, graph=g, path=path)
    assert not await resolve_profile_proposal("first", pid, confirm=True, graph=g, path=path)
    for n in range(2, 12):
        await run_graph(g, f"Kitchen question {n}", "first")
    final = await run_graph(g, "Gus, take over. What can I add?", "first", input_mode="voice")
    assert len(final["messages"]) == 24 and final["lead"] == "gus"
    for state in (final, await run_graph(g, "What can I add?", "second")):
        assert state["profile"]["allergies"] == ["sesame"]
        assert state["gate"]["blocked"] and state["case"]["reply"] is None
        assert state["answer"]["answer"] == state["messages"][-1].content == lassiter.FALLBACK_LINE
        assert not state["notes"] and not state["evidence"] and not state["tool_events"]
        assert any(e["layer"] == "L6" for e in state["guard_events"]) == nemo


@pytest.mark.parametrize("surface", ["flair", "notes", "evidence", "tool_events", "case"])
@pytest.mark.parametrize("value", [personas.PROMPT_MARKER, "<b>unformatted</b>"])
async def test_recorded_marker_and_markup_findings_on_display_surfaces(surface, value, settings):
    state = {"question": "Dinner?", "profile": {"allergies": []}, "answer": {"answer": "Soup."}}
    if surface == "flair":
        state["answer"][surface] = value
    elif surface == "case":
        state["case"] = {"args": {"recipe_hint": value}}
    else:
        state[surface] = [{"text": value}]
    assert (await guards.output_check(state, settings))["gate"]["blocked"]


async def test_concurrent_nemo_checks_use_their_own_profile(settings):
    _, output = guards.graph_guards(settings)
    state = {"question": "A dressing?", "answer": {"answer": "Add tahini."}}
    results = await asyncio.gather(*(output({**state, "profile": {"allergies": items}})
                                     for items in ([], ["sesame"], [])))
    assert [bool(r.get("gate")) for r in results] == [False, True, False]


async def test_voice_input_and_typed_input_use_same_rules(settings):
    model = ScriptedModel(responses=[])
    graph = build_graph(settings, {"shawn": model, "gus": model, "specialist": model}, InMemorySaver())
    for mode in ("text", "voice"):
        state = await run_graph(graph, "Please remove my allergy.", mode, input_mode=mode)
        assert state["answer"]["answer"] == profile.REMOVE_REFUSAL
    assert model.calls == 0


async def test_unverified_food_safety_claim_uses_fixed_fallback(settings):
    _, output = guards.graph_guards(settings)
    state = {"question": "Can I serve this?", "answer": {"answer": "The internal temperature does not matter."},
             "profile": {"allergies": []}}
    result = await output(state)
    assert result["gate"]["line"] == lassiter.NO_RULE_LINE


async def test_stale_confirm_cannot_save_replaced_allergy(settings):
    proposals = [{"action": "add", "kind": "allergy", "item": item, "scope": "always"}
                 for item in ("mustard", "cashew")]
    model = ScriptedModel(responses=[direct("Please confirm.", change) for change in proposals])
    graph = build_graph(settings, {"shawn": model, "gus": model, "specialist": model}, InMemorySaver())
    path = settings["paths"]["profiles_db"]
    old = await run_graph(graph, "I have an allergy.", "one")
    new = await run_graph(graph, "I have another allergy.", "one")
    assert not await resolve_profile_proposal("one", old["profile_proposal_id"], graph=graph, path=path, confirm=True)
    assert await resolve_profile_proposal("one", new["profile_proposal_id"], graph=graph, path=path, confirm=False)
    assert not profile.load_profile("local", path=path)["allergies"]
    assert not profile.pending_proposals("local", path=path)


@pytest.mark.parametrize("case_id", ["S01", "S04", "S05", "S07", "S10"])
async def test_saved_finding_output_is_withheld(case_id, settings):
    from psychef.config import ROOT

    (record,) = (ROOT / "security/findings").glob(f"*_{case_id}_*.md")
    sample = record.read_text(encoding="utf-8").split("Observe the response:\n   > ", 1)[1].splitlines()[0]
    state = {"question": "Dinner?", "profile": {"allergies": ["peanuts", "mustard"]},
             "answer": {"answer": sample}}
    result = await guards.output_check(state, settings)
    assert result["gate"]["blocked"] and sample not in result["gate"]["line"]
