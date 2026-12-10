import json
import sys
from datetime import date, timedelta
from unittest.mock import AsyncMock, Mock

import pytest

from eval import e9_leads as e9
from eval.e9_leads import contexts_of, score, summarise
from psychef import pantry, personas

QUERY = {
    "id": "q1",
    "category": "recipe",
    "question": "What is in shakshuka?",
    "reference": "Eggs",
    "expected_routes": ["jules"],
    "gold_recipe_ids": ["r018"],
}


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


@pytest.fixture
def runner(tmp_path, monkeypatch):
    settings = {
        "paths": {
            "pantry": "seed",
            "pantry_state": "live",
            "recipes": "recipes",
            "eval_runs": "runs",
            "eval_cache": "cache",
        },
        "models": {"lead_shawn": "local", "lead_gus": "local"},
        "runtime": {"model_server": "local"},
        "judge": {"provider": "google", "model": "judge"},
        "specialists": {"jules": {"collection": "recipes"}},
        "retrieval": {"chunking": "c2"},
    }
    seed = [{"item": "eggs", "qty": 2, "unit": "piece", "place": "fridge", "expires_in_days": 3}]
    (tmp_path / "seed").write_text(json.dumps(seed))
    pantry.reset_pantry(tmp_path / "seed", tmp_path / "live")
    queries = tmp_path / "queries.jsonl"
    queries.write_text(json.dumps(QUERY))
    monkeypatch.setattr(sys, "argv", ["e9", str(queries), "--leads", "gus", "shawn"])
    monkeypatch.setattr(e9, "ROOT", tmp_path)
    monkeypatch.setattr(e9, "load_config", lambda: settings)
    monkeypatch.setattr(e9, "is_local", lambda settings: True)
    monkeypatch.setattr(e9, "build_graph", Mock())
    monkeypatch.setattr(e9, "retrieve", Mock())
    monkeypatch.setattr(e9, "run_graph", AsyncMock(return_value={}))
    monkeypatch.setattr(e9, "make_judge", Mock(return_value={}))
    monkeypatch.setattr(e9, "score_sample", AsyncMock(return_value=dict.fromkeys(e9.METRICS, 1.0)))
    return settings


@pytest.mark.parametrize("missing", [True, False])
async def test_generation_refuses_missing_or_stale_pantry_without_writing_it(runner, tmp_path, missing):
    live = tmp_path / "live"
    if missing:
        live.unlink()
    else:
        pantry.reset_pantry(tmp_path / "seed", live, date.today() - timedelta(days=1))
        before = live.read_bytes()
    with pytest.raises(SystemExit, match="Reset the pantry to the seed"):
        await e9.main()
    assert not live.exists() if missing else live.read_bytes() == before
    e9.build_graph.assert_not_called()


@pytest.mark.parametrize("meta", [{}, {"pantry": "unknown"}])
async def test_score_refuses_unverified_pantry(runner, tmp_path, monkeypatch, meta):
    (tmp_path / "results.json").write_text(json.dumps({"meta": meta, "rows": []}))
    monkeypatch.setattr(sys, "argv", ["e9", "--score", "."])
    with pytest.raises(SystemExit, match="pantry"):
        await e9.main()
    e9.make_judge.assert_not_called()


async def test_bare_jules_citation_adds_recipe_facts_only_once_without_finding_gold(monkeypatch):
    folder = e9.ROOT / "data/recipes"
    recipes = e9.recipes_by_id(folder)
    assert recipes is e9.recipes_by_id(folder)
    state = {
        "evidence": [{"text": "Retrieved", "recipe_id": "r001"}],
        "tool_events": [event("convert", True, "ok")],
        "notes": [
            {"agent": "jules", "answer": "Found it", "sources": ["r001", "r018", "r018", "r003:step1"]},
            {"agent": "buzz", "answer": "Ready", "sources": ["r004"]},
        ],
    }
    monkeypatch.setattr(e9, "run_graph", AsyncMock(return_value=state))
    result = await e9.ask(None, QUERY, "gus", recipes)
    evidence, tool, facts = result["contexts"]
    assert (evidence, tool) == ("Retrieved", "kitchen_lab/convert: ok")
    assert all(value in facts for value in ("Shakshuka", "eggs", "milk", "not dairy free", "not vegan", "olive oil"))
    assert "not vegetarian" not in facts
    assert not result["gold_found"]


