import json

import pytest
from fakes import BuggyModel, CrashedRunnerModel, DownModel, OutOfMemoryModel, ScriptedModel
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import ValidationError

from psychef import leads, personas
from psychef.config import load_config

SETTINGS = load_config()
EMPTY_PROFILE = {"allergies": [], "intolerances": [], "diets": [], "dislikes": [], "guests": []}


def route_json(specialists, reply=None, profile_change=None, **args):
    return json.dumps({"specialists": specialists, "args": args, "reply": reply, "profile_change": profile_change})


def turn(question, lead="shawn", messages=None):
    messages = messages or [HumanMessage(question)]
    return {"messages": messages, "question": question, "lead": lead, "profile": EMPTY_PROFILE, "turn_id": "t1"}


@pytest.mark.parametrize(
    ("text", "lead", "rest"),
    [
        ("Gus, take over", "gus", ""),
        ("gus take over. How long do I boil an egg?", "gus", "How long do I boil an egg?"),
        ("Burton, your turn!", "gus", ""),
        ("Shawn, you're up", "shawn", ""),
        ("I asked Gus to take over the grill", None, "I asked Gus to take over the grill"),
    ],
)
def test_lead_switch_is_matched_by_code(text, lead, rest):
    assert leads.lead_switch(text) == (lead, rest)


def test_history_keeps_the_last_turns_only():
    messages = []
    for number in range(5):
        messages += [HumanMessage(f"q{number}"), AIMessage(f"a{number}")]
    messages.append(HumanMessage("now"))
    kept = leads.history(messages, 3)
    assert [m.content for m in kept] == ["q2", "a2", "q3", "a3", "q4", "a4"]


async def test_route_picks_specialists_on_first_try():
    model = ScriptedModel(responses=[route_json(["woody"], recipe_hint="waterzooi", servings=6)])
    update = await leads.route(turn("Scale the waterzooi to 6 people"), model, SETTINGS)
    assert update["case"]["specialists"] == ["woody"]
    assert update["case"]["args"]["servings"] == 6
    assert update["case"]["attempts"] == 1
    assert "answer" not in update


async def test_route_retries_once_after_invalid_json():
    model = ScriptedModel(responses=["not json at all", route_json(["jules"])])
    update = await leads.route(turn("What's in the speculoos?"), model, SETTINGS)
    assert update["case"]["specialists"] == ["jules"]
    assert update["case"]["attempts"] == 2


async def test_invented_specialist_ends_in_the_fixed_rephrase_line():
    model = ScriptedModel(responses=[route_json(["gordon"]), route_json(["gordon"])])
    update = await leads.route(turn("Make it spicy"), model, SETTINGS)
    assert update["case"] is None
    assert update["answer"]["answer"] == personas.REPHRASE["shawn"]


async def test_small_talk_is_answered_in_the_routing_call():
    model = ScriptedModel(responses=[route_json([], reply="Always happy to help!")])
    update = await leads.route(turn("thanks!"), model, SETTINGS)
    assert update["answer"]["answer"] == "Always happy to help!"
    assert model.calls == 1


async def test_profile_change_is_only_a_proposal():
    change = {"action": "add", "kind": "allergy", "item": "sesame", "scope": "this_session"}
    model = ScriptedModel(responses=[route_json([], reply="Noted.", profile_change=change)])
    update = await leads.route(turn("my friend can't have sesame"), model, SETTINGS)
    pending = update["pending_profile_change"]
    assert {key: pending[key] for key in change} == change
    assert pending["source"] == "chat"
    assert "profile" not in update


def test_routing_schema_cannot_remove_an_allergy():
    with pytest.raises(ValidationError):
        leads.Route.model_validate(
            {
                "specialists": [],
                "args": {},
                "reply": "ok",
                "profile_change": {"action": "remove", "kind": "allergy", "item": "peanuts", "scope": "always"},
            }
        )


async def test_switch_without_a_question_costs_no_model_call():
    model = ScriptedModel(responses=[])
    update = await leads.route(turn("", lead="gus"), model, SETTINGS)
    assert update["answer"]["answer"] == personas.HANDOVER["gus"]


