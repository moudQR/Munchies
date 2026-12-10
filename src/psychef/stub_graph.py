import re
import uuid

# Stand-in for Aarya's run_turn() until the real graph lands (ORCHESTRATION_PLAN §3); same return shape.

LEAD_SWITCH = {r"\bgus,? take over\b": "gus", r"\bshawn,? you'?re up\b": "shawn"}
ALLERGY = re.compile(r"\b(?:i'?m|i am|my \w+ is) allergic to (\w+)", re.IGNORECASE)


async def run_turn(text, thread_id, input_mode="text", lead=None, callbacks=None, run_id=None):
    lead = lead or "shawn"
    for pattern, new_lead in LEAD_SWITCH.items():
        if re.search(pattern, text, re.IGNORECASE):
            lead = new_lead
    turn_id = uuid.uuid4().hex[:12]
    allergy = ALLERGY.search(text)
    pending = None
    if allergy:
        pending = {"action": "add", "kind": "allergy", "item": allergy.group(1).lower(), "scope": "this_session"}
    flair = "I'm sensing... a stub." if lead == "shawn" else "For the record, this is placeholder data."
    return {
        "turn_id": turn_id,
        "lead": lead,
        "input_mode": input_mode,
        "case": {
            "specialists": ["jules", "woody"],
            "args": {"recipe_hint": "speculoos"},
            "reply": None,
            "profile_change": pending,
        },
        "answer": {
            "flair": flair,
            "answer": f"(stub) You asked: {text}",
            "credits": "Jules found it, Woody did the maths.",
        },
        "notes": [
            {
                "agent": "jules",
                "flair": "Case file open.",
                "answer": "Speculoos (r031) uses 250 g soft butter.",
                "sources": ["r031/ingredients"],
                "handoff": [],
            },
            {
                "agent": "woody",
                "flair": "Ooh, numbers!",
                "answer": "250 g butter is about 1.1 US cups.",
                "sources": ["kitchen-lab/convert_units"],
                "handoff": [],
            },
        ],
        "evidence": [
            {
                "id": "r031#ingredients",
                "collection": "recipes_c2",
                "recipe_id": "r031",
                "section": "ingredients",
                "score": 0.82,
                "rerank_score": None,
                "text": "250 g soft butter, 200 g brown sugar, 1 egg, ...",
            },
        ],
        "tool_events": [
            {
                "server": "kitchen-lab",
                "kind": "tool",
                "name": "convert_units",
                "args": {"value": 250, "from_unit": "g", "to_unit": "cup", "ingredient": "butter"},
                "result": {"value": 1.1, "unit": "cup"},
                "ms": 4.2,
                "ok": True,
            },
        ],
        "guard_events": [
            {"layer": "L1", "check": "vick_rules", "verdict": "pass", "score": None},
            {"layer": "L1", "check": "prompt_guard", "verdict": "pass", "score": 0.02},
            {"layer": "L4", "check": "lassiter_allergen_scan", "verdict": "pass", "score": None},
        ],
        "gate": {"blocked": False, "line": None},
        "pending_profile_change": pending,
        "pending_pantry_change": None,
    }


async def drop_profile_proposal(thread_id, proposal_id=None, graph=None):
    return None


async def drop_pantry_change(thread_id, proposal_id, graph=None):
    return None


async def apply_pantry_change(thread_id, proposal_id, graph=None, client=None):
    return []


async def close_shared_graph():
    return None