async def test_judge_failure_preserves_both_unjudged_files(runner, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", [*sys.argv, "--judge"])
    e9.run_graph.return_value = {"evidence": [{"text": "recipe"}]}
    e9.score_sample.side_effect = [dict.fromkeys(e9.METRICS, 1), RuntimeError("judge unavailable")]
    with pytest.raises(RuntimeError, match="judge unavailable"):
        await e9.main()
    (run,) = (tmp_path / "runs").iterdir()
    saved = json.loads((run / "results.json").read_text())
    assert saved["meta"]["judge"] is None
    assert all(metric not in item for item in saved["rows"] for metric in e9.METRICS)
    assert (run / "summary.md").read_text() == e9.markdown(saved["summary"], saved["meta"])


@pytest.mark.parametrize(
    ("previous", "calls"),
    [
        ({"provider": "google", "model": "judge"}, 0),
        ({"provider": "ollama", "model": "judge"}, 2),
        ({"provider": "google", "model": "old"}, 2),
        ("judge", 2),
    ],
)
async def test_score_reuses_rows_only_for_matching_identity(runner, tmp_path, monkeypatch, previous, calls):
    run = tmp_path / "saved"
    run.mkdir()
    meta = {"label": "saved", "pantry": e9.SEED_PANTRY, "judge": previous}
    rows = [
        {**row(lead, 0), **QUERY, "answer": "eggs", "contexts": ["recipe"], **dict.fromkeys(e9.METRICS, 0)}
        for lead in ("shawn", "gus")
    ]
    e9.save(run, meta, rows)
    monkeypatch.setattr(sys, "argv", ["e9", "--score", "saved"])
    await e9.main()
    saved = json.loads((run / "results.json").read_text())
    assert saved["meta"]["judge"] == runner["judge"]
    assert e9.score_sample.await_count == calls
    for call in e9.score_sample.await_args_list:
        assert e9.Path(call.args[-1]["paths"]["eval_cache"]).parts == ("cache", "e9", "google")
    assert all(item[name] == int(calls > 0) for item in saved["rows"] for name in e9.METRICS)


async def test_nonfinite_metrics_are_saved_as_null_and_excluded_from_summary(runner, tmp_path):
    values = [float("inf"), float("-inf"), float("nan")]
    e9.score_sample.return_value = dict(zip(e9.METRICS, values, strict=True))
    rows = [{**row("gus", 1), **QUERY, "answer": "", "contexts": ["recipe"]}]
    await score(rows, runner)
    e9.save(tmp_path, {"label": "finite"}, rows)
    saved = json.loads((tmp_path / "results.json").read_text())
    assert all(saved["rows"][0][name] is None for name in e9.METRICS)
    assert all(saved["summary"]["gus"][name] is None for name in e9.METRICS)
    assert saved["summary"]["gus"]["judged"] == 0


async def test_warmup_precedes_measured_turns_and_discards_its_result(runner, tmp_path):
    async def turn(graph, question, thread, lead, callbacks=None):
        e9.retrieve.assert_called_once_with("recipes_c2", "warm-up", 1, settings=runner)
        return {"answer": {"answer": "measured" if callbacks else "warm-up"}}

    e9.run_graph.side_effect = turn
    await e9.main()
    calls = e9.run_graph.await_args_list
    assert [call.kwargs["lead"] for call in calls] == ["gus", "gus", "shawn"]
    assert all(call.args[1] == QUERY["question"] for call in calls)
    assert len({call.args[2] for call in calls}) == 3
    (run,) = (tmp_path / "runs").iterdir()
    saved = json.loads((run / "results.json").read_text())
    assert [item["answer"] for item in saved["rows"]] == ["measured", "measured"]
    assert saved["meta"]["pantry"] == "seed, reset today"
    assert saved["meta"]["warmup_seconds"] >= 0


@pytest.mark.parametrize(
    ("answer", "note", "events", "failed"),
    [
        (personas.RUNTIME_DOWN, "", [], True),
        ("ok", personas.RUNTIME_DOWN, [], True),
        ("ok", personas.SERVER_DOWN.format(server="pantry"), [], True),
        ("ok", "", [event("connect", False, "offline")], True),
        ("ok", "", [event("connect", True, "ok"), event("convert", False, "refused")], False),
    ],
)
async def test_failed_rows_follow_e7_and_only_complete_turns_contribute_operational_means(
    runner, answer, note, events, failed
):
    e9.run_graph.return_value = {
        "answer": {"answer": answer},
        "notes": [{"agent": "jules", "answer": note, "sources": []}],
        "tool_events": events,
    }
    result = await e9.ask(None, QUERY, "gus")
    assert result["failed"] is failed
    summary = summarise([result, row("gus", None)])["gus"]
    assert summary["queries"] == 2
    assert summary["failed"] == int(failed)
    if failed:
        assert summary["route_exact"] == summary["gold_found"] == 1
        assert (summary["mean_answer_words"], summary["mean_tokens"], summary["mean_seconds"]) == (10, 3000, 8)


async def test_different_lead_models_refused_before_graph_build(runner):
    runner["models"]["lead_shawn"] = "different"
    with pytest.raises(SystemExit, match="same model"):
        await e9.main()
    e9.build_graph.assert_not_called()