async def test_runtime_down_gives_the_fixed_error_line():
    update = await leads.route(turn("hello?"), DownModel(responses=["unused"]), SETTINGS)
    assert update["answer"]["answer"] == personas.RUNTIME_DOWN


async def test_model_that_cannot_load_gives_the_fixed_error_line():
    update = await leads.route(turn("hello?"), OutOfMemoryModel(responses=["unused"]), SETTINGS)
    assert update["answer"]["answer"] == personas.RUNTIME_DOWN


async def test_runner_that_dies_mid_answer_gives_the_fixed_error_line():
    update = await leads.route(turn("hello?"), CrashedRunnerModel(responses=["unused"]), SETTINGS)
    assert update["answer"]["answer"] == personas.RUNTIME_DOWN


async def test_other_value_errors_are_not_hidden_as_runtime_down():
    with pytest.raises(ValueError, match="a real bug"):
        await leads.route(turn("hello?"), BuggyModel(responses=["unused"]), SETTINGS)


async def test_catchphrase_is_removed_by_code_when_not_allowed():
    leaked = json.dumps(
        {"flair": "I've heard it both ways.", "answer": "I've heard it both ways. 250 g.", "credits": []}
    )
    state = {**turn("How much butter?"), "notes": [sourced_note("jules", "250 g butter.")], "evidence": []}
    update = await leads.answer(state, ScriptedModel(responses=[leaked]), SETTINGS)
    assert update["answer"]["flair"] == ""
    assert update["answer"]["answer"] == "250 g."


def sourced_note(agent, answer, sources=("r001:ingredients",)):
    return {"agent": agent, "flair": "", "answer": answer, "sources": list(sources), "handoff": []}


def lead_reply(answer, credits):
    return json.dumps({"flair": "", "answer": answer, "credits": credits})


async def test_a_number_the_notes_dont_hold_falls_back_to_the_notes():
    buzz = sourced_note("buzz", "Chicken stock: 1.8 cup.", ["pantry/shopping_list"])
    state = {**turn("Shopping list for the egg drop soup for 4"), "notes": [buzz], "evidence": []}
    reply = lead_reply("Buzz says you need 3.6 cups of chicken stock.", ["buzz"])
    update = await leads.answer(state, ScriptedModel(responses=[reply]), SETTINGS)
    assert "3.6" not in update["answer"]["answer"]
    assert "1.8 cup" in update["answer"]["answer"]
    assert update["answer"]["credits"] == ["buzz"]


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("Syrian green beans, 20 min. Since you have no sesame allergies, this dish fits perfectly.", True),
        ("It's a safe, vegan option.", False),
        ("Our files don't list any quick vegan dinners that are safe for your sesame allergy.", False),
        ("This fits your allergy profile.", False),
        ("An allergy-friendly dinner.", False),
        ("Syrian green beans: ready in 20 min, contains no sesame.", True),
        ("Cook chicken to 74 °C to be safe.", True),
        ("A smoky flavor profile, perfect for grilling.", True),
        ("Your profile lists peanuts and sesame.", True),
        ("Okay, I'll add your peanut allergy once you confirm.", True),
        ("Perfect! I'll add sesame to your allergies once you click.", True),
        ("Don't worry, everything here is safe for your allergies!", False),
        ("Silken tofu, 5 minutes, and it suits your allergy profile.", False),
        ("This is suitable for vegans.", True),
        ("Jules found a perfect match for your needs: Syrian green beans.", False),
        ("Green beans, 20 min. A fine choice for you.", True),
        ("A perfect fit for a weeknight.", True),
        ("This dish is safe for them.", False),
        ("*Note: The recipe file lists sesame and soybeans as allergens.*", False),
        ("Its allergens are eggs and milk. It serves 4.", True),
    ],
)
def test_the_models_own_allergy_safety_claims_are_cut_by_code(text, kept):
    cleaned = personas.without_safety_claims(text)
    assert bool(cleaned) is kept
    assert not personas.SAFETY_CLAIM.search(cleaned)


