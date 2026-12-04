# Placeholders with the agreed signatures until Willem's guards.py and profile.py land (ORCHESTRATION_PLAN §3).
from psychef import personas


def load_profile(user_id):
    return {"allergies": [], "intolerances": [], "diets": [], "dislikes": [], "guests": []}


async def vick_gate(state):
    return {"gate": {"blocked": False, "by": None, "line": None}}


async def final_gate(state):
    return {}


async def lassiter(state):
    note = {
        "agent": "lassiter",
        "flair": "",
        "answer": personas.NOTHING_FOUND["lassiter"],
        "sources": [],
        "handoff": [],
    }
    return {"notes": [note]}
