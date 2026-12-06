import numpy as np

from eval import e3_routing
from psychef import router

TRAIN = np.array([[1.0, 0.0], [0.9, 0.1], [0.0, 1.0], [0.1, 0.9]])
TRAIN = TRAIN / np.linalg.norm(TRAIN, axis=1, keepdims=True)
ROUTES = [["woody"], ["woody", "jules"], ["none"], ["none"]]


def test_neighbours_vote_for_every_route_they_carry():
    shares = router.votes(np.array([1.0, 0.0]), TRAIN, ROUTES, k=2)
    assert shares == {"woody": 1.0, "jules": 0.5}


def test_pick_keeps_routes_over_the_share_and_reports_the_top_share():
    shares = {"woody": 1.0, "jules": 0.5}
    assert router.pick(shares, 0.6, 4) == (["woody"], 1.0)
    assert router.pick(shares, 0.5, 4) == (["woody", "jules"], 1.0)


def test_pick_never_returns_nothing_and_drops_small_talk_next_to_a_specialist():
    assert router.pick({"henry": 0.4, "lassiter": 0.3}, 0.9, 4) == (["henry"], 0.4)
    assert router.pick({"buzz": 0.6, "none": 0.4}, 0.4, 4) == (["buzz"], 0.6)
    assert router.pick({"none": 0.6, "buzz": 0.4}, 0.4, 4) == (["none"], 0.6)
    assert router.pick({"buzz": 0.5, "none": 0.5}, 0.4, 4) == (["none"], 0.5)


def test_leave_one_out_never_lets_an_utterance_vote_for_itself():
    predicted = e3_routing.leave_one_out(TRAIN, ROUTES, k=1, min_share=0.5, limit=4)
    assert [chosen for chosen, _ in predicted] == [["woody", "jules"], ["woody"], ["none"], ["none"]]


def test_hybrid_tuning_only_hands_low_confidence_utterances_to_the_llm():
    embedding = [(["woody"], 1.0), (["none"], 0.4)]
    llm = [["jules"], ["buzz"]]
    gold = [["woody"], ["buzz"]]
    assert e3_routing.tune_hybrid(embedding, llm, gold) == {"train_exact": 1.0, "min_confidence": 0.5}


def test_scores_count_exact_sets_f1_and_single_route_confusion():
    rows = [
        {"gold": ["woody"], "pred": ["woody"]},
        {"gold": ["buzz"], "pred": ["jules", "buzz"]},
        {"gold": ["jules", "buzz"], "pred": ["jules"]},
    ]
    summary = e3_routing.summarise(rows, "pred")
    assert summary["exact"] == 0.333
    assert summary["exact_multi"] == "0/1"
    assert summary["f1"] == {"jules": 0.667, "woody": 1.0, "buzz": 0.667}
    assert summary["confusion_single"] == {"woody": {"woody": 1}, "buzz": {"multi": 1}}