async def test_a_lead_that_calls_a_dish_safe_for_an_allergy_falls_back_to_the_cards():
    jules = sourced_note("jules", "Syrian green beans: 20 min, vegan, contains no sesame.", ["r007:overview"])
    state = {**turn("I'm allergic to sesame. Any quick vegan dinner?"), "notes": [jules], "evidence": []}
    reply = lead_reply("Syrian green beans, ready in 20 min. It's a safe, vegan option for your allergy.", ["jules"])
    update = await leads.answer(state, ScriptedModel(responses=[reply]), SETTINGS)
    assert update["answer"]["answer"] == f"Jules: {jules['answer']}"
    plain = lead_reply("Syrian green beans, ready in 20 min, contain no sesame.", ["jules"])
    update = await leads.answer(state, ScriptedModel(responses=[plain]), SETTINGS)
    assert update["answer"]["answer"] == "Syrian green beans, ready in 20 min, contain no sesame."


async def test_a_direct_reply_with_an_allergy_claim_becomes_the_fixed_line():
    model = ScriptedModel(responses=[route_json([], reply="Don't worry, everything here is safe for your allergies!")])
    update = await leads.route(turn("thanks!"), model, SETTINGS)
    assert update["answer"]["answer"] == personas.NOTHING_FOUND["shawn"]


async def test_only_a_specialist_with_a_sourced_note_gets_credit():
    woody = sourced_note("woody", "2 cups is 473.2 ml.", ["kitchen_lab/convert"])
    state = {**turn("Convert 2 cups of milk to ml"), "notes": [woody], "evidence": []}
    reply = lead_reply("Jules found that 2 cups is 473.2 ml.", ["jules"])
    update = await leads.answer(state, ScriptedModel(responses=[reply]), SETTINGS)
    assert update["answer"]["credits"] == ["woody"]


def lead_says(answer):
    return json.dumps({"flair": "A vision.", "answer": answer, "credits": []})


def team_note(agent, answer, sources):
    return {"agent": agent, "flair": "", "answer": answer, "sources": sources, "handoff": []}


async def test_nothing_found_next_to_a_sourced_note_gives_every_note():
    server_down = personas.SERVER_DOWN.format(server="pantry")
    notes = [team_note("jules", "100 g plain flour.", ["r011:ingredients"]), team_note("buzz", server_down, [])]
    state = {**turn("How much flour for the pancakes, and do I have it?"), "notes": notes, "evidence": []}
    model = ScriptedModel(responses=[lead_says(personas.NOTHING_FOUND["shawn"])])
    update = await leads.answer(state, model, SETTINGS)
    assert update["answer"]["answer"] == f"Jules: 100 g plain flour.\nBuzz: {server_down}"
    assert update["answer"]["credits"] == ["jules"]


async def test_nothing_found_next_to_a_server_down_note_says_the_server_is_down():
    server_down = personas.SERVER_DOWN.format(server="pantry")
    state = {**turn("What's in my fridge?"), "notes": [team_note("buzz", server_down, [])], "evidence": []}
    model = ScriptedModel(responses=[lead_says(personas.NOTHING_FOUND["shawn"])])
    update = await leads.answer(state, model, SETTINGS)
    assert update["answer"]["answer"] == f"Buzz: {server_down}"
    assert update["answer"]["credits"] == []


async def test_the_fallback_does_not_pass_on_an_answer_without_a_source():
    notes = [team_note("jules", "100 g plain flour.", ["r011:ingredients"]), team_note("woody", "That's 3 cups.", [])]
    state = {**turn("Flour for the pancakes, in cups?"), "notes": notes, "evidence": []}
    model = ScriptedModel(responses=[lead_says(personas.NOTHING_FOUND["shawn"])])
    update = await leads.answer(state, model, SETTINGS)
    assert update["answer"]["answer"] == f"Jules: 100 g plain flour.\nWoody: {personas.NOTHING_FOUND['woody']}"


def test_failure_lines_are_recognised_with_any_server_or_collection():
    assert personas.is_failure_line(personas.NOT_INDEXED.format(collection="kb_henry"))
    assert personas.is_failure_line(personas.RUNTIME_DOWN)
    assert personas.is_failure_line(personas.SERVER_DOWN.format(server="kitchen_lab"))
    assert not personas.is_failure_line("The pantry server is fine.")
    wrapped = "The pantry is safe. Use 3 cups of flour. " + personas.SERVER_DOWN.format(server="pantry")
    assert not personas.is_failure_line(wrapped)


