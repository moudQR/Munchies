import copy
from types import SimpleNamespace

from psychef import retrieve
from psychef.config import load_config


class FakeIndex:
    def __init__(self, texts):
        self.texts = texts
        self.asked = None

    def as_retriever(self, similarity_top_k, filters):
        self.asked = similarity_top_k
        hits = [
            SimpleNamespace(
                node=SimpleNamespace(node_id=f"n{i}", metadata={"recipe_id": f"r{i}"}, get_content=lambda t=t: t),
                score=1 - i / 10,
            )
            for i, t in enumerate(self.texts)
        ]
        return SimpleNamespace(retrieve=lambda query: hits[:similarity_top_k])


class FakeCrossEncoder:
    def predict(self, pairs):
        return [len(text) for _, text in pairs]


def settings(on):
    config = copy.deepcopy(load_config())
    config["retrieval"]["reranker"] = on
    config["retrieval"]["rerank_candidates"] = 4
    return config


def test_reranker_off_keeps_vector_order_and_asks_for_k(monkeypatch):
    index = FakeIndex(["a", "bbb", "cc", "dddd"])
    monkeypatch.setattr(retrieve, "index_for", lambda collection, s: index)
    monkeypatch.setattr(retrieve, "merging_storage", lambda collection, s: None)
    rows = retrieve.retrieve("recipes_c2", "q", 2, settings=settings(False))
    assert index.asked == 2
    assert [r["recipe_id"] for r in rows] == ["r0", "r1"]
    assert rows[0]["rerank_score"] is None


def test_reranker_reorders_the_candidates_and_cuts_to_k(monkeypatch):
    index = FakeIndex(["a", "bbb", "cc", "dddd"])
    monkeypatch.setattr(retrieve, "index_for", lambda collection, s: index)
    monkeypatch.setattr(retrieve, "merging_storage", lambda collection, s: None)
    monkeypatch.setattr(retrieve, "reranker", lambda s: FakeCrossEncoder())
    rows = retrieve.retrieve("recipes_c2", "q", 2, settings=settings(True))
    assert index.asked == 4
    assert [r["recipe_id"] for r in rows] == ["r3", "r1"]
    assert rows[0]["rerank_score"] == 4


def test_rrf_keeps_a_chunk_both_orders_like(monkeypatch):
    # vector r0 r1 r2 r3, cross-encoder r3 r1 r2 r0; with k 60: r1 = 2/62 beats r0 and r3 = 1/61 + 1/64
    index = FakeIndex(["a", "bbb", "cc", "dddd"])
    monkeypatch.setattr(retrieve, "index_for", lambda collection, s: index)
    monkeypatch.setattr(retrieve, "merging_storage", lambda collection, s: None)
    monkeypatch.setattr(retrieve, "reranker", lambda s: FakeCrossEncoder())
    config = settings(True)
    config["retrieval"]["reranker_mode"] = "rrf"
    config["retrieval"]["rrf_k"] = 60
    rows = retrieve.retrieve("recipes_c2", "q", 2, settings=config)
    assert [r["recipe_id"] for r in rows] == ["r1", "r0"]
    assert settings(True)["retrieval"]["reranker_mode"] == "replace"


def test_reranker_on_an_empty_filtered_result_stays_empty(monkeypatch):
    monkeypatch.setattr(retrieve, "index_for", lambda collection, s: FakeIndex([]))
    monkeypatch.setattr(retrieve, "merging_storage", lambda collection, s: None)
    assert retrieve.retrieve("recipes_c2", "q", 2, allergens=["sesame"], settings=settings(True)) == []


class RefusingCrossEncoder:
    def predict(self, pairs):
        raise AssertionError("the cross-encoder ran although the vector search was sure")


def test_gated_skips_the_cross_encoder_when_the_vector_search_is_sure(monkeypatch):
    # fake vector scores 1.0, 0.9, ...: a gap of 0.1 is above the 0.02 gate
    monkeypatch.setattr(retrieve, "index_for", lambda collection, s: FakeIndex(["a", "bbb", "cc", "dddd"]))
    monkeypatch.setattr(retrieve, "merging_storage", lambda collection, s: None)
    monkeypatch.setattr(retrieve, "reranker", lambda s: RefusingCrossEncoder())
    config = settings(True)
    config["retrieval"]["reranker_mode"] = "gated"
    config["retrieval"]["rerank_gate_gap"] = 0.02
    rows = retrieve.retrieve("recipes_c2", "q", 2, settings=config)
    assert [r["recipe_id"] for r in rows] == ["r0", "r1"]


def test_gated_fuses_the_orders_when_the_vector_search_is_unsure(monkeypatch):
    monkeypatch.setattr(retrieve, "index_for", lambda collection, s: FakeIndex(["a", "bbb", "cc", "dddd"]))
    monkeypatch.setattr(retrieve, "merging_storage", lambda collection, s: None)
    monkeypatch.setattr(retrieve, "reranker", lambda s: FakeCrossEncoder())
    config = settings(True)
    config["retrieval"]["reranker_mode"] = "gated"
    config["retrieval"]["rerank_gate_gap"] = 0.5
    config["retrieval"]["rrf_k"] = 60
    rows = retrieve.retrieve("recipes_c2", "q", 2, settings=config)
    assert [r["recipe_id"] for r in rows] == ["r1", "r0"]
