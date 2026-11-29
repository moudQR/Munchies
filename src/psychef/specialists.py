from psychef import stubs

BUILT_LATER = "{name} isn't built yet, so there are no notes from this desk."


def stub_node(name):
    async def node(state):
        note = {"agent": name, "flair": "", "answer": BUILT_LATER.format(name=name), "sources": [], "handoff": []}
        return {"notes": [note]}

    node.__name__ = name
    return node


NODES = {
    "jules": stub_node("jules"),
    "despereaux": stub_node("despereaux"),
    "henry": stub_node("henry"),
    "woody": stub_node("woody"),
    "buzz": stub_node("buzz"),
    "madeleine": stub_node("madeleine"),
    "lassiter": stubs.lassiter,
}
