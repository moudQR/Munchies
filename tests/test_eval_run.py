from eval import run
from psychef.config import load_config


def evidence(*items):
    return [{"recipe_id": r, "section": s, "text": f"{r} {s}"} for r, s in items]


def test_retrieval_ranks_find_the_gold_recipe_and_section():
    query = {"gold_recipe_ids": ["r011"], "gold_sections": ["ingredients"]}
    result = {"evidence": evidence(("r012", "ingredients"), ("r011", "overview"), ("r011", "ingredients"))}
    scores = run.retrieval_scores(query, result, [1, 3])
    assert scores["recipe_rank"] == 2 and scores["section_rank"] == 3
    assert scores["section_hit@1"] == 0 and scores["section_hit@3"] == 1
    assert scores["section_mrr"] == 0.333


def test_missing_gold_scores_zero_and_no_gold_scores_nothing():
    result = {"evidence": evidence(("r012", "steps"))}
    scores = run.retrieval_scores({"gold_recipe_ids": ["r011"], "gold_sections": []}, result, [1])
    assert scores["recipe_rank"] is None and scores["recipe_mrr"] == 0.0
    assert run.retrieval_scores({"gold_recipe_ids": []}, result, [1]) == {}


def test_contexts_keep_evidence_and_tools_that_ran_but_not_proposals():
    result = {
        "evidence": evidence(("r011", "ingredients")),
        "tool_events": [
            {
                "server": "kitchen_lab",
                "kind": "tool",
                "name": "convert",
                "args": {"value": 2},
                "result": "473 ml",
                "ok": True,
            },
            {"server": "kitchen_lab", "kind": "tool", "name": "convert", "args": {}, "result": "error", "ok": False},
            {"server": "pantry", "kind": "proposal", "name": "add_item", "args": {}, "result": None, "ok": True},
        ],
    }
    contexts = run.contexts_for(result)
    assert len(contexts) == 2 and "473 ml" in contexts[1]


def test_abstention_is_found_in_a_nothing_found_line():
    settings = load_config()
    assert run.abstained("The spirits are quiet on this one. Nobody on the team has it in their files.", settings)
    assert run.abstained("Sorry, that recipe isn't in our files.", settings)
    assert not run.abstained("Use 300 ml of milk.", settings)


def test_overrides_change_one_setting_and_refuse_unknown_keys():
    settings = run.apply_overrides(load_config(), ["personas.cards=false", "retrieval.top_k=8"])
    assert settings["personas"]["cards"] is False and settings["retrieval"]["top_k"] == 8
    try:
        run.apply_overrides(load_config(), ["personas.nope=1"])
    except SystemExit as error:
        assert "not in config.yaml" in str(error)
    else:
        raise AssertionError("an unknown key must be refused")


def test_judge_and_eval_settings_do_not_change_the_answer_cache_key():
    settings = load_config()
    judged = run.apply_overrides(load_config(), ["judge.max_tokens=1"])
    assert run.answers_hash(judged) == run.answers_hash(settings)
    thinking = run.apply_overrides(load_config(), ["runtime.thinking=true"])
    assert run.answers_hash(thinking) != run.answers_hash(settings)


def test_a_broken_turn_is_marked_failed_and_a_normal_one_is_not():
    settings = load_config()
    down = {"answer": "The kitchen's lights are off: the local model isn't answering.", "notes": []}
    not_indexed = {"answer": "", "notes": [{"answer": "My files (recipes_c2) aren't indexed yet, so there's nothing."}]}
    fine = {"answer": "Use 300 ml of milk.", "notes": [{"answer": "300 ml milk"}]}
    assert run.failed(down, settings) and run.failed(not_indexed, settings)
    pack_gap = {"answer": "Jules: 300 ml.\nMadeleine: My files (kb_nutrition) aren't indexed yet, so there's nothing.",
                "notes": [{"answer": "My files (kb_nutrition) aren't indexed yet, so there's nothing."}]}
    assert not run.failed(fine, settings) and not run.failed(pack_gap, settings)


def test_the_answer_cache_key_follows_the_data_folder(tmp_path):
    settings = load_config()
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "r001.json").write_text("{}", encoding="utf-8")
    settings["paths"]["data"] = str(tmp_path / "data")
    before = run.data_hash(settings)
    (tmp_path / "data" / "r002.json").write_text("{}", encoding="utf-8")
    assert run.data_hash(settings) != before