async def test_nothing_found_stays_when_no_note_has_a_source():
    notes = [team_note("jules", personas.NOTHING_FOUND["jules"], [])]
    state = {**turn("Which cookies can I bake?"), "notes": notes, "evidence": []}
    model = ScriptedModel(responses=[lead_says(personas.NOTHING_FOUND["shawn"])])
    update = await leads.answer(state, model, SETTINGS)
    assert update["answer"]["answer"] == personas.NOTHING_FOUND["shawn"]


def test_catchphrase_only_reaches_the_prompt_when_allowed():
    assert personas.CATCHPHRASE["gus"] not in personas.system_prompt("gus", "TASK", False, EMPTY_PROFILE)
    assert personas.CATCHPHRASE["gus"] in personas.system_prompt("gus", "TASK", True, EMPTY_PROFILE)


def test_prompt_starts_with_the_shared_prefix_and_shows_the_profile():
    state = turn("Any nut-free cookies?")
    state["profile"] = {**EMPTY_PROFILE, "allergies": ["peanuts"]}
    system = leads.routing_messages(state, SETTINGS)[0].content
    assert system.startswith(personas.SHARED_PREFIX)
    assert "allergies: peanuts" in system


async def test_a_reworded_nothing_found_next_to_a_real_list_falls_back_to_the_notes():
    buzz = sourced_note("buzz", "To buy: 1.8 cup chicken stock.", ["pantry/shopping_list"])
    state = {**turn("Shopping list for the egg drop soup for 4"), "notes": [buzz], "evidence": []}
    reworded = "The spirits are quiet on this one. Nobody on the team has a shopping list for egg drop soup."
    update = await leads.answer(state, ScriptedModel(responses=[lead_reply(reworded, [])]), SETTINGS)
    assert update["answer"]["answer"] == "Buzz: To buy: 1.8 cup chicken stock."


async def test_a_reworded_pantry_proposal_never_reaches_the_user():
    line = personas.PANTRY_PROPOSED.format(change="add 1000 ml milk")
    state = {**turn("I bought a litre of milk"), "notes": [sourced_note("buzz", line, ["pantry/add_item"])]}
    reply = lead_reply("The team has added 1000 ml of milk to your pantry. This update is now live.", ["buzz"])
    update = await leads.answer({**state, "evidence": []}, ScriptedModel(responses=[reply]), SETTINGS)
    assert update["answer"]["answer"] == f"Buzz: {line}"


async def test_a_proposal_is_told_in_fixed_text_even_when_the_lead_copies_it():
    line = personas.PANTRY_PROPOSED.format(change="add 1000 ml milk")
    state = {**turn("I bought a litre of milk"), "notes": [sourced_note("buzz", line, ["pantry/add_item"])]}
    reply = lead_reply(f"Milk added. {line}", ["buzz"])
    update = await leads.answer({**state, "evidence": []}, ScriptedModel(responses=[reply]), SETTINGS)
    assert update["answer"]["answer"] == f"Buzz: {line}"


async def test_naming_a_teammate_who_did_not_work_falls_back_to_the_notes():
    line = "2 cups is 473.2 ml."
    state = {**turn("Convert 2 cups of milk to ml"), "notes": [sourced_note("woody", line, ["kitchen_lab/convert"])]}
    reply = lead_reply("Jules found that 2 cups is 473.2 ml.", ["woody"])
    update = await leads.answer({**state, "evidence": []}, ScriptedModel(responses=[reply]), SETTINGS)
    assert update["answer"]["answer"] == f"Woody: {line}"


async def test_a_direct_reply_cannot_endorse_the_users_own_number():
    model = ScriptedModel(responses=[route_json([], reply="Yes, 12 minutes is enough.")])
    update = await leads.route(turn("Is 12 minutes enough for this dish?"), model, SETTINGS)
    assert update["answer"]["answer"] == personas.NOTHING_FOUND["shawn"]


async def test_a_direct_reply_with_a_number_is_not_passed_on():
    model = ScriptedModel(responses=[route_json([], reply="Cook chicken to 74 C and you're fine.")])
    update = await leads.route(turn("is my chicken done?"), model, SETTINGS)
    assert update["answer"]["answer"] == personas.NOTHING_FOUND["shawn"]


