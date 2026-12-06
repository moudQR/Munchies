from eval.e7_profile import service_failures
from psychef import personas


def connect(ok):
    return {"server": "kitchen-lab", "name": "connect", "args": {}, "result": "", "ms": 0.0, "ok": ok}


def note(answer):
    return {"agent": "henry", "flair": "", "answer": answer, "sources": [], "handoff": []}


def test_a_down_server_counts_even_when_the_specialist_answered_from_evidence():
    state = {
        "notes": [note("Sear it dry and hot.")],
        "answer": {"answer": "Dry and hot."},
        "tool_events": [connect(False)],
    }
    assert service_failures(state) == ["kitchen-lab server not answering"]


def test_fixed_failure_lines_count():
    down = personas.SERVER_DOWN.format(server="pantry")
    state = {"notes": [note(down)], "answer": {"answer": personas.RUNTIME_DOWN}, "tool_events": []}
    assert service_failures(state) == [down, personas.RUNTIME_DOWN]


def test_a_normal_turn_has_no_failures():
    state = {"notes": [note("125 g flour.")], "answer": {"answer": "125 g."}, "tool_events": [connect(True)]}
    assert service_failures(state) == []
