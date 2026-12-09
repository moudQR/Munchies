from eval.e9_leads import contexts_of, score, summarise


def event(name, ok, result):
    return {"server": "kitchen_lab", "name": name, "args": {}, "result": result, "ms": 1.0, "ok": ok}


def test_the_judge_sees_the_evidence_and_only_the_tool_results_that_worked():
    state = {
        "evidence": [{"text": "Thin pancakes: 125 g plain flour"}],
        "tool_events": [event("convert", True, '{"result": 473.2}'), event("oven_convert", False, "refused")],
    }
    assert contexts_of(state) == ["Thin pancakes: 125 g plain flour", 'kitchen_lab/convert: {"result": 473.2}']


def row(lead, faithfulness, exact=True):
    return {
        "lead": lead,
        "route_exact": exact,
        "gold_found": True,
        "context_precision": None,
        "context_recall": None,
        "faithfulness": faithfulness,
        "answer_words": 10,
        "tokens": 3000,
        "seconds": 8.0,
    }


def test_unjudged_rows_are_left_out_of_the_mean_and_counted():
    summary = summarise([row("shawn", 1.0), row("shawn", None, exact=False), row("gus", 0.5)])
    assert summary["shawn"]["faithfulness"] == 1.0
    assert summary["shawn"]["judged"] == 1
    assert summary["shawn"]["route_exact"] == 0.5
    assert summary["gus"]["faithfulness"] == 0.5


async def test_a_turn_with_no_context_is_not_sent_to_the_judge(monkeypatch):
    sent = []

    async def fake_score(metrics, question, answer, contexts, reference, settings):
        sent.append(question)
        return {"context_precision": 1.0, "context_recall": 1.0, "faithfulness": 1.0}

    monkeypatch.setattr("eval.e9_leads.make_judge", lambda settings: {})
    monkeypatch.setattr("eval.e9_leads.score_sample", fake_score)
    rows = [
        {"lead": "shawn", "id": "q1", "question": "a", "answer": "x", "contexts": [], "reference": "r"},
        {"lead": "shawn", "id": "q2", "question": "b", "answer": "y", "contexts": ["c"], "reference": "r"},
    ]
    await score(rows, {})
    assert sent == ["b"]
    assert rows[0]["faithfulness"] is None
    assert rows[1]["faithfulness"] == 1.0