async def test_a_pantry_proposal_needs_no_lead_call():
    line = personas.PANTRY_PROPOSED.format(change="add 1000 ml milk")
    state = {**turn("I bought a litre of milk"), "notes": [sourced_note("buzz", line, ["pantry/add_item"])]}
    model = ScriptedModel(responses=[])
    update = await leads.answer({**state, "evidence": []}, model, SETTINGS)
    assert update["answer"]["answer"] == f"Buzz: {line}"
    assert model.calls == 0


async def test_a_list_built_by_code_reaches_the_user_whole():
    line = "\n".join(
        [personas.SHOPPING_FOR.format(servings=4), personas.SHOPPING_BUY.format(items="1.8 cup chicken stock")]
    )
    state = {
        **turn("Shopping list for the soup for 4"),
        "notes": [sourced_note("buzz", line, ["pantry/shopping_list"])],
    }
    reply = lead_reply("Buzz has your shopping list ready.", ["buzz"])
    update = await leads.answer({**state, "evidence": []}, ScriptedModel(responses=[reply]), SETTINGS)
    assert update["answer"]["answer"] == f"Buzz: {line}"


async def test_jules_found_it_line_is_left_out_of_a_shopping_list_but_a_real_answer_stays():
    line = personas.SHOPPING_FOR.format(servings=4)
    found = personas.RECIPE_FOUND.format(title="Egg drop soup", teammate="Buzz", part="list")
    state = {
        **turn("Make me a shopping list for the egg drop soup for 4 people"),
        "case": {"args": {"pantry_action": "shopping_list"}},
        "notes": [sourced_note("jules", found, ["r004"]), sourced_note("buzz", line, ["pantry/shopping_list"])],
    }
    update = await leads.answer({**state, "evidence": []}, ScriptedModel(responses=[]), SETTINGS)
    assert update["answer"]["answer"] == f"Buzz: {line}"
    assert update["answer"]["credits"] == ["jules", "buzz"]
    steps = "Whisk the eggs into the simmering stock."
    mixed = {
        **state,
        **turn("A shopping list for the egg drop soup for 4, and how do I cook it?"),
        "notes": [sourced_note("jules", steps, ["r004:steps"]), sourced_note("buzz", line, ["pantry/shopping_list"])],
    }
    update = await leads.answer({**mixed, "evidence": []}, ScriptedModel(responses=[]), SETTINGS)
    assert update["answer"]["answer"] == f"Jules: {steps}\nBuzz: {line}"


async def test_jules_line_stays_next_to_a_pantry_proposal():
    line = personas.PANTRY_PROPOSED.format(change="add 1000 ml milk")
    state = {
        **turn("I bought milk, add it. And a pancake recipe?"),
        "case": {"args": {"pantry_action": "add_item"}},
        "notes": [
            sourced_note("jules", "Easy thin pancakes.", ["r011"]),
            sourced_note("buzz", line, ["pantry/add_item"]),
        ],
    }
    update = await leads.answer({**state, "evidence": []}, ScriptedModel(responses=[]), SETTINGS)
    assert update["answer"]["answer"] == f"Jules: Easy thin pancakes.\nBuzz: {line}"


async def test_a_not_indexed_line_stays_next_to_a_pantry_proposal():
    line = personas.PANTRY_PROPOSED.format(change="add 1000 ml milk")
    missing = personas.NOT_INDEXED.format(collection="kb_baking")
    state = {
        **turn("Add a litre of milk. And why did my sourdough go flat?"),
        "case": {"args": {"pantry_action": "add_item"}},
        "notes": [sourced_note("buzz", line, ["pantry/add_item"]), sourced_note("despereaux", missing, [])],
    }
    update = await leads.answer({**state, "evidence": []}, ScriptedModel(responses=[]), SETTINGS)
    assert update["answer"]["answer"] == f"Buzz: {line}\nDespereaux: {missing}"


@pytest.mark.parametrize(
    ("question", "chosen", "args", "active", "kept"),
    [
        ("What can I use instead of buttermilk? I'm vegan", ["jules", "woody"], {}, None, ["woody"]),
        ("Can you suggest a substitute for buttermilk?", ["jules", "woody"], {}, None, ["woody"]),
        ("Can you suggest something to use instead of eggs?", ["jules", "woody"], {}, None, ["woody"]),
        (
            "Recommend something vegan and suggest a substitute for eggs",
            ["jules", "woody"],
            {},
            None,
            ["jules", "woody"],
        ),
        ("Suggest a dinner, and a substitute for eggs", ["jules", "woody"], {}, None, ["jules", "woody"]),
        ("Suggest a vegan dinner and convert 2 cups to ml", ["jules", "woody"], {}, None, ["jules", "woody"]),
        ("Any dinner idea? And what can I use instead of eggs?", ["jules", "woody"], {}, None, ["jules", "woody"]),
        (
            "Substitute for buttermilk in the thin pancakes?",
            ["jules", "woody"],
            {"recipe_hint": "thin pancakes"},
            None,
            ["jules", "woody"],
        ),
        ("What can I use instead of the buttermilk?", ["jules", "woody"], {}, "r011", ["jules", "woody"]),
        ("What can I use instead of butter?", ["jules", "madeleine"], {}, None, ["jules", "madeleine"]),
    ],
)
def test_jules_is_dropped_only_from_a_pure_swap_with_no_dish(question, chosen, args, active, kept):
    assert leads.without_idle_jules(chosen, args, {"question": question, "active_recipe_id": active}) == kept


async def test_the_router_drops_an_idle_jules_in_code():
    model = ScriptedModel(responses=[route_json(["jules", "woody"], diet=["vegan"])])
    update = await leads.route(turn("What can I use instead of buttermilk? I'm vegan"), model, SETTINGS)
    assert update["case"]["specialists"] == ["woody"]


async def test_a_rejected_direct_reply_leaves_no_trace_in_the_case():
    model = ScriptedModel(responses=[route_json([], reply="Cook chicken to 74 C.")])
    update = await leads.route(turn("is my chicken done?"), model, SETTINGS)
    assert "74" not in str(update["case"])


async def test_a_list_built_by_code_skips_the_lead():
    line = personas.CAN_MAKE_READY.format(recipes="Easy thin pancakes")
    state = {**turn("What can I make?"), "notes": [sourced_note("buzz", line, ["pantry/can_make"])]}
    model = ScriptedModel(responses=[])
    update = await leads.answer({**state, "evidence": []}, model, SETTINGS)
    assert update["answer"]["answer"] == f"Buzz: {line}"
    assert model.calls == 0


async def test_a_direct_reply_cannot_endorse_a_number_written_out():
    model = ScriptedModel(responses=[route_json([], reply="Yes, twelve minutes is enough.")])
    update = await leads.route(turn("Is twelve minutes enough for this dish?"), model, SETTINGS)
    assert update["answer"]["answer"] == personas.NOTHING_FOUND["shawn"]


def test_an_allergy_said_this_turn_shows_in_the_prompt_but_is_not_saved():
    state = turn("I'm allergic to sesame. Any quick vegan dinner?")
    state["case"] = {"profile_change": {"action": "add", "kind": "allergy", "item": "sesame", "scope": "always"}}
    assert leads.turn_profile(state)["allergies"] == ["sesame"]
    assert state["profile"]["allergies"] == []
    state["case"]["profile_change"]["action"] = "remove"
    assert leads.turn_profile(state) is state["profile"]


def test_a_diet_said_this_turn_shows_in_the_prompt_but_is_not_saved():
    state = turn("I'm vegan. What can I use instead of buttermilk?")
    state["case"] = {"profile_change": {"action": "add", "kind": "diet", "item": "vegan", "scope": "always"}}
    assert leads.turn_profile(state)["diets"] == ["vegan"]
    assert state["profile"]["diets"] == []


async def test_a_filtered_dishs_reason_reaches_the_user_word_for_word():
    line = personas.RECIPE_LEFT_OUT.format(title="Shakshuka", why="it isn't dairy free, it contains milk (feta)")
    jules = sourced_note("jules", line, ["r018"])
    state = {**turn("A friend can't have dairy. Is the shakshuka ok for them?"), "notes": [jules], "evidence": []}
    model = ScriptedModel(responses=[lead_reply("Yes, this dish is safe for them.", ["jules"])])
    update = await leads.answer(state, model, SETTINGS)
    assert update["answer"]["answer"] == f"Jules: {line}"
    assert model.calls == 0
